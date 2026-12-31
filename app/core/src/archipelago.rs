//! Runs the copy of Archipelago that ships inside Frapelago. Players never see it.

use std::collections::{BTreeMap, HashMap};
use std::path::{Component, Path, PathBuf};
use std::process::Stdio;
use std::time::{Duration, SystemTime};

use serde::Deserialize;
use serde_json::{json, Value};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader, Lines};
use tokio::process::{Child, ChildStdin, ChildStdout, Command};

use crate::games::{self, Console, Files, Game, GameFile, Guided, Play, Release};
use crate::lobby::{Connection, Patch, Player};
use crate::{steam, Error, OrSay, Result};

pub(crate) const BROKEN: &str = "Frapelago is missing some of its files. Please install it again.";
pub(crate) const DISK: &str = "Couldn't write to your disk. Is it full?";
const DOWNLOAD: &str = "Couldn't download what this game needs. Check your internet connection and try again.";

pub struct Archipelago {
    /// `runtime.tar.gz` and `runtime.version`, made by `app/tools/bundle.sh`. Packed up because installers choke on
    /// the thousands of files inside.
    shipped: PathBuf,
    pub(crate) data: PathBuf,
    pub(crate) python: PathBuf,
    /// Unpacked somewhere writable: Archipelago keeps its settings and add-ons next to its code.
    pub(crate) home: PathBuf,
    github: String,
    wizard: tokio::sync::Mutex<Option<Wizard>>,
}

/// Archipelago, loaded and waiting for questions about one game's settings. See `hooks/wizard.py`.
struct Wizard {
    game: String,
    process: Child, // closed when this is dropped
    ask: ChildStdin,
    answers: Lines<BufReader<ChildStdout>>,
}

#[derive(Deserialize)]
struct Published {
    tag_name: String,
    #[serde(default)]
    prerelease: bool,
    #[serde(default)]
    zipball_url: String,
    assets: Vec<Asset>,
}

/// What a downloaded file is saved as: its name and contents.
pub(crate) type Kept = (String, Vec<u8>);

#[derive(Deserialize)]
pub(crate) struct Asset {
    pub(crate) name: String,
    browser_download_url: String,
    #[serde(default)]
    updated_at: String,
    #[serde(default)] // Codeberg only has this one
    created_at: String,
}

impl Archipelago {
    pub fn new(shipped: &Path, data: &Path) -> Self {
        let python = if cfg!(windows) { "python/python.exe" } else { "python/bin/python3" };
        Self {
            shipped: shipped.into(),
            data: data.into(),
            python: data.join("runtime").join(python),
            home: data.join("runtime/archipelago"),
            github: std::env::var("FRAPELAGO_GITHUB").unwrap_or_else(|_| "https://api.github.com".into()),
            wizard: tokio::sync::Mutex::new(None),
        }
    }

    fn command(&self, script: &str) -> Command {
        let mut command = Command::new(&self.python);
        command.arg(script).current_dir(&self.home).stdin(Stdio::null());
        // Archipelago's own downloads run without Python's self-checks, and some add-ons only work that way.
        command.env("PYTHONOPTIMIZE", "1");
        command.env("SKIP_REQUIREMENTS_UPDATE", "1").env("PYTHONDONTWRITEBYTECODE", "1").env("PYTHONUTF8", "1");
        command.env_remove("PYTHONHOME").env_remove("PYTHONPATH");
        command.envs(steam::own_libraries());
        #[cfg(windows)]
        {
            command.creation_flags(0x0800_0000); // no black console window
            command.env("KIVY_GL_BACKEND", "angle_sdl2"); // draw with DirectX, which also works without good graphics drivers
        }
        command
    }

    /// Unpack Python and Archipelago, again after each Frapelago update. Add-ons and settings stay.
    pub async fn prepare(&self) -> Result<()> {
        let version = std::fs::read_to_string(self.shipped.join("runtime.version")).or_say(BROKEN)?;
        let to = self.data.join("runtime");
        let stamp = to.join("version");
        if std::fs::read_to_string(&stamp).is_ok_and(|have| have == version) {
            return Ok(());
        }
        let archive = std::fs::File::open(self.shipped.join("runtime.tar.gz")).or_say(BROKEN)?;
        tokio::task::spawn_blocking(move || {
            let _ = std::fs::remove_file(&stamp);
            for old in ["python", "mono", "mods", "changer", "archipelago/worlds", "archipelago/data"] {
                match std::fs::remove_dir_all(to.join(old)) {
                    Err(e) if e.kind() != std::io::ErrorKind::NotFound => return Err(e),
                    _ => {}
                }
            }
            tar::Archive::new(flate2::read::GzDecoder::new(std::io::BufReader::new(archive))).unpack(&to)?;
            for folder in ["logs", "output"] { // some add-ons expect these
                std::fs::create_dir_all(to.join("archipelago").join(folder))?;
            }
            std::fs::write(stamp, version) // last, so a half unpacked one is done over
        })
        .await
        .or_say(DISK)?
        .or_say("Couldn't unpack Frapelago's files. Close any game it opened, check your disk isn't full, and try again.")
    }

    /// Install or update the newest add-on for a game. Offline, an add-on we already have is good enough.
    pub async fn install_addon(&self, game: &Game) -> Result<()> {
        self.prepare().await?;
        let Some(release) = &game.addon else { return Ok(()) };
        let keep = |name: &str, bytes: Vec<u8>| addon(release.inside.as_deref(), name, bytes);
        self.newest_file(release, &self.home.join("custom_worlds"), &format!("addons/{}", game.id), keep).await?;
        for (i, other) in game.also.iter().enumerate() {
            let keep = |name: &str, bytes: Vec<u8>| addon(other.inside.as_deref(), name, bytes);
            self.newest_file(other, &self.home.join("custom_worlds"), &format!("addons/{}-{i}", game.id), keep).await?;
        }
        Ok(())
    }

    /// Keep the newest version of a file from a GitHub project in `folder`. Offline, the one we already have will do.
    pub(crate) async fn newest_file(&self, release: &Release, folder: &Path, record: &str, keep: impl Fn(&str, Vec<u8>) -> Result<Kept>) -> Result<PathBuf> {
        std::fs::create_dir_all(folder).or_say(DISK)?;
        let record = self.data.join(format!("{record}.txt"));
        let have = std::fs::read_to_string(&record).unwrap_or_default();
        let (have_file, have) = have.split_once('\n').unwrap_or_default();
        let have_file = Some(folder.join(have_file)).filter(|f| f.is_file());
        // GitHub only answers so many questions an hour, so it isn't asked again right away.
        let checked = std::fs::metadata(&record).and_then(|m| m.modified()).ok().and_then(|t| t.elapsed().ok());
        if checked.is_some_and(|ago| ago < Duration::from_secs(600)) {
            if let Some(file) = have_file {
                return Ok(file);
            }
        }
        match self.newest_asset(release).await {
            Ok(asset) if have_file.is_none() || !asset.is_like(have) => {
                let (name, bytes) = match download(&asset.browser_download_url).await.and_then(|bytes| {
                    // Some sites answer with a page about the file instead of the file.
                    let start = String::from_utf8_lossy(&bytes[..bytes.len().min(100)]).trim_start_matches('\u{feff}').trim_start().to_lowercase();
                    if !asset.name.to_lowercase().contains(".htm") && (start.starts_with("<!doctype html") || start.starts_with("<html")) {
                        eprintln!("{} is a web page", asset.browser_download_url);
                        return Err(Error(DOWNLOAD.into()));
                    }
                    keep(&asset.name, bytes)
                }) {
                    Err(error) => return have_file.ok_or(error),
                    Ok(new) => new,
                };
                std::fs::write(folder.join("download.part"), bytes).or_say(DISK)?;
                if let Some(old) = have_file {
                    let _ = std::fs::remove_file(old);
                }
                let file = folder.join(&name);
                std::fs::rename(folder.join("download.part"), &file).or_say(DISK)?;
                std::fs::create_dir_all(record.parent().unwrap()).or_say(DISK)?;
                std::fs::write(record, format!("{name}\n{}", asset.stamp())).or_say(DISK)?;
                Ok(file)
            }
            Ok(_) => {
                let file = have_file.or_say(DOWNLOAD)?;
                let name = file.file_name().unwrap_or_default().to_string_lossy();
                std::fs::write(record, format!("{name}\n{have}")).or_say(DISK)?; // checked just now
                Ok(file)
            }
            Err(error) => have_file.ok_or(error),
        }
    }

