//! Runs the copy of Archipelago that ships inside Frapelago. Players never see it.

use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::Duration;

use serde::Deserialize;
use serde_json::json;
use tokio::process::{Child, Command};

use crate::games::{Game, Release};
use crate::lobby::{Connection, Player};
use crate::{Error, OrSay, Result};

const BROKEN: &str = "Frapelago is missing some of its files. Please install it again.";
const DISK: &str = "Couldn't write to your disk. Is it full?";
const DOWNLOAD: &str = "Couldn't download the game's add-on. Check your internet connection and try again.";

pub struct Archipelago {
    python: PathBuf,
    shipped: PathBuf,
    data: PathBuf,
    /// Our own writable copy: Archipelago keeps its settings and add-ons next to its code.
    home: PathBuf,
}

#[derive(Deserialize)]
struct LatestRelease {
    assets: Vec<Asset>,
}

#[derive(Deserialize)]
struct Asset {
    name: String,
    browser_download_url: String,
    updated_at: String,
}

impl Archipelago {
    /// `runtime` holds `python` and `archipelago`, made by `app/tools/bundle.sh`.
    pub fn new(runtime: &Path, data: &Path) -> Self {
        let python = if cfg!(windows) { "python/python.exe" } else { "python/bin/python3" };
        Self {
            python: runtime.join(python),
            shipped: runtime.join("archipelago"),
            data: data.into(),
            home: data.join("archipelago"),
        }
    }

    fn command(&self, script: &str) -> Command {
        let mut command = Command::new(&self.python);
        command.arg(script).current_dir(&self.home).stdin(Stdio::null());
        command.env("SKIP_REQUIREMENTS_UPDATE", "1").env("PYTHONDONTWRITEBYTECODE", "1").env("PYTHONUTF8", "1");
        command.env_remove("PYTHONHOME").env_remove("PYTHONPATH");
        #[cfg(windows)]
        command.creation_flags(0x0800_0000); // no black console window
        command
    }

    /// Put our writable copy in place, again after each Frapelago update. Add-ons and settings stay.
    pub async fn prepare(&self) -> Result<()> {
        let stamp = std::fs::read_to_string(self.shipped.join("frapelago-version")).or_say(BROKEN)?;
        if std::fs::read_to_string(self.home.join("frapelago-version")).is_ok_and(|have| have == stamp) {
            return Ok(());
        }
        let (from, to) = (self.shipped.clone(), self.home.clone());
        tokio::task::spawn_blocking(move || {
            for folder in ["worlds", "data"] {
                match std::fs::remove_dir_all(to.join(folder)) {
                    Err(e) if e.kind() != std::io::ErrorKind::NotFound => return Err(e),
                    _ => {}
                }
            }
            let _ = std::fs::remove_file(to.join("frapelago-version"));
            copy_all(&from, &to)?;
            std::fs::write(to.join("frapelago-version"), stamp) // last, so a half copy is done over
        })
        .await
        .or_say(DISK)?
        .or_say(DISK)
    }

    /// Install or update the newest add-on for a game. Offline, an add-on we already have is good enough.
    pub async fn install_addon(&self, game: &Game) -> Result<()> {
        self.prepare().await?;
        let Some(release) = &game.addon else { return Ok(()) };
        let folder = self.home.join("custom_worlds");
        std::fs::create_dir_all(&folder).or_say(DISK)?;
        let record = self.data.join("addons").join(format!("{}.txt", game.id));
        let have = std::fs::read_to_string(&record).unwrap_or_default();
        let have_file = have.lines().next().filter(|f| !f.is_empty() && folder.join(f).is_file());
        match newest(release).await {
            Ok(asset) if have_file.is_none() || have != asset.stamp() => {
                let bytes = download(&asset.browser_download_url).await?;
                std::fs::write(folder.join("addon.part"), bytes).or_say(DISK)?;
                if let Some(old) = have_file {
                    let _ = std::fs::remove_file(folder.join(old));
                }
                std::fs::rename(folder.join("addon.part"), folder.join(&asset.name)).or_say(DISK)?;
                std::fs::create_dir_all(record.parent().unwrap()).or_say(DISK)?;
                std::fs::write(record, asset.stamp()).or_say(DISK)
            }
            Ok(_) => Ok(()),
            Err(_) if have_file.is_some() => Ok(()),
            Err(error) => Err(error),
        }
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
        let run = self
            .command("Generate.py")
            .arg("--player_files_path").arg(&input)
            .arg("--outputpath").arg(&output)
            .kill_on_drop(true)
            .output();
        let done = tokio::time::timeout(Duration::from_secs(900), run)
            .await
            .or_say("Creating the game took too long. Try again, or try other settings.")?
            .or_say(BROKEN)?;
        let _ = std::fs::write(self.data.join("create.log"), [&done.stdout[..], &done.stderr[..]].concat());
        let made = std::fs::read_dir(&output).or_say(DISK)?.flatten().map(|e| e.path())
            .find(|p| p.extension().is_some_and(|e| e == "zip"));
        let Some(file) = made.filter(|_| done.status.success()) else {
            return Err(Error("The game couldn't be created with these settings. Try again, or try other settings.".into()));
        };
        let bytes = std::fs::read(file).or_say(DISK)?;
        let _ = std::fs::remove_dir_all(&work);
        Ok(bytes)
    }

    /// Start a player's own game, already connected.
    pub async fn play(&self, game: &Game, connection: &Connection) -> Result<Child> {
        self.install_addon(game).await?;
        let log = std::fs::File::create(self.data.join("play.log")).or_say(DISK)?;
        self.command("Launcher.py")
            .arg(&game.play.component)
            .arg("--")
            .arg(link(connection))
            .stdout(log.try_clone().or_say(DISK)?)
            .stderr(log)
            .spawn()
            .or_say(BROKEN)
    }
}

impl Asset {
    fn stamp(&self) -> String {
        format!("{}\n{}\n{}", self.name, self.browser_download_url, self.updated_at)
    }
}

fn link(connection: &Connection) -> String {
    let name: String = connection.name.bytes()
        .map(|b| if b.is_ascii_alphanumeric() { (b as char).to_string() } else { format!("%{b:02X}") })
        .collect();
    // "None" is how Archipelago's own links say there is no password. Its clients refuse a name on its own.
    format!("archipelago://{name}:None@{}", connection.address)
}

async fn newest(release: &Release) -> Result<Asset> {
    let url = format!("https://api.github.com/repos/{}/releases/latest", release.repo);
    let latest: LatestRelease = serde_json::from_slice(&download(&url).await?).or_say(DOWNLOAD)?;
    let pattern = regex::Regex::new(&format!("^(?:{})$", release.file)).or_say(BROKEN)?;
    latest.assets.into_iter()
        .find(|a| pattern.is_match(&a.name) && !a.name.contains(['/', '\\']))
        .or_say(DOWNLOAD)
}

async fn download(url: &str) -> Result<Vec<u8>> {
    let http = reqwest::Client::builder().user_agent("Frapelago").connect_timeout(Duration::from_secs(20)).build().or_say(DOWNLOAD)?;
    let response = http.get(url).send().await.and_then(|r| r.error_for_status()).or_say(DOWNLOAD)?;
    Ok(response.bytes().await.or_say(DOWNLOAD)?.to_vec())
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