    /// Some projects publish several things in one place, and some only ever publish previews. So this looks for the
    /// newest release that has the file, and only takes a preview if nothing else does.
    async fn newest_asset(&self, release: &Release) -> Result<Asset> {
        let pattern = regex::Regex::new(&format!("^(?:{})$", release.file)).or_say(BROKEN)?;
        let made_of = release.inside.as_ref().is_some_and(|i| i.contains('='));
        if release.repo.ends_with(".apworld") || made_of {
            // Not a project but the file itself. It doesn't say when it changed, so it's downloaded once a day.
            let day = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |t| t.as_secs() / 86400);
            let name = release.repo.rsplit('/').next().unwrap_or_default().into();
            return Ok(Asset { name, browser_download_url: release.repo.trim_start_matches('=').into(), created_at: String::new(), updated_at: day.to_string() });
        }
        let whole = |url: String| Asset { name: String::from_utf8_lossy(&unescape(url.split('?').next().unwrap_or_default().rsplit('/').next().unwrap_or_default())).into(), browser_download_url: url, created_at: String::new(), updated_at: String::new() };
        if release.repo == games::BEPINEX_BUILDS {
            let page = download(games::BEPINEX_BUILDS).await?;
            return regex::Regex::new(r#"/projects/bepinex_be/\d+/[^"\s]+\.zip"#).or_say(BROKEN)?.find_iter(&String::from_utf8_lossy(&page))
                .map(|found| whole(format!("https://builds.bepinex.dev{}", found.as_str())))
                .find(|asset| pattern.is_match(&asset.name)).or_say(DOWNLOAD);
        }
        if release.repo.starts_with(games::THUNDERSTORE) {
            let package: Value = serde_json::from_slice(&download(&release.repo).await?).or_say(DOWNLOAD)?;
            let url = package["latest"]["download_url"].as_str().or_say(DOWNLOAD)?;
            // Named after the mod, because each mod gets a folder with its file's name.
            let name = format!("{}.zip", release.repo.trim_end_matches('/').rsplit('/').next().unwrap_or("mod"));
            return Ok(Asset { name, ..whole(url.into()) });
        }
        if let Some(name) = release.repo.strip_prefix(games::HOLLOW_KNIGHT) {
            // Its players keep one list of every mod, and another with the part that wakes mods up.
            let list = download(&format!("https://raw.githubusercontent.com/hk-modding/modlinks/main/{}Links.xml", if name.is_empty() { "Api" } else { "Mod" })).await?;
            let after = if name.is_empty() { format!("<{} ", release.file) } else { format!(r"<Name>{}</Name>", regex::escape(name)) };
            let link = regex::Regex::new(&format!(r"(?s){after}.*?(https://[^\]\s]+)")).or_say(BROKEN)?;
            return link.captures(&String::from_utf8_lossy(&list)).map(|c| whole(c[1].into())).or_say(DOWNLOAD);
        }
        if let Some(file) = release.repo.strip_prefix('=') {
            return Ok(whole(file.into()));
        }
        if let Some(name) = release.repo.strip_prefix(games::VINTAGE_STORY) {
            let told: Value = serde_json::from_slice(&download(&format!("https://mods.vintagestory.at/api/mod/{name}")).await?).or_say(DOWNLOAD)?;
            return told["mod"]["releases"].as_array().into_iter().flatten().find(|r| r["retracted"].is_null()).and_then(|r| r["mainfile"].as_str()).map(|url| whole(url.into())).or_say(DOWNLOAD);
        }
        if release.repo.contains(games::ITCH) {
            return itch(&release.repo, &pattern).await;
        }
        if let Some(number) = release.repo.strip_prefix(games::GAMEBANANA) {
            let page: Value = serde_json::from_slice(&download(&format!("https://gamebanana.com/apiv11/Mod/{number}/DownloadPage")).await?).or_say(DOWNLOAD)?;
            let mut files: Vec<_> = page["_aFiles"].as_array().or_say(DOWNLOAD)?.iter().filter_map(|f| {
                let (name, url) = (f["_sFile"].as_str()?, f["_sDownloadUrl"].as_str()?);
                (pattern.is_match(name) && !name.contains(['/', '\\'])).then(|| (f["_tsDateAdded"].as_i64().unwrap_or(0), Asset { name: name.into(), ..whole(url.into()) }))
            }).collect();
            files.sort_by_key(|f| f.0);
            return files.pop().map(|f| f.1).or_say(DOWNLOAD);
        }
        if let Some(project) = release.repo.strip_prefix(games::GITLAB).map(|p| p.split("/-/").next().unwrap_or(p)) {
            let list: Value = serde_json::from_slice(&download(&format!("https://gitlab.com/api/v4/projects/{}/releases?per_page=30", project.replace('/', "%2F"))).await?).or_say(DOWNLOAD)?;
            return list.as_array().or_say(DOWNLOAD)?.iter().flat_map(|r| r["assets"]["links"].as_array().into_iter().flatten())
                .find_map(|l| {
                    let (name, url) = (l["name"].as_str()?, l["direct_asset_url"].as_str().or(l["url"].as_str())?);
                    let file = whole(url.into());
                    (pattern.is_match(&file.name) || pattern.is_match(name)).then_some(file)
                }).or_say(DOWNLOAD);
        }
        let url = match release.repo.starts_with("https://") {
            true => format!("{}/releases?limit=50", release.repo),
            false => format!("{}/repos/{}/releases?per_page=50", self.github, release.repo),
        };
        let mut preview = None;
        let mut others = vec![];
        for page in 1..=8 {
            let found: Vec<Published> = match download(&format!("{url}&page={page}")).await {
                Ok(told) => serde_json::from_slice(&told).or_say(DOWNLOAD)?,
                // GitHub only answers so many questions an hour, for everyone in a house together. Its pages are for people.
                Err(_) if page == 1 && !release.repo.starts_with("https://") => return from_pages(&release.repo, &pattern).await,
                Err(error) => return Err(error),
            };
            let last = found.len() < 50;
            for published in found {
                if others.len() < 20 {
                    others.extend(published.assets.iter().map(|a| a.name.clone()));
                }
                let Some(asset) = published.assets.into_iter().find(|a| pattern.is_match(&a.name) && !a.name.contains(['/', '\\'])) else { continue };
                if !published.prerelease {
                    return Ok(asset);
                }
                preview.get_or_insert(asset);
            }
            if last {
                break;
            }
        }
        preview.ok_or_else(|| format!("no {} in {}, but {others:?}", release.file, release.repo)).or_say(DOWNLOAD)
    }

    /// The settings a game has, for the wizard to ask about.
    pub async fn settings(&self, game: &Game) -> Result<Value> {
        self.install_addon(game).await?;
        *self.wizard.lock().await = None; // the add-on may just have been updated
        self.ask(game, json!({ "ask": "questions" })).await
    }

    /// How many checks a game has with these settings. None if its add-on can't tell without creating a real game.
    pub async fn checks(&self, game: &Game, options: &Value) -> Result<Option<u64>> {
        Ok(self.ask(game, json!({ "ask": "checks", "options": options })).await.ok().and_then(|a| a["checks"].as_u64()))
    }

    /// The name and settings in a file that a page made for this game.
    pub async fn read_settings(&self, game: &Game, file: &Path) -> Result<Value> {
        let text = std::fs::read(file).ok().filter(|t| t.len() < 1 << 20).and_then(|t| String::from_utf8(t).ok());
        let told = match text {
            Some(text) => self.ask(game, json!({ "ask": "file", "text": text })).await.unwrap_or_default(),
            None => Value::Null,
        };
        if told["options"].is_object() { Ok(told) } else { Err(Error(format!("That file isn't a settings file for {}. Its name ends in .yaml.", game.title))) }
    }

    async fn ask(&self, game: &Game, question: Value) -> Result<Value> {
        const FAILED: &str = "Couldn't read this game's settings. You can still play with the defaults.";
        let mut open = self.wizard.lock().await;
        let mut wizard = match open.take() {
            Some(wizard) if wizard.game == game.game => wizard,
            _ => {
                let log = std::fs::File::create(self.data.join("wizard.log")).or_say(DISK)?;
                let mut process = self.hook("wizard")?.arg(&game.game).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(log)
                    .kill_on_drop(true).spawn().or_say(BROKEN)?;
                let (ask, answers) = (process.stdin.take().or_say(FAILED)?, process.stdout.take().or_say(FAILED)?);
                let mut wizard = Wizard { game: game.game.clone(), process, ask, answers: BufReader::new(answers).lines() };
                wizard.answer(120).await.or_say(FAILED)?;
                wizard
            }
        };
        wizard.ask.write_all(format!("{question}\n").as_bytes()).await.or_say(FAILED)?;
        let answer = wizard.answer(60).await.or_say(FAILED)?;
        *open = Some(wizard); // only kept if it answered, so a stuck one is replaced
        if answer["error"] == true { Err(Error(FAILED.into())) } else { Ok(answer) }
    }

    /// Let go of the memory the wizard uses.
    pub async fn close_settings(&self) {
        *self.wizard.lock().await = None;
    }

    /// Create the shared game. Answers with the zip the lobby server wants.
    pub async fn create_game(&self, players: &[Player]) -> Result<Vec<u8>> {
        self.prepare().await?;
        let work = self.data.join("create");
        let _ = std::fs::remove_dir_all(&work);
        let (input, output) = (work.join("in"), work.join("out"));
        std::fs::create_dir_all(&input).or_say(DISK)?;
        std::fs::create_dir_all(&output).or_say(DISK)?;
        for (i, player) in players.iter().enumerate() {
            let game = player.game.as_deref().or_say("Someone hasn't picked a game yet.")?;
            let options = if player.options.is_object() { player.options.clone() } else { json!({}) };
            // JSON is also valid YAML, which is what Archipelago reads.
            let text = json!({ "name": player.name, "game": game, game: options }).to_string();
            std::fs::write(input.join(format!("{i:03}.yaml")), text).or_say(DISK)?;
        }
        let mut tries = 0;
        let done = loop {
            let run = self
                .hook("create")?
                .arg(json!(self.files()).to_string())
                .arg("--player_files_path").arg(&input)
                .arg("--outputpath").arg(&output)
                .kill_on_drop(true)
                .output();
            let done = tokio::time::timeout(Duration::from_secs(900), run)
                .await
                .or_say("Creating the game took too long. Try again, or try other settings.")?
                .or_say(BROKEN)?;
            let said = [&done.stdout[..], &done.stderr[..]].concat();
            let _ = std::fs::write(self.data.join("create.log"), &said);
            tries += 1;
            // Items are placed at random, and now and then they don't fit. Another roll usually does.
            if done.status.success() || tries == 4 || !String::from_utf8_lossy(&said).contains("FillError") {
                break done;
            }
        };
        let made = std::fs::read_dir(&output).or_say(DISK)?.flatten().map(|e| e.path())
            .find(|p| p.extension().is_some_and(|e| e == "zip"));
        let Some(file) = made.filter(|_| done.status.success()) else {
            return Err(Error("The game couldn't be created with these settings. Try again, or try other settings.".into()));
        };
        let bytes = std::fs::read(file).or_say(DISK)?;
        let _ = std::fs::remove_dir_all(&work);
        Ok(bytes)
    }

    async fn newest(&self, repo: &str) -> Result<Published> {
        let url = format!("{}/repos/{repo}/releases/latest", self.github);
        if let Ok(told) = download(&url).await {
            return serde_json::from_slice(&told).or_say(DOWNLOAD);
        }
        let page = reqwest::get(format!("https://github.com/{repo}/releases/latest")).await.or_say(DOWNLOAD)?;
        let tag = page.url().path().split_once("/releases/tag/").or_say(DOWNLOAD)?.1.to_string();
        serde_json::from_value(json!({ "tag_name": tag, "zipball_url": format!("https://github.com/{repo}/archive/refs/tags/{tag}.zip"), "assets": [] })).or_say(DOWNLOAD)
    }

    /// The folder this game is played from. Every shared game gets its own, so saves never mix and an update can't
    /// change a game halfway through.
    async fn folder(&self, game: &Game, files: &Files, code: &str) -> Result<PathBuf> {
        let folder = self.data.join("play").join(code).join(&game.id);
        if folder.exists() {
            return Ok(folder);
        }
        let store = self.data.join("files").join(&game.id);
        let latest = self.newest(&files.repo).await;
        let have = std::fs::read_to_string(store.join("version")).ok();
        match latest {
            Ok(latest) if have.as_ref() != Some(&latest.tag_name) => {
                let bytes = download(&latest.zipball_url).await?;
                let (to, keep) = (store.clone(), files.keep.clone());
                tokio::task::spawn_blocking(move || {
                    let _ = std::fs::remove_dir_all(&to);
                    unzip(&bytes, &keep, &to)?;
                    std::fs::write(to.join("version"), latest.tag_name).map_err(zip::result::ZipError::from)
                }).await.or_say(DISK)?.or_say(DISK)?;
            }
            Err(error) if have.is_none() => return Err(error),
            _ => {}
        }
        let (part, done) = (folder.with_extension("part"), folder.clone());
        tokio::task::spawn_blocking(move || {
            let _ = std::fs::remove_dir_all(&part);
            copy_all(&store, &part)?;
            std::fs::rename(&part, done)
        }).await.or_say(DISK)?.or_say(DISK)?;
        Ok(folder)
    }

    /// Install or update BizHawk, which plays the console games. Answers with how to start it.
    pub(crate) async fn emulator(&self, cores: &BTreeMap<String, String>) -> Result<serde_json::Value> {
        let release = Release {
            inside: None,
            repo: "TASEmulators/BizHawk".into(),
            file: if cfg!(windows) { r"BizHawk-.*win-x64\.zip" } else { r"BizHawk-.*linux-x64\.tar\.gz" }.into(),
        };
        let folder = self.data.join("bizhawk");
        let (program, stamp) = (folder.join("EmuHawk.exe"), folder.join("frapelago.txt"));
        let have = std::fs::read_to_string(&stamp).ok().filter(|_| program.is_file());
        match self.newest_asset(&release).await {
            Ok(asset) if have.as_ref() != Some(&asset.stamp()) => {
                // Unpacked over the old one, because players' saves are in there too. Not while it's open, though.
                let open = have.is_some() && std::fs::OpenOptions::new().append(true).open(&program).is_err();
                if !open {
                    let bytes = download(&asset.browser_download_url).await?;
                    let to = folder.clone();
                    tokio::task::spawn_blocking(move || {
                        std::fs::create_dir_all(&to)?;
                        if asset.name.ends_with(".zip") {
                            zip::ZipArchive::new(std::io::Cursor::new(bytes))?.extract(&to)?;
                        } else {
                            untar(&bytes, &to)?;
                        }
                        std::fs::write(stamp, asset.stamp()).map_err(zip::result::ZipError::from)
                    }).await.or_say(DISK)?.or_say(DISK)?;
                }
            }
            Err(error) if have.is_none() => return Err(error),
            _ => {}
        }
        let config = self.data.join("bizhawk.ini"); // the player's own settings from here on
        let mut settings = std::fs::read(&config).ok().and_then(|text| serde_json::from_slice(&text).ok()).filter(Value::is_object)
            .unwrap_or_else(|| json!({ "FirstBoot": false, "UpdateAutoCheckEnabled": false, "SkipOutdatedOsCheck": true }));
        // BizHawk stops to warn about settings from another version of itself, though it reads them fine.
        let name = std::fs::read_to_string(folder.join("frapelago.txt")).or_say(DISK)?;
        settings["PreferredCores"]["SNES"] = "BSNESv115+".into(); // the one Archipelago's games are made for
        settings["PreferredCores"]["PSX"] = "Nymashock".into();
        for (console, core) in cores {
            settings["PreferredCores"][console] = core.as_str().into();
        }
        // Its way of saying "whatever works, or no sound". Otherwise it stops to complain on a PC without speakers.
        if !(cfg!(windows) && (settings["SoundOutputMethod"] == 2 || settings["SoundOutputMethod"] == "OpenAL")) {
            settings["SoundOutputMethod"] = 3.into();
        }
        settings["LastWrittenFrom"] = name.split('-').nth(1).unwrap_or_default().into();
        std::fs::write(&config, settings.to_string()).or_say(DISK)?;
        let config = format!("--config={}", config.display());
        if cfg!(windows) {
            return Ok(json!({ "command": [program, config], "folder": folder, "env": {} }));
        }
        let mono = self.data.join("runtime/mono");
        let list = |parts: &[PathBuf]| parts.iter().map(|p| p.display().to_string()).collect::<Vec<_>>().join(":");
        Ok(json!({ "command": [mono.join("bin/mono"), program, config], "folder": folder, "env": {
            "LD_LIBRARY_PATH": list(&[folder.join("dll"), folder.clone(), mono.join("lib")]),
            "MONO_PATH": list(&[mono.join("lib/mono/4.5"), mono.join("lib/mono/4.5/Facades")]),
            "MONO_CFG_DIR": mono.join("etc"),
            "MONO_CRASH_NOFILE": "1",
            "MONO_WINFORMS_XIM_STYLE": "disabled",
        } }))
    }

    /// Install or update Dolphin, which plays GameCube and Wii games. Answers with how to start it. Every shared game
    /// keeps its saves in its own folder, because old ones would finish parts of the game right away.
    pub async fn dolphin(&self, saves: &Path, settings: &[String]) -> Result<Vec<String>> {
        let running = if cfg!(windows) { "Dolphin.exe" } else { "dolphin-emu" };
        if steam::is_running(running) {
            return Err(Error("Dolphin is already open. Close it, then press Play again.".into()));
        }
        let folder = self.data.join("dolphin");
        let stamp = folder.join("frapelago.txt");
        let have = std::fs::read_to_string(&stamp).ok();
        let kind = if cfg!(windows) { "7z" } else { "AppImage" };
        let newest = async {
            // Versions are named after their year and month, such as 2612 or 2603a.
            let tags: Vec<Value> = serde_json::from_slice(&download(&format!("{}/repos/dolphin-emu/dolphin/tags?per_page=100", self.github)).await?).or_say(DOWNLOAD)?;
            let named = regex::Regex::new(r"^\d{4}[a-z]?$").or_say(BROKEN)?;
            let version = tags.iter().filter_map(|t| t["name"].as_str()).filter(|n| named.is_match(n)).max().or_say(DOWNLOAD)?;
            Ok::<_, Error>(format!("{}/{version}/dolphin-{version}-x64.{kind}", games::DOLPHIN))
        };
        match newest.await {
            Ok(url) if have.as_ref() != Some(&url) => match download(&url).await {
                Ok(bytes) => {
                    let to = folder.clone();
                    tokio::task::spawn_blocking(move || unpack_dolphin(bytes, &to, &url)).await.or_say(DISK)??;
                }
                Err(error) if have.is_none() => return Err(error),
                Err(_) => {}
            },
            Err(error) if have.is_none() => return Err(error),
            _ => {}
        }
        let program = ["app/Dolphin-x64/Dolphin.exe", "app/usr/bin/dolphin-emu", "app/AppRun"].iter().map(|p| folder.join(p)).find(|p| p.is_file()).or_say(BROKEN)?;
        #[cfg(target_os = "linux")]
        pick_pango(&program, &folder).await?;
        let (cards, wii) = (saves.join("gamecube"), saves.join("wii"));
        for new in [&cards, &wii] {
            std::fs::create_dir_all(new).or_say(DISK)?;
        }
        let mut command = vec![program.display().to_string(), format!("--user={}", self.data.join("dolphin-settings").display())];
        let fixed = [
            "Dolphin.Analytics.PermissionAsked=True".to_string(),
            "Dolphin.AutoUpdate.UpdateTrack=".into(), // we do that
            "Dolphin.Core.SlotA=8".into(),            // saves as files in a folder
            format!("Dolphin.Core.GCIFolderAPath={}", cards.display()),
            format!("Dolphin.General.NANDRootPath={}", wii.display()),
            "Dolphin.Core.EnableCheats=False".into(),
            "Dolphin.Core.RAMOverrideEnable=False".into(),
        ];
        command.extend(fixed.iter().chain(settings).map(|s| format!("--config={s}")));
        Ok(command)
    }

    /// Write one of our scripts beside Archipelago's code, so it can import it, and get ready to run it.
    pub(crate) fn hook(&self, name: &str) -> Result<Command> {
        let script = format!("frapelago_{name}.py");
        std::fs::write(self.home.join("frapelago_open.py"), include_str!("../../hooks/open.py")).or_say(DISK)?;
        std::fs::write(self.home.join("frapelago_mend.py"), include_str!("../../hooks/mend.py")).or_say(DISK)?;
        std::fs::write(self.home.join("frapelago_crosswords.py"), include_str!("../../hooks/crosswords.py")).or_say(DISK)?;
        std::fs::write(self.home.join("frapelago_advancements.py"), include_str!("../../hooks/advancements.py")).or_say(DISK)?;
        std::fs::write(self.home.join("frapelago_connect.js"), games::CONNECT_PAGE).or_say(DISK)?;
        std::fs::write(self.home.join(&script), games::hook(name).or_say(BROKEN)?).or_say(DISK)?;
        Ok(self.command(&script))
    }

    /// Start a player's own game, already connected. Console games need the player's patch.
    pub async fn play(&self, game: &Game, connection: &Connection, patch: Option<Patch>, code: &str) -> Result<Option<Child>> {
        if let Play::Steam(about) = &game.play {
            return self.play_in_steam(game, about, connection).await.map(|_| None);
        }
        if let Play::Recipe(recipe) = &game.play {
            return self.play_recipe(game, recipe, connection, patch, code).await.map(Some);
        }
        self.install_addon(game).await?;
        let mut command = match &game.play {
            Play::Recipe(_) | Play::Steam(_) => return Ok(None), // handled above
            Play::Guided(Guided { client: None, .. }) => return Ok(None),
            Play::Guided(Guided { client: Some(client), .. }) => {
                let file = patch.map(|p| self.save_patch(game, p, &self.data.join("play").join(code), code)).transpose()?;
                let mut command = self.hook("client")?;
                command.arg(client).arg(login(connection)).arg(file.unwrap_or_default());
                command
            }
            Play::Component(name) => {
                let mut command = self.command("Launcher.py");
                command.arg(name).arg("--").arg(format!("archipelago://{}", login(connection)));
                command
            }
            Play::Hook(name) => {
                let folder = match &game.files {
                    Some(files) => self.folder(game, files, code).await?,
                    None => self.data.clone(),
                };
                let mut command = self.hook(name)?;
                command.arg(folder).arg(login(connection));
                command
            }
            Play::Console(Console { files, dolphin: Some(dolphin), .. }) => {
                let shown = self.files();
                let shown: BTreeMap<_, _> = files.iter().filter_map(|f| Some((&f.setting, shown.get(&f.setting)?))).collect();
                let disc = shown.values().next().or_say("Pick your own copy of this game first.")?;
                let play = self.data.join("play").join(code);
                let emulator = self.dolphin(&play.join(&game.id), &dolphin.settings).await?;
                for (disc, codes) in &dolphin.codes {
                    let folder = self.data.join("dolphin-settings/GameSettings");
                    std::fs::create_dir_all(&folder).or_say(DISK)?;
                    std::fs::write(folder.join(format!("{disc}.ini")), format!("[Gecko]\n$Archipelago\n{codes}\n[Gecko_Enabled]\n$Archipelago\n")).or_say(DISK)?;
                }
                let over = match (&dolphin.over, &patch) {
                    (Some(over), _) => {
                        let file = self.newest_file(over, &self.data.join("files").join(&game.id), &format!("mods/{}", game.id), as_it_is).await?;
                        Some(over_the_disc(disc, &std::fs::read(file).or_say(DISK)?, &play.join(format!("{} over", game.id)))?)
                    }
                    (None, Some(patch)) if dolphin.own_over => Some(over_the_disc(disc, &patch.bytes, &play.join(format!("{} over", game.id)))?),
                    _ => None,
                };
                let patch = patch.filter(|_| !dolphin.own_over);
                let disc = over.as_ref().unwrap_or(disc);
                let file = patch.map(|p| self.save_patch(game, p, &play, code)).transpose()?;
                let mut command = self.hook("dolphin")?;
                command.arg(file.unwrap_or_default()).arg(login(connection)).arg(json!(shown).to_string()).arg(json!(emulator).to_string())
                    .arg(&dolphin.client).arg(if dolphin.makes { Path::new("made") } else if dolphin.opens { Path::new("") } else { disc.as_path() });
                command
            }
            Play::Console(console) => {
                let emulator = self.emulator(&console.cores).await?;
                let mut files = self.files();
                if let Some(rom) = &console.rom {
                    let file = self.newest_file(rom, &self.data.join("files").join(&game.id), &format!("roms/{}", game.id), as_it_is).await?;
                    files.insert(console.files[0].setting.clone(), file);
                }
                files.retain(|setting, _| console.files.iter().any(|f| &f.setting == setting));
                if files.is_empty() {
                    return Err(Error("Pick your own copy of this game first.".into()));
                }
                let play = self.data.join("play").join(code);
                if let Some(bios) = files.remove("frapelago.ps1_bios") {
                    let folder = self.data.join("bizhawk/Firmware"); // it recognizes them by what's inside
                    std::fs::create_dir_all(&folder).or_say(DISK)?;
                    std::fs::copy(&bios, folder.join(bios.file_name().or_say(BROKEN)?)).or_say(DISK)?;
                }
                // BizHawk names saves after the file, so every shared game gets its own name.
                if console.make.is_some() || patch.is_none() && console.own.as_ref().is_none_or(|o| o.plain) {
                    for file in files.values_mut() {
                        *file = own_name(file, &play, &format!("{} {code}", game.id))?;
                    }
                }
                let file = patch.map(|p| self.save_patch(game, p, &self.data.join("play").join(code), code)).transpose()?;
                let mut command = self.hook(if console.own.is_some() { "own_client" } else if console.snes { "snes" } else { "bizhawk" })?;
                command.arg(file.unwrap_or_default()).arg(login(connection)).arg(json!(files).to_string()).arg(emulator.to_string());
                if let Some(own) = &console.own {
                    let script = match &own.from {
                        Some(repo) => {
                            let script = Release { repo: repo.clone(), file: regex::escape(&own.script), inside: None };
                            self.newest_file(&script, &self.data.join("files/scripts"), &format!("mods/{}", own.script), as_it_is).await?
                        }
                        None => own.script.clone().into(),
                    };
                    command.arg(&own.client).arg(script).arg(&play).arg(code).arg(if own.plain { "plain" } else { "" });
                } else if console.snes {
                    let file = if cfg!(windows) { r"sni-.*windows-amd64\.zip" } else { r"sni-.*linux-amd64\.tar\.xz" };
                    let sni = Release { repo: "alttpo/sni".into(), file: file.into(), inside: None };
                    command.arg(self.newest_file(&sni, &self.data.join("files/sni"), "mods/sni", as_it_is).await?).arg(console.page.as_deref().unwrap_or_default());
                } else {
                    if let Some(what) = console.make.as_ref().and_then(|m| m.strip_prefix("changer ")) {
                        command.arg(json!([self.changer().await?, vec![what.to_string()]].concat()).to_string());
                    } else {
                        command.args(&console.make);
                    }
                }
                command
            }
        };
        let log = std::fs::File::create(self.data.join("play.log")).or_say(DISK)?;
        command.stdout(log.try_clone().or_say(DISK)?).stderr(log).spawn().map(Some).or_say(BROKEN)
    }

    /// Put a player's own changes to a game in a folder.
    pub fn save_patch(&self, game: &Game, patch: Patch, folder: &Path, code: &str) -> Result<PathBuf> {
        std::fs::create_dir_all(folder).or_say(DISK)?;
        let file = folder.join(format!("{} {code}{}", game.id, patch.suffix));
        std::fs::write(&file, patch.bytes).or_say(DISK)?;
        Ok(file)
    }

    /// The game files the player has shown us, by the setting that wants them.
    pub(crate) fn files(&self) -> BTreeMap<String, PathBuf> {
        let text = std::fs::read(self.data.join("game-files.json")).unwrap_or_default();
        serde_json::from_slice(&text).unwrap_or_default()
    }

    /// The files the player still has to show us before they can play this.
    pub fn missing(&self, game: &Game) -> Vec<GameFile> {
        match &game.play {
            Play::Console(Console { rom: None, files, .. }) => self.not_shown(files),
            Play::Recipe(recipe) => self.not_shown(&recipe.files),
            _ => vec![],
        }
    }

    /// The files the host still has to show us before a shared game with this one can be created.
    pub fn missing_to_create(&self, game: &Game) -> Vec<GameFile> {
        self.not_shown(&game.create)
    }

    fn not_shown(&self, files: &[GameFile]) -> Vec<GameFile> {
        let have = self.files();
        files.iter().filter(|f| !have.get(&f.setting).is_some_and(|p| p.is_file())).cloned().collect()
    }

    /// Remember where the player keeps a game file, if it's one that works.
    pub fn show_file(&self, wanted: &GameFile, path: &Path) -> Result<()> {
        let mut file = std::fs::File::open(path).or_say("Couldn't open that file.")?;
        if !wanted.md5s.is_empty() {
            let mut sum = <md5::Md5 as md5::Digest>::new();
            std::io::copy(&mut file, &mut sum).or_say("Couldn't open that file.")?; // a bit at a time: a disc can be 8 GB
            let sum = format!("{:x}", md5::Digest::finalize(sum));
            if !wanted.md5s.iter().any(|m| m.eq_ignore_ascii_case(&sum)) {
                return Err(Error(format!("That file isn't the version of {} that works. Another region or release might.", wanted.title)));
            }
        }
        let mut path = path.to_path_buf();
        if wanted.page.is_some() { // people empty their downloads folder, so this one is kept
            let name = path.file_name().or_say(DISK)?.to_owned();
            let bytes = std::fs::read(&path).or_say("Couldn't open that file.")?;
            if !holds(wanted, &name.to_string_lossy(), &bytes) {
                return Err(Error(format!("That file isn't {}. Pick the one you just downloaded from its page.", wanted.title)));
            }
            let folder = self.data.join("shown").join(&wanted.setting);
            let _ = std::fs::remove_dir_all(&folder);
            std::fs::create_dir_all(&folder).or_say(DISK)?;
            path = folder.join(name);
            std::fs::write(&path, bytes).or_say(DISK)?;
        }
        let mut files = self.files();
        files.insert(wanted.setting.clone(), path);
        std::fs::write(self.data.join("game-files.json"), json!(files).to_string()).or_say(DISK)
    }

    /// Take in a mod the player just downloaded from its own page, once it's all there. True if it was.
    pub fn notice(&self, wanted: &GameFile, downloads: &Path, waiting: &mut Waiting) -> bool {
        arrived(wanted, downloads, waiting).is_some_and(|file| self.show_file(wanted, &file).is_ok())
    }

    /// Where a Steam game is on this computer, if it is.
    pub fn installed(&self, about: &games::Steam) -> Option<steam::Installed> {
        let shown = std::fs::read_to_string(self.data.join(format!("steam/{}.txt", about.app))).ok().map(PathBuf::from);
        shown.filter(|f| steam::program(f).is_some()).map(|f| steam::Installed::at(f, about.app)).or_else(|| steam::find(about.app))
    }

    /// Remember the folder the player pointed at.
    pub fn show_folder(&self, about: &games::Steam, folder: &Path) -> Result<()> {
        steam::program(folder).or_say("The game isn't in that folder. Pick the folder that has the game's .exe in it.")?;
        std::fs::create_dir_all(self.data.join("steam")).or_say(DISK)?;
        std::fs::write(self.data.join(format!("steam/{}.txt", about.app)), folder.to_str().or_say(DISK)?).or_say(DISK)
    }

    async fn play_in_steam(&self, game: &Game, about: &games::Steam, connection: &Connection) -> Result<()> {
        let folder = self.installed(about).or_say("Install this game in Steam first, then press Play again.")?.folder;
        // From here on, whoever still waits for the last time it was open leaves the mod alone.
        let key = folder.to_string_lossy().into_owned();
        let ours = steam::program(&folder).filter(|(program, _)| !steam::is_running(program)).map(|(program, _)| (program, crate::playing::begin(&key)));
        let opened = match self.mod_steam_game(game, about, connection).await {
            Ok(_) => steam::ask(&format!("rungameid/{}", about.app)),
            Err(error) => Err(error),
        };
        match (ours, &opened) {
            (Some((program, turn)), Ok(_)) => drop(tokio::spawn(steam::switch_off_after(folder, program, turn))),
            (Some((_, turn)), Err(_)) => crate::playing::finish(&key, turn, || drop(steam::off(&folder))),
            _ => {}
        }
        opened
    }

    /// Install or update the mod and switch it on. Answers with the name of the game's program.
    pub async fn mod_steam_game(&self, game: &Game, about: &games::Steam, connection: &Connection) -> Result<String> {
        self.prepare().await?;
        let found = self.installed(about).or_say("Install this game in Steam first, then press Play again.")?;
        let Some((program, is_64)) = steam::program(&found.folder) else {
            return Err(Error(if steam::is_for_linux(&found.folder) {
                "This needs the Windows version of the game. In Steam, right-click the game, pick Properties, then Compatibility, and choose Proton there. Then press Play again."
            } else {
                "Steam is still installing this game. Try again when it's done."
            }.into()));
        };
        if steam::is_running(&program) {
            return Err(Error("The game is already open. Close it, then press Play again.".into()));
        }
        if found.is_new() {
            steam::ask(&format!("rungameid/{}", about.app))?;
            return Err(Error("Steam is setting this game up. Once you see it open, close it and press Play again.".into()));
        }
        let kind = format!("{:?}-{}", about.loader, if is_64 { "x64" } else { "x86" }).to_lowercase();
        let read = |path: PathBuf| std::fs::read(path).or_say(BROKEN);
        let store = self.data.join("files").join(&kind);
        let loader = read(self.newest_file(&about.loader.release(is_64), &store, &format!("mods/{kind}"), as_it_is).await?)?;
        let mut mods = self.mods_for_steam(game, about).await?;
        if let Some(helper) = &about.helper {
            mods.push(("Frapelago.dll".into(), read(self.data.join(format!("runtime/mods/{helper}.dll")))?));
        }
        steam::install(&found.folder, &store, about.loader, &loader, &mods)?;
        if about.helper.is_none() {
            self.connect_mods(&steam::connect_file(&found.folder), steam::placed(&found.folder)).await;
        }
        steam::on(&found, &store, &where_to(connection)?)?;
        if about.helper.is_none() {
            self.relay(&steam::connect_file(&found.folder))?;
        }
        crate::recipe::fill_in(&about.boxes, &found, connection)?;
        Ok(program)
    }

    /// The game's mods as they are now, by name.
    async fn mods_for_steam(&self, game: &Game, about: &games::Steam) -> Result<Vec<(String, Vec<u8>)>> {
        let mut mods = vec![];
        for (i, release) in self.with_needed(game, &about.mods).await?.iter().enumerate() {
            let file = self.newest_file(release, &self.data.join("files").join(&game.id).join(i.to_string()), &format!("mods/{}-{i}", game.id), as_it_is).await?;
            let name = file.file_name().unwrap_or_default().to_string_lossy().into_owned();
            let mut bytes = std::fs::read(file).or_say(BROKEN)?;
            if [".rar", ".7z"].iter().any(|kind| name.to_lowercase().ends_with(kind)) {
                let mut zipped = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
                for (path, data) in crate::recipe::unpacked(&name, &bytes).or_say(BROKEN)?? {
                    zipped.start_file(path.to_string_lossy().replace('\\', "/"), zip::write::SimpleFileOptions::default()).or_say(DISK)?;
                    std::io::Write::write_all(&mut zipped, &data).or_say(DISK)?;
                }
                bytes = zipped.finish().or_say(DISK)?.into_inner();
            }
            mods.push((name, bytes));
        }
        Ok(mods)
    }

    /// Put the real mods in a pretend game, and tell how many of their files connect where we say.
    #[cfg(test)]
    pub(crate) async fn try_steam_mods(&self, game: &Game, about: &games::Steam, folder: &Path) -> Result<String> {
        std::fs::create_dir_all(folder).or_say(DISK)?;
        let mut loader = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        loader.start_file("winhttp.dll", zip::write::SimpleFileOptions::default()).or_say(DISK)?;
        loader.start_file("doorstop_config.ini", zip::write::SimpleFileOptions::default()).or_say(DISK)?;
        self.prepare().await?; // our own program for changing mods is in there
        let mods = self.mods_for_steam(game, about).await?;
        for (name, bytes) in &mods {
            if let Ok(zip) = zip::ZipArchive::new(std::io::Cursor::new(bytes)) {
                println!("STEAM HAS {} {name}: {:?}", game.title, zip.file_names().take(25).collect::<Vec<_>>());
            }
        }
        steam::install(folder, &self.data.join("store"), about.loader, &loader.finish().or_say(DISK)?.into_inner(), &mods)?;
        let placed = steam::placed(folder);
        if !placed.iter().any(|p| p.extension().is_some_and(|e| e.eq_ignore_ascii_case("dll"))) {
            return Err(Error("no mod in what was downloaded".into()));
        }
        std::fs::create_dir_all(folder.join("Game_Data")).or_say(DISK)?;
        std::fs::write(folder.join("Game_Data/app.info"), "Company\nGame").or_say(DISK)?;
        let found = steam::Installed { folder: folder.into(), prefix: folder.join("prefix") };
        if !cfg!(windows) { // there, this would land in the player's own folders
            let connection = Connection { address: "localhost:1234".into(), name: "Mika".into(), game: game.game.clone() };
            let filled = crate::recipe::fill_in(&about.boxes, &found, &connection)?;
            println!("BOXES {}: {} of {}", game.title, filled.len(), about.boxes.len());
        }
        let names: Vec<_> = placed.iter().filter(|p| p.extension().is_some_and(|e| e == "dll")).map(|p| p.file_name().unwrap_or_default().to_string_lossy().into_owned()).take(40).collect();
        Ok(format!("{:?}, {names:?}", self.connect_mods(&steam::connect_file(folder), placed).await))
    }

    /// Mods on Thunderstore name the other mods they build on, and so do those.
    async fn with_needed(&self, game: &Game, mods: &[Release]) -> Result<Vec<Release>> {
        let mut all = mods.to_vec();
        let record = self.data.join(format!("mods/{}-needed.json", game.id));
        let mut at = 0;
        while let Some(release) = all.get(at).cloned() {
            at += 1;
            if !release.repo.starts_with(games::THUNDERSTORE) {
                continue;
            }
            let package = match download(&release.repo).await {
                Ok(package) => package,
                // Offline, what it took last time will do.
                Err(error) => return std::fs::read(&record).ok().and_then(|text| serde_json::from_slice(&text).ok()).ok_or(error),
            };
            let package: Value = serde_json::from_slice(&package).or_say(DOWNLOAD)?;
            for needed in package["latest"]["dependencies"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                // "Author-Name-1.2.3". The mod loader is on the list too, but we bring that.
                let mut parts = needed.rsplitn(3, '-').skip(1);
                let (Some(name), Some(author)) = (parts.next(), parts.next()) else { continue };
                let repo = format!("{}{author}/{name}/", games::THUNDERSTORE);
                let loader = ["bepinexpack", "bepinex_", "melonloader"].iter().any(|l| name.to_lowercase().starts_with(l));
                if !loader && all.len() < 40 && !all.iter().any(|r| r.repo == repo) {
                    all.push(Release { repo, file: release.file.clone(), inside: None });
                }
            }
        }
        if all.len() > mods.len() {
            std::fs::create_dir_all(record.parent().unwrap()).or_say(DISK)?;
            std::fs::write(record, json!(all).to_string()).or_say(DISK)?;
        }
        Ok(all)
    }

    /// Switch off mods that were left on, in case Frapelago closed before it could. False if a game is still open with one.
    pub fn tidy(&self) -> bool {
        let mut done = true;
        for game in games::all() {
            if let Play::Recipe(recipe) = &game.play {
                done &= self.tidy_recipe(&game, recipe);
            }
            let Play::Steam(about) = &game.play else { continue };
            let Some(found) = self.installed(about) else { continue };
            if crate::playing::is(&found.folder.to_string_lossy()) {
                continue;
            }
            match steam::program(&found.folder) {
                Some((program, _)) if steam::is_running(&program) => done &= !steam::connect_file(&found.folder).exists(),
                Some(_) => drop(steam::off(&found.folder)),
                None => {}
            }
        }
        done
    }

    /// Forget the files of a shared game the player left.
    pub fn forget(&self, code: &str) {
        let _ = std::fs::remove_dir_all(self.data.join("play").join(code));
    }
}

impl Wizard {
    async fn answer(&mut self, seconds: u64) -> std::result::Result<Value, String> {
        match tokio::time::timeout(Duration::from_secs(seconds), self.answers.next_line()).await {
            Ok(Ok(Some(line))) => serde_json::from_str(&line).map_err(|e| format!("the wizard said {line:?}: {e}")),
            Ok(Ok(None)) => Err(format!("the wizard stopped: {:?}", self.process.wait().await)),
            Ok(Err(error)) => Err(format!("the wizard can't be read: {error}")),
            Err(_) => Err(format!("the wizard said nothing for {seconds} seconds")),
        }
    }
}

impl Asset {
    /// Whether this is what we have already. GitHub's pages don't say when a file changed.
    fn is_like(&self, have: &str) -> bool {
        have == self.stamp() || (self.created_at.is_empty() && self.updated_at.is_empty() && have.starts_with(&self.stamp()))
    }

    fn stamp(&self) -> String {
        format!("{}\n{}\n{}{}", self.name, self.browser_download_url.split('?').next().unwrap_or_default(), self.created_at, self.updated_at)
    }
}

/// "%2B" is a plus sign, and so on.
fn unescape(text: &str) -> Vec<u8> {
    let mut plain = vec![];
    let mut rest = text.as_bytes();
    while let Some((&first, after)) = rest.split_first() {
        let code = (first == b'%').then(|| after.get(..2)).flatten().and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u8::from_str_radix(h, 16).ok());
        plain.push(code.unwrap_or(first));
        rest = if code.is_some() { &after[2..] } else { after };
    }
    plain
}

pub(crate) fn as_it_is(name: &str, bytes: Vec<u8>) -> Result<Kept> {
    Ok((name.into(), bytes))
}

/// Archipelago only loads an add-on whose file is named after the folder inside it, and some are named differently.
fn addon(inside: Option<&str>, name: &str, bytes: Vec<u8>) -> Result<Kept> {
    const BAD: &str = "This game's add-on is damaged. Its author may have to fix it.";
    if [".7z", ".rar"].iter().any(|e| name.to_lowercase().ends_with(e)) {
        let mut packed = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        for (path, bytes) in crate::recipe::unpacked(name, &bytes).or_say(BAD)?? {
            packed.start_file(path.to_string_lossy().replace('\\', "/"), zip::write::SimpleFileOptions::default()).or_say(BAD)?;
            std::io::copy(&mut &bytes[..], &mut packed).or_say(BAD)?;
        }
        return addon(inside, "", packed.finish().or_say(BAD)?.into_inner());
    }
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(&bytes)).or_say(BAD)?;
    if let Some((name, folder)) = inside.and_then(|i| i.split_once('=')) {
        // Its author only publishes what it's made of.
        let mut packed = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        for i in 0..archive.len() {
            let mut file = archive.by_index(i).or_say(BAD)?;
            let path = file.name().split_once('/').map(|p| p.1)
                .filter(|p| p.get(..folder.len()).is_some_and(|start| start.eq_ignore_ascii_case(folder))) // on Windows, two that only differ in that are one
                .map(|p| format!("{name}/{}", &p[folder.len()..]));
            let Some(path) = path.filter(|p| *p != format!("{name}/")) else { continue };
            if path.ends_with('/') {
                packed.add_directory(path, zip::write::SimpleFileOptions::default()).or_say(BAD)?;
            } else {
                packed.start_file(path, zip::write::SimpleFileOptions::default()).or_say(BAD)?;
                std::io::copy(&mut file, &mut packed).or_say(BAD)?;
            }
        }
        return addon(None, name, packed.finish().or_say(BAD)?.into_inner());
    }
    if let Some(inside) = inside {
        let path = archive.file_names().find(|n| n.rsplit('/').next() == Some(inside)).map(String::from).or_say(BAD)?;
        let mut found = vec![];
        std::io::copy(&mut archive.by_name(&path).or_say(BAD)?, &mut found).or_say(BAD)?;
        return addon(None, inside, found);
    }
    if archive.file_names().any(|n| n.contains('\\')) {
        // Made by a Windows tool that writes paths in a way Python can't load.
        let mut fixed = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        for i in 0..archive.len() {
            let mut file = archive.by_index(i).or_say(BAD)?;
            let path = file.name().replace('\\', "/");
            if !path.ends_with('/') {
                fixed.start_file(path, zip::write::SimpleFileOptions::default()).or_say(BAD)?;
                std::io::copy(&mut file, &mut fixed).or_say(BAD)?;
            }
        }
        return addon(None, name, fixed.finish().or_say(BAD)?.into_inner());
    }
    if !archive.file_names().any(|n| n.ends_with("/__init__.py")) {
        let packed = archive.file_names().find(|n| n.ends_with(".apworld")).map(String::from);
        if let Some(path) = packed {
            let mut found = vec![]; // packed once more
            std::io::copy(&mut archive.by_name(&path).or_say(BAD)?, &mut found).or_say(BAD)?;
            return addon(None, name, found);
        }
    }
    let start = archive.file_names().filter(|n| n.ends_with("/__init__.py")).min_by_key(|n| n.len()).or_say(BAD)?;
    let name = format!("{}.apworld", start.split('/').next().unwrap_or(name));
    drop(archive);
    Ok((name, bytes))
}

/// How Archipelago's programs are told who to connect as.
pub(crate) fn login(connection: &Connection) -> String {
    let name: String = connection.name.bytes()
        .map(|b| if b.is_ascii_alphanumeric() { (b as char).to_string() } else { format!("%{b:02X}") })
        .collect();
    // "None" is how Archipelago's own links say there is no password. Its clients refuse a name on its own.
    format!("{name}:None@{}", connection.address)
}

async fn download(url: &str) -> Result<Vec<u8>> {
    let http = reqwest::Client::builder().user_agent("Frapelago").connect_timeout(Duration::from_secs(20)).read_timeout(Duration::from_secs(60)).build().or_say(DOWNLOAD)?;
    let once = || async { http.get(url).send().await?.error_for_status()?.bytes().await };
    let mut got = once().await;
    for wait in [2, 6] { // connections drop halfway, and servers have bad moments
        if !matches!(&got, Err(e) if !e.status().is_some_and(|s| s.is_client_error())) {
            break;
        }
        tokio::time::sleep(Duration::from_secs(wait)).await;
        got = once().await;
    }
    Ok(got.or_say(DOWNLOAD)?.to_vec())
}

/// The newest file like this on the pages where GitHub shows a project's releases.
pub(crate) async fn from_pages(repo: &str, pattern: &regex::Regex) -> Result<Asset> {
    let [list, file] = [format!(r#"src="(https://github\.com/{repo}/releases/expanded_assets/[^"]+)""#), format!(r#"href="(/{repo}/releases/download/[^"]+)""#)].map(|r| regex::Regex::new(&format!("(?i){r}")));
    let (list, file) = (list.or_say(BROKEN)?, file.or_say(BROKEN)?);
    for page in 1..=3 {
        let page = download(&format!("https://github.com/{repo}/releases?page={page}")).await?;
        let lists: Vec<String> = list.captures_iter(&String::from_utf8_lossy(&page)).map(|c| c[1].to_string()).collect();
        if lists.is_empty() {
            break;
        }
        for list in lists {
            let files = download(&list).await?;
            for link in file.captures_iter(&String::from_utf8_lossy(&files)) {
                let name = String::from_utf8_lossy(&unescape(link[1].rsplit('/').next().unwrap_or_default())).into_owned();
                if pattern.is_match(&name) && !name.contains(['/', '\\']) {
                    return Ok(Asset { name, browser_download_url: format!("https://github.com{}", &link[1]), created_at: String::new(), updated_at: String::new() });
                }
            }
        }
    }
    Err(format!("nothing like {pattern} on the pages of {repo}")).or_say(DOWNLOAD)
}

/// The newest file on an itch.io page that anyone may have for free. Its links only work for a while, and are given out
/// the way the page's own Download button does it.
async fn itch(page: &str, pattern: &regex::Regex) -> Result<Asset> {
    let http = reqwest::Client::builder().user_agent("Frapelago").connect_timeout(Duration::from_secs(20)).read_timeout(Duration::from_secs(60)).build().or_say(DOWNLOAD)?;
    let find = |what: &str, text: &str| Some(regex::Regex::new(what).ok()?.captures(text)?[1].to_string());
    let unescape_html = |text: &str| [("&quot;", "\""), ("&#039;", "'"), ("&#43;", "+"), ("&#x3D;", "="), ("&amp;", "&")].iter().fold(text.to_string(), |t, (from, to)| t.replace(from, to));
    let first = http.get(page).send().await.and_then(|r| r.error_for_status()).or_say(DOWNLOAD)?;
    let page = first.url().as_str().trim_end_matches('/').to_string(); // people rename their pages
    let cookies_of = |reply: &reqwest::Response| reply.headers().get_all("set-cookie").iter().filter_map(|c| c.to_str().ok()?.split(';').next()).map(String::from).collect::<Vec<_>>();
    let mut cookies = cookies_of(&first);
    let mut text = first.text().await.or_say(DOWNLOAD)?;
    let token = unescape_html(&find(r#"name="csrf_token" value="([^"]+)""#, &text).or_say(DOWNLOAD)?);
    let ask = |url: String, cookies: &[String]| {
        let request = http.post(url).header("cookie", cookies.join("; ")).form(&[("csrf_token", &token)]);
        async move {
            let told: Value = serde_json::from_slice(&request.send().await.and_then(|r| r.error_for_status()).or_say(DOWNLOAD)?.bytes().await.or_say(DOWNLOAD)?).or_say(DOWNLOAD)?;
            told["url"].as_str().map(String::from).ok_or_else(|| told.to_string()).or_say(DOWNLOAD)
        }
    };
    let mut from = "view_game";
    if !text.contains("data-upload_id") {
        let list = ask(format!("{page}/download_url"), &cookies).await?; // it asks for a tip first
        let reply = http.get(list).header("cookie", cookies.join("; ")).send().await.and_then(|r| r.error_for_status()).or_say(DOWNLOAD)?;
        for new in cookies_of(&reply) {
            cookies.retain(|c| c.split('=').next() != new.split('=').next());
            cookies.push(new); // it knows by these that we may
        }
        text = reply.text().await.or_say(DOWNLOAD)?;
        from = "game_download";
    }
    let mut names = vec![];
    for part in text.split("data-upload_id=\"").skip(1) {
        let id: String = part.chars().take_while(char::is_ascii_digit).collect();
        let Some(mut name) = find(r#"title="([^"]+)" class="name""#, part).or_else(|| find(r#"class="name" title="([^"]+)""#, part)).map(|n| unescape_html(&n)) else { continue };
        let titled = if name.ends_with(".apworld") || !name.to_lowercase().contains("apworld") { name.clone() } else { format!("{name}.apworld") }; // some have a title there instead
        if (pattern.is_match(&name) || pattern.is_match(&titled)) && !name.contains(['/', '\\']) {
            name = titled;
            let changed = find(r#"(?s)class="(?:version_name|upload_date)"[^>]*>(?:\s*<abbr title=")?([^"<]+)"#, part).unwrap_or_default();
            let url = ask(format!("{page}/file/{id}?source={from}&as_props=1&after_download_lightbox=true"), &cookies).await?;
            return Ok(Asset { name, browser_download_url: url, created_at: changed, updated_at: id });
        }
        names.push(name);
    }
    Err(format!("nothing like {pattern} on {page}, but {names:?}")).or_say(DOWNLOAD)
}

/// Unpack one folder of a GitHub source zip, whose files all sit inside one more folder.
fn unzip(bytes: &[u8], keep: &str, to: &Path) -> zip::result::ZipResult<()> {
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(bytes))?;
    for i in 0..archive.len() {
        let mut file = archive.by_index(i)?;
        let Some(path) = file.enclosed_name() else { continue };
        let inside: PathBuf = path.components().skip(1).collect();
        if file.is_dir() || !inside.starts_with(keep) {
            continue;
        }
        let target = to.join(inside);
        std::fs::create_dir_all(target.parent().unwrap())?;
        std::io::copy(&mut file, &mut std::fs::File::create(&target)?)?;
        #[cfg(unix)]
        if file.unix_mode().is_some_and(|mode| mode & 0o100 != 0) {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(&target, std::fs::Permissions::from_mode(0o755))?;
        }
    }
    Ok(())
}

/// Unpack a mod that lies over a disc, and write down for Dolphin what goes with what.
fn over_the_disc(disc: &Path, zipped: &[u8], folder: &Path) -> Result<PathBuf> {
    let _ = std::fs::remove_dir_all(folder);
    zip::ZipArchive::new(std::io::Cursor::new(zipped)).and_then(|mut z| z.extract(folder)).or_say(BROKEN)?;
    let inside = folder.join("Riivolution");
    let root = if inside.join("Riivolution").is_dir() || inside.join("riivolution").is_dir() { inside } else { folder.to_path_buf() };
    let mut todo = vec![folder.to_path_buf()];
    let mut plan = None;
    while let Some(next) = todo.pop() {
        for entry in std::fs::read_dir(next).or_say(DISK)?.flatten() {
            let path = entry.path();
            if path.is_dir() {
                todo.push(path);
            } else if path.extension().is_some_and(|e| e.eq_ignore_ascii_case("xml")) {
                plan = Some(path);
            }
        }
    }
    let plan = plan.or_say(BROKEN)?;
    let text = std::fs::read_to_string(&plan).or_say(BROKEN)?;
    let parts = regex::Regex::new(r#"<(section|option)\b[^>]*?\bname\s*=\s*"([^"]*)""#).or_say(BROKEN)?;
    let (mut section, mut options) = (String::new(), vec![]);
    for part in parts.captures_iter(&text) {
        if &part[1] == "section" {
            section = part[2].to_string();
        } else {
            options.push(json!({ "section-name": section, "option-name": &part[2], "choice": 1 }));
        }
    }
    let to = folder.join("game.json");
    std::fs::write(&to, json!({
        "type": "dolphin-game-mod-descriptor", "version": 1, "base-file": disc,
        "riivolution": { "patches": [{ "xml": plan, "root": root, "options": options }] },
    }).to_string()).or_say(DISK)?;
    Ok(to)
}

/// The player's game under a name of its own. A disc's `.cue` only says where the disc is, so that one gets rewritten.
pub(crate) fn own_name(file: &Path, folder: &Path, name: &str) -> Result<PathBuf> {
    std::fs::create_dir_all(folder).or_say(DISK)?;
    let ending = file.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
    let ours = folder.join(format!("{name}.{ending}"));
    if ending == "cue" {
        let from = file.parent().or_say(BROKEN)?.display().to_string();
        let text = String::from_utf8_lossy(&std::fs::read(file).or_say(DISK)?).into_owned();
        let text = regex::Regex::new(r#"(?m)^(\s*FILE\s+")([^"]+)""#).or_say(BROKEN)?.replace_all(&text, |found: &regex::Captures| {
            format!("{}{}\"", &found[1], Path::new(&from).join(&found[2]).display())
        }).into_owned();
        std::fs::write(&ours, text).or_say(DISK)?;
    } else if !ours.exists() && std::fs::hard_link(file, &ours).is_err() {
        std::fs::copy(file, &ours).or_say(DISK)?;
    }
    Ok(ours)
}

/// Unpack BizHawk for Linux, whose files sit inside a folder named after its version.
fn untar(bytes: &[u8], to: &Path) -> std::io::Result<()> {
    for entry in tar::Archive::new(flate2::read::GzDecoder::new(bytes)).entries()? {
        let mut entry = entry?;
        let path = entry.path()?.into_owned();
        let mut parts = path.components().filter(|c| *c != Component::CurDir).peekable();
        parts.next_if(|c| c.as_os_str().to_string_lossy().starts_with("BizHawk-"));
        let inside: PathBuf = parts.collect();
        if inside.as_os_str().is_empty() || !inside.components().all(|c| matches!(c, Component::Normal(_))) {
            continue;
        }
        let target = to.join(inside);
        std::fs::create_dir_all(target.parent().unwrap_or(to))?;
        entry.unpack(target)?;
    }
    Ok(())
}

fn copy_all(from: &Path, to: &Path) -> std::io::Result<()> {
    std::fs::create_dir_all(to)?;
    for entry in std::fs::read_dir(from)? {
        let entry = entry?;
        let target = to.join(entry.file_name());
        if entry.path().is_dir() {
            copy_all(&entry.path(), &target)?;
        } else {
            std::fs::copy(entry.path(), target)?;
        }
    }
    Ok(())
}

/// Unpack a new Dolphin next to the old one, and only then swap them.
/// Dolphin brings Pango, a library for text, but not the one Pango itself needs. Where the computer's is too old for it
/// (Ubuntu 22.04), Dolphin only starts with the computer's own Pango. Newer computers need the one it brings.
#[cfg(target_os = "linux")]
async fn pick_pango(program: &Path, folder: &Path) -> Result<()> {
    let check = Command::new(program).arg("--version").envs(steam::own_libraries()).stdin(Stdio::null()).kill_on_drop(true).output();
    let clash = match tokio::time::timeout(Duration::from_secs(15), check).await {
        Ok(Ok(output)) => String::from_utf8_lossy(&output.stderr).contains("undefined symbol"),
        _ => false, // it did start, or something else is wrong
    };
    if clash {
        let (used, unused) = (folder.join("app/usr/lib"), folder.join("app/unused"));
        std::fs::create_dir_all(&unused).or_say(DISK)?;
        let is_used = used.join("libpango-1.0.so.0").exists();
        let (from, to) = if is_used { (&used, &unused) } else { (&unused, &used) };
        for file in std::fs::read_dir(from).or_say(DISK)?.flatten().filter(|f| f.file_name().to_string_lossy().starts_with("libpango")) {
            std::fs::rename(file.path(), to.join(file.file_name())).or_say(DISK)?;
        }
    }
    Ok(())
}

fn unpack_dolphin(bytes: Vec<u8>, folder: &Path, url: &str) -> Result<()> {
    let (part, app) = (folder.join("part"), folder.join("app"));
    let _ = std::fs::remove_dir_all(&part);
    std::fs::create_dir_all(&part).or_say(DISK)?;
    let new = if url.ends_with(".7z") {
        sevenz_rust2::decompress(std::io::Cursor::new(bytes), &part).or_say(DISK)?;
        part
    } else {
        // Unpacked, it also starts on computers that can't open an AppImage.
        let file = part.join("Dolphin.AppImage");
        std::fs::write(&file, bytes).or_say(DISK)?;
        #[cfg(unix)]
        std::fs::set_permissions(&file, std::os::unix::fs::PermissionsExt::from_mode(0o755)).or_say(DISK)?;
        let done = std::process::Command::new(&file).arg("--appimage-extract").current_dir(&part).stdout(Stdio::null()).status().or_say(DISK)?;
        done.success().then_some(()).or_say(DISK)?;
        let _ = std::fs::remove_file(file);
        part.join("squashfs-root")
    };
    if app.exists() && std::fs::remove_dir_all(&app).is_err() {
        return Ok(()); // it's open, so this waits for another time
    }
    std::fs::rename(new, app).or_say(DISK)?;
    std::fs::write(folder.join("frapelago.txt"), url).or_say(DISK)
}

/// The host, the port and the name, on a line each.
pub(crate) fn where_to(connection: &Connection) -> Result<String> {
    let (host, port) = connection.address.rsplit_once(':').or_say(BROKEN)?;
    Ok(format!("{host}\n{port}\n{}\n", connection.name))
}

/// A download we look out for, from when its page was opened.
pub struct Waiting {
    since: SystemTime,
    /// The files that came since: how they looked last time, and whether we looked inside that already.
    seen: HashMap<PathBuf, (u64, SystemTime, bool)>,
    pub heard: Heard,
}

/// What we can tell the player about the download we wait for.
#[derive(Clone, Debug, Default, PartialEq, serde::Serialize)]
#[serde(tag = "state", content = "name", rename_all = "lowercase")]
pub enum Heard {
    #[default]
    Nothing,
    /// Something is still coming in.
    Coming(String),
    /// Something came, but it's another file.
    Wrong(String),
}

impl Waiting {
    pub fn new() -> Self {
        Self { since: SystemTime::now() - Duration::from_secs(2), seen: HashMap::new(), heard: Heard::Nothing } // some disks only count in twos
    }
}

/// The download we wait for, if it's there and finished. Nothing older than the wait is opened, and nothing that is still growing.
fn arrived(wanted: &GameFile, downloads: &Path, waiting: &mut Waiting) -> Option<PathBuf> {
    // Nexus Mods puts the mod's number in the name of each file. Without it, another mod with the same kind of files could pass.
    let number = wanted.page.as_ref().and_then(|p| p.split_once("nexusmods.com/")?.1.split_once("/mods/")).map(|(_, rest)| format!("-{}-", rest.chars().take_while(char::is_ascii_digit).collect::<String>()));
    if matches!(waiting.heard, Heard::Coming(_)) {
        waiting.heard = Heard::Nothing; // unless it still is
    }
    for entry in std::fs::read_dir(downloads).ok()?.flatten() {
        let (path, name) = (entry.path(), entry.file_name().to_string_lossy().to_lowercase());
        let Ok(about) = entry.metadata() else { continue };
        let Ok(changed) = about.modified() else { continue };
        let came = about.created().map_or(changed, |c| c.max(changed)); // some browsers keep the date the file had on the site
        let unfinished = [".part", ".crdownload", ".download", ".tmp", ".opdownload"].iter().any(|e| name.ends_with(e));
        if about.is_file() && came >= waiting.since && unfinished {
            waiting.heard = Heard::Coming(shown(&path));
        }
        if !about.is_file() || came < waiting.since || unfinished || about.len() == 0 || about.len() > 2 << 30 {
            continue;
        }
        if number.as_ref().is_some_and(|n| !name.contains(n)) {
            waiting.heard = Heard::Wrong(shown(&path));
            continue;
        }
        let before = waiting.seen.insert(path.clone(), (about.len(), changed, false));
        match before {
            Some((size, when, looked)) if (size, when) == (about.len(), changed) => {
                if !looked {
                    let Ok(bytes) = std::fs::read(&path) else { continue }; // the browser or a virus scanner still has it
                    if holds(wanted, &name, &bytes) {
                        return Some(path);
                    }
                    waiting.heard = Heard::Wrong(shown(&path));
                }
                waiting.seen.insert(path, (size, when, true));
            }
            _ => waiting.heard = Heard::Coming(shown(&path)), // new, or still growing: look again next time
        }
    }
    None
}

/// A download's name, without what the browser adds until it's finished.
fn shown(path: &Path) -> String {
    let name = path.file_name().unwrap_or_default().to_string_lossy();
    let name = [".part", ".crdownload", ".download", ".tmp", ".opdownload"].iter().find_map(|e| name.strip_suffix(e)).unwrap_or(&name);
    name.chars().take(60).collect()
}

/// Whether a download is the one that was asked for.
fn holds(wanted: &GameFile, name: &str, bytes: &[u8]) -> bool {
    let Some(has) = wanted.has.as_ref().and_then(|h| regex::Regex::new(&format!("(?i)^(?:.*/)?(?:{h})$")).ok()) else { return true };
    has.is_match(name) || crate::recipe::unpacked(name, bytes).and_then(|files| files.ok())
        .is_some_and(|files| files.iter().any(|(path, _)| has.is_match(&path.to_string_lossy().replace('\\', "/"))))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn games_get_a_name_of_their_own() {
        let folder = tempfile::tempdir().unwrap();
        let (cue, play) = (folder.path().join("Game.cue"), folder.path().join("play"));
        std::fs::write(&cue, "FILE \"Game.bin\" BINARY\r\n  TRACK 01 MODE2/2352\r\n").unwrap();
        let ours = std::fs::read_to_string(own_name(&cue, &play, "game CODE").unwrap()).unwrap();
        assert_eq!(ours, format!("FILE \"{}\" BINARY\r\n  TRACK 01 MODE2/2352\r\n", folder.path().join("Game.bin").display()));
    }

    #[test]
    fn downloads_are_noticed() {
        let folder = tempfile::tempdir().unwrap();
        let (downloads, ap) = (folder.path().join("Downloads"), Archipelago::new(folder.path(), &folder.path().join("data")));
        std::fs::create_dir_all(&downloads).unwrap();
        std::fs::create_dir_all(folder.path().join("data")).unwrap();
        let zip = |inside: &str| {
            let mut zip = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
            zip.start_file(inside, zip::write::SimpleFileOptions::default()).unwrap();
            zip.finish().unwrap().into_inner()
        };
        let wanted: GameFile = serde_json::from_value(json!({ "setting": "frapelago.a", "title": "the mod", "page": "https://www.nexusmods.com/some/mods/33?tab=files", "has": "SubModule\\.xml" })).unwrap();
        let good = zip("Mod/SubModule.xml");
        std::fs::write(downloads.join("Old-33-1-0.zip"), &good).unwrap();
        let mut waiting = Waiting { since: SystemTime::now() + Duration::from_secs(60), seen: HashMap::new(), heard: Heard::Nothing };
        for _ in 0..3 { assert!(!ap.notice(&wanted, &downloads, &mut waiting), "that was there before") }
        std::fs::remove_file(downloads.join("Old-33-1-0.zip")).unwrap();

        let mut waiting = Waiting::new();
        std::fs::write(downloads.join("Other-34-1-0.zip"), &good).unwrap(); // another mod
        std::fs::write(downloads.join("Extra-33-1-0.zip"), zip("readme.txt")).unwrap(); // another file of this one
        std::fs::write(downloads.join("Mod-33-1-0.zip.part"), &good).unwrap();
        std::fs::write(downloads.join("Mod-33-1-0.zip"), &good[..good.len() / 2]).unwrap();
        for _ in 0..3 { assert!(!ap.notice(&wanted, &downloads, &mut waiting)) }
        std::fs::write(downloads.join("Mod-33-1-0.zip"), &good).unwrap();
        assert!(!ap.notice(&wanted, &downloads, &mut waiting), "it could still be growing");
        assert!(ap.notice(&wanted, &downloads, &mut waiting));
        std::fs::remove_dir_all(&downloads).unwrap();
        assert!(ap.files()["frapelago.a"].is_file(), "ours stays when the downloads are emptied");
        assert!(!ap.notice(&wanted, &downloads, &mut Waiting::new()), "no such folder");
    }

    #[test]
    fn mods_lie_over_a_disc() {
        let folder = tempfile::tempdir().unwrap();
        let mut zip = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        zip.start_file("Riivolution/riivolution/mod.xml", zip::write::SimpleFileOptions::default()).unwrap();
        std::io::Write::write_all(&mut zip, br#"<wiidisc><options><section name="A mod"><option id="x" name="On"><choice name="Yes"/></option></section></options></wiidisc>"#).unwrap();
        let made = over_the_disc(Path::new("game.iso"), &zip.finish().unwrap().into_inner(), &folder.path().join("over")).unwrap();
        let made: Value = serde_json::from_slice(&std::fs::read(made).unwrap()).unwrap();
        let patch = &made["riivolution"]["patches"][0];
        assert_eq!(patch["options"], json!([{ "section-name": "A mod", "option-name": "On", "choice": 1 }]));
        assert!(Path::new(patch["root"].as_str().unwrap()).join("riivolution/mod.xml").is_file());
    }

    #[test]
    fn addons_are_saved_the_way_archipelago_wants() {
        let zip = |files: &[(&str, &[u8])]| {
            let mut zip = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
            for (name, bytes) in files {
                zip.start_file(*name, zip::write::SimpleFileOptions::default()).unwrap();
                zip.write_all(bytes).unwrap();
            }
            zip.finish().unwrap().into_inner()
        };
        let good = zip(&[("archipelago.json", b"{}"), ("some_game/__init__.py", b""), ("some_game/a/__init__.py", b"")]);
        assert_eq!(super::addon(None, "Some Game-1.2.apworld", good.clone()).unwrap(), ("some_game.apworld".into(), good.clone()));
        let packed = zip(&[("readme.txt", b""), ("stuff/some_game.apworld", &good)]);
        assert_eq!(super::addon(Some("some_game.apworld"), "all.zip", packed).unwrap().1, good);
        let made_of = zip(&[("Repo-main/readme.txt", b""), ("Repo-main/worlds/thing/__init__.py", b"1")]);
        let (name, made) = super::addon(Some("some_game=worlds/thing/"), "main.zip", made_of).unwrap();
        assert_eq!(name, "some_game.apworld");
        assert_eq!(zip::ZipArchive::new(std::io::Cursor::new(made)).unwrap().file_names().collect::<Vec<_>>(), ["some_game/__init__.py"]);
        let (name, fixed) = super::addon(None, "x.apworld", zip(&[("some_game\\__init__.py", b"1")])).unwrap();
        assert_eq!(name, "some_game.apworld");
        assert!(zip::ZipArchive::new(std::io::Cursor::new(fixed)).unwrap().by_name("some_game/__init__.py").is_ok());
        let twice = zip(&[("some_game.apworld", &good)]);
        assert_eq!(super::addon(None, "Title.apworld", twice).unwrap(), ("some_game.apworld".into(), good.clone()));
        let wanted: super::GameFile = serde_json::from_value(serde_json::json!({ "setting": "a.b", "title": "the mod", "page": "https://x", "has": "x64/loader\\.dll" })).unwrap();
        assert!(super::holds(&wanted, "a.zip", &zip(&[("mod/x64/Loader.dll", b"")])));
        assert!(!super::holds(&wanted, "a.zip", &zip(&[("mod/readme.txt", b"")])));
        assert!(!super::holds(&wanted, "a.exe", b"MZ"));
        assert!(super::addon(None, "x.apworld", b"nonsense".to_vec()).is_err());
    }
}
