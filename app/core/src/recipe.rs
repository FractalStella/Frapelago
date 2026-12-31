//! Games that are set up from a recipe: what to download, where it goes, and what to open. Whatever goes in the
//! player's own copy of a game is written down first, and taken out again when they stop playing.

use std::collections::BTreeMap;
use std::path::{Component, Path, PathBuf};
use std::process::Stdio;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

use crate::archipelago::{as_it_is, login, Archipelago, BROKEN, DISK};
use crate::games::{Emulator, Game, Get, Recipe, Release};
use crate::lobby::{Connection, Patch};
use crate::{connect, emulators, playing, steam, Error, OrSay, Result};

/// Windows libraries that mods stand in for, so that the game opens them too.
const STAND_INS: &[&str] = &["dwmapi", "winmm", "dinput8", "dinput", "version", "winhttp", "xinput1_3", "xinput1_4", "xinput9_1_0", "d3d8", "d3d9", "d3d11", "d3d12", "d3dx9_43", "dxgi", "dsound", "dwrite", "xapofx1_5", "hid", "opengl32", "ddraw", "wsock32", "ws2_32", "bink2w64", "binkw32", "lua51", "steam_api", "steam_api64"];

/// A file we put somewhere of the player's, and what was there before.
#[derive(Debug, Serialize, Deserialize)]
struct Placed {
    path: PathBuf,
    before: Option<PathBuf>,
}

/// What we changed in one game, on disk before we change it, so it can always be undone.
struct Journal {
    list: PathBuf,
    store: PathBuf,
    placed: Vec<Placed>,
}

impl Journal {
    fn open(data: &Path, id: &str) -> Self {
        let store = data.join("placed").join(id);
        let list = store.join("list.json");
        let placed = match std::fs::read(&list) {
            Ok(text) => serde_json::from_slice(&text).unwrap_or_else(|_| {
                // Never lose the player's own files over a list we can't read.
                let _ = std::fs::rename(&store, data.join("placed").join(format!("{id} kept {}", std::process::id())));
                vec![]
            }),
            Err(_) => vec![],
        };
        Self { list, store, placed }
    }

    /// Get ready to write here: keep what is there now.
    fn about_to_write(&mut self, path: &Path) -> Result<()> {
        if self.placed.iter().any(|p| p.path == path) {
            return Ok(());
        }
        std::fs::create_dir_all(&self.store).or_say(DISK)?;
        let before = path.is_file().then(|| self.store.join(self.placed.len().to_string()));
        if let Some(copy) = &before {
            std::fs::copy(path, copy).or_say(DISK)?;
            std::fs::File::options().write(true).open(copy).and_then(|f| f.sync_all()).or_say(DISK)?;
        }
        self.placed.push(Placed { path: path.into(), before });
        // Whole or not at all, also when the power goes.
        let new = self.list.with_extension("new");
        std::fs::File::create(&new).and_then(|mut f| { std::io::Write::write_all(&mut f, json!(self.placed).to_string().as_bytes())?; f.sync_all() }).or_say(DISK)?;
        std::fs::rename(&new, &self.list).or_say(DISK)
    }

    /// Something of the player's is about to be changed by another program.
    fn keep(&mut self, path: &Path) -> Result<()> {
        if !path.is_dir() {
            return self.about_to_write(path);
        }
        let mut files = vec![];
        walk(path, &mut |file| { files.push(file.to_path_buf()); Ok(()) })?;
        files.iter().try_for_each(|file| self.about_to_write(file))
    }

    fn undo(mut self) -> Result<()> {
        while let Some(last) = self.placed.pop() {
            match &last.before {
                Some(copy) if copy.is_file() => { std::fs::copy(copy, &last.path).or_say(DISK)?; }
                Some(_) => {}
                None if last.path.is_dir() => std::fs::remove_dir_all(&last.path).or_say(DISK)?,
                None => match std::fs::remove_file(&last.path) {
                    Err(e) if e.kind() != std::io::ErrorKind::NotFound => return Err(e).or_say(DISK),
                    _ => {
                        // Folders that were only there for us go too. This stops at the first one with something in it.
                        let mut folder = last.path.parent();
                        while let Some(empty) = folder.filter(|f| std::fs::remove_dir(f).is_ok()) {
                            folder = empty.parent();
                        }
                    }
                }
            }
        }
        match std::fs::remove_dir_all(&self.store) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(e).or_say(DISK),
            _ => Ok(()),
        }
    }
}

pub(crate) type Files = Vec<(PathBuf, Vec<u8>)>;

/// The files in a download, whatever it's packed as. None if it's a plain file.
pub(crate) fn unpacked(name: &str, bytes: &[u8]) -> Option<Result<Files>> {
    let lower = name.to_lowercase();
    let good = |path: PathBuf| -> Option<PathBuf> {
        let path: PathBuf = path.components().filter(|c| *c != Component::CurDir).collect();
        (path.components().next().is_some() && path.components().all(|c| matches!(c, Component::Normal(_)))).then_some(path)
    };
    if lower.ends_with(".7z") || lower.ends_with(".rar") {
        return Some((|| {
            let folder = std::env::temp_dir().join(format!("frapelago-{}", std::process::id()));
            let _ = std::fs::remove_dir_all(&folder);
            if lower.ends_with(".7z") {
                sevenz_rust2::decompress(std::io::Cursor::new(bytes), &folder).or_say(DISK)?;
            } else {
                // The archive itself stays outside the folder, so it isn't taken for one of its files.
                let archive = folder.with_extension("rar");
                std::fs::write(&archive, bytes).or_say(DISK)?;
                let mut reader = unrar::Archive::new(&archive).open_for_processing().or_say(DISK)?;
                while let Some(entry) = reader.read_header().or_say(DISK)? {
                    let path = good(entry.entry().filename.to_string_lossy().replace('\\', "/").into()).filter(|_| entry.entry().is_file());
                    reader = match path { Some(path) => entry.extract_to(folder.join(path)), None => entry.skip() }.or_say(DISK)?;
                }
                let _ = std::fs::remove_file(archive);
            }
            let mut files = vec![];
            walk(&folder, &mut |path| {
                files.push((path.strip_prefix(&folder).or_say(DISK)?.to_path_buf(), std::fs::read(path).or_say(DISK)?));
                Ok(())
            })?;
            let _ = std::fs::remove_dir_all(&folder);
            Ok(files)
        })());
    }
    if lower.ends_with(".tar.gz") || lower.ends_with(".tgz") {
        return Some((|| {
            let mut files = vec![];
            for entry in tar::Archive::new(flate2::read::GzDecoder::new(bytes)).entries().or_say(DISK)? {
                let mut entry = entry.or_say(DISK)?;
                let path = entry.path().or_say(DISK)?.into_owned();
                let Some(path) = good(path).filter(|_| entry.header().entry_type().is_file()) else { continue };
                let mut data = vec![];
                std::io::copy(&mut entry, &mut data).or_say(DISK)?;
                files.push((path, data));
            }
            Ok(files)
        })());
    }
    // Some authors sign their zip, which puts a few bytes in front of it.
    let signed = || lower.ends_with(".zip") && zip::ZipArchive::new(std::io::Cursor::new(bytes)).is_ok();
    if !(bytes.starts_with(b"PK\x03\x04") || signed()) || [".apworld", ".jar", ".ccmod", ".geode", ".sdkmod", ".lmlm", ".xpi"].iter().any(|e| lower.ends_with(e)) {
        return None;
    }
    Some((|| {
        let mut archive = zip::ZipArchive::new(std::io::Cursor::new(bytes)).or_say(DISK)?;
        let mut files = vec![];
        for i in 0..archive.len() {
            let mut file = archive.by_index(i).or_say(DISK)?;
            let name = file.name().replace('\\', "/");
            let Some(path) = good(name.clone().into()).filter(|_| !file.is_dir() && !name.ends_with('/')) else { continue };
            let mut data = vec![];
            std::io::copy(&mut file, &mut data).or_say(DISK)?;
            files.push((path, data));
        }
        Ok(files)
    })())
}

fn walk(folder: &Path, each: &mut impl FnMut(&Path) -> Result<()>) -> Result<()> {
    for entry in std::fs::read_dir(folder).or_say(DISK)? {
        let path = entry.or_say(DISK)?.path();
        if path.is_dir() { walk(&path, each)? } else { each(&path)? }
    }
    Ok(())
}

/// Windows doesn't mind whether it's `mods` or `Mods`, and authors rely on that. Linux does.
fn as_it_is_spelled(path: &Path) -> PathBuf {
    let mut real = PathBuf::new();
    for part in path.components() {
        let next = real.join(part);
        let name = part.as_os_str().to_string_lossy().to_lowercase();
        real = if !name.contains('*') && (cfg!(windows) || next.exists()) { next } else {
            let (start, end) = name.split_once('*').unwrap_or((&name, "")); // a star stands for a version number
            let found = std::fs::read_dir(&real).into_iter().flatten().flatten().find(|e| {
                let there = e.file_name().to_string_lossy().to_lowercase();
                if name.contains('*') { there.starts_with(start) && there.ends_with(end) } else { there == name }
            });
            found.map_or(next, |e| e.path())
        };
    }
    real
}

/// Fill in the places and the connection.
fn fill(text: &str, values: &BTreeMap<&str, String>) -> String {
    values.iter().fold(text.to_string(), |text, (name, value)| text.replace(&format!("{{{name}}}"), value))
}

fn write(path: &Path, bytes: &[u8]) -> Result<()> {
    std::fs::create_dir_all(path.parent().or_say(DISK)?).or_say(DISK)?;
    std::fs::write(path, bytes).or_say(DISK)?;
    #[cfg(unix)]
    if bytes.starts_with(b"\x7fELF") || bytes.starts_with(b"#!") {
        std::fs::set_permissions(path, std::os::unix::fs::PermissionsExt::from_mode(0o755)).or_say(DISK)?;
    }
    Ok(())
}

/// Write what a mod wants to know in one of its files.
fn settle(file: &crate::games::Write, path: &Path, values: &BTreeMap<&str, String>) -> Result<()> {
    let written = if path.extension().is_some_and(|e| e == "json") || file.text.starts_with('{') && file.merge {
        let safe = |value: &String| json!(value).to_string().trim_matches('"').to_string();
        fill(&file.text, &values.iter().map(|(name, value)| (*name, safe(value))).collect())
    } else {
        fill(&file.text, values)
    };
    let written = if file.merge {
        connect::merged(&std::fs::read_to_string(path).unwrap_or_default(), &written, written.starts_with('{'))
    } else {
        written
    };
    write(path, written.as_bytes())
}

/// Fill in the boxes of a mod in a Steam game, in the files it remembers them in. One that can't be found is left out,
/// because the player can still type there.
pub(crate) fn fill_in(boxes: &[crate::games::Write], game: &steam::Installed, connection: &Connection) -> Result<Vec<PathBuf>> {
    let mut values = homes((!cfg!(windows)).then_some(&game.prefix));
    let (host, port) = connection.address.rsplit_once(':').or_say(BROKEN)?;
    for (name, value) in [("host", host), ("port", port), ("address", &connection.address), ("name", &connection.name)] {
        values.insert(name, value.into());
    }
    values.insert("game", game.folder.display().to_string());
    if let Some(folder) = connect::unity(&game.folder, Path::new(&values["user"])) {
        values.insert("unity", folder.display().to_string());
    }
    let mut filled = vec![];
    for file in boxes {
        let mut to = file.to.clone();
        if let Some((name, rest)) = to.strip_prefix("{by ").and_then(|t| t.split_once('}')) {
            let Some(beside) = steam::placed(&game.folder).into_iter().find(|p| p.file_name().is_some_and(|n| is_called(&n.to_string_lossy(), name))) else { continue };
            to = format!("{}{rest}", beside.parent().or_say(DISK)?.display());
        }
        let to = fill(&to, &values);
        if !to.contains('{') {
            let path = as_it_is_spelled(Path::new(&to));
            settle(file, &path, &values)?;
            filled.push(path);
        }
    }
    Ok(filled)
}

/// Some authors put the version in a file's name, so `*` stands for anything.
fn is_called(file: &str, name: &str) -> bool {
    let (file, name) = (file.to_lowercase(), name.to_lowercase());
    match name.split_once('*') {
        Some((start, end)) => file.len() >= start.len() + end.len() && file.starts_with(start) && file.ends_with(end),
        None => file == name,
    }
}

/// Change one file into the player's own version, with the changes an author published.
fn change(file: &Path, changes: &[u8]) -> Result<Vec<u8>> {
    const WRONG: &str = "The mod doesn't fit this version of the game. Update the game in Steam, or wait for its author to update the mod.";
    if changes.starts_with(b"BSDIFF40") {
        let before = std::fs::read(file).or_say(WRONG)?;
        let mut after = vec![];
        qbsdiff::Bspatch::new(changes).or_say(WRONG)?.apply(&before, &mut after).or_say(WRONG)?;
        return Ok(after);
    }
    if changes.starts_with(b"BPS1") {
        return bps(&std::fs::read(file).or_say(WRONG)?, changes).or_say(WRONG);
    }
    let work = std::env::temp_dir().join(format!("frapelago-change-{}", std::process::id()));
    std::fs::create_dir_all(&work).or_say(DISK)?;
    std::fs::write(work.join("changes"), changes).or_say(DISK)?;
    let done = xdelta_rs::decode(Some(file), &work.join("changes"), &work.join("after"), &mut |_| {}).or_say(WRONG).and_then(|_| std::fs::read(work.join("after")).or_say(DISK));
    let _ = std::fs::remove_dir_all(work);
    done
}

/// A kind of change that is common for old games: github.com/Alcaro/Flips says how it works.
fn bps(before: &[u8], changes: &[u8]) -> Option<Vec<u8>> {
    fn number(body: &[u8], at: &mut usize) -> Option<usize> {
        let (mut all, mut shift) = (0usize, 1usize);
        loop {
            let byte = *body.get(*at)? as usize;
            *at += 1;
            all = all.checked_add((byte & 0x7f).checked_mul(shift)?)?;
            if byte & 0x80 != 0 {
                return Some(all);
            }
            shift = shift.checked_mul(128)?;
            all = all.checked_add(shift)?;
        }
    }
    let body = changes.get(..changes.len().checked_sub(12)?)?;
    let mut at = 4;
    let (from, to, about) = (number(body, &mut at)?, number(body, &mut at)?, number(body, &mut at)?);
    if from != before.len() || to > 1 << 32 {
        return None;
    }
    at = at.checked_add(about)?;
    let (mut after, mut old, mut new) = (Vec::new(), 0usize, 0usize);
    while at < body.len() {
        let what = number(body, &mut at)?;
        let (kind, long) = (what & 3, (what >> 2) + 1);
        if after.len() + long > to {
            return None;
        }
        let mut step = |place: usize| -> Option<usize> {
            let by = number(body, &mut at)?;
            if by & 1 == 0 { place.checked_add(by >> 1) } else { place.checked_sub(by >> 1) }
        };
        match kind {
            0 => after.extend_from_slice(before.get(after.len()..after.len() + long)?),
            1 => {
                after.extend_from_slice(body.get(at..at + long)?);
                at += long;
            }
            2 => {
                old = step(old)?;
                after.extend_from_slice(before.get(old..old.checked_add(long)?)?);
                old += long;
            }
            _ => {
                new = step(new)?;
                for _ in 0..long { // it may repeat what it only just wrote
                    after.push(*after.get(new)?);
                    new += 1;
                }
            }
        }
    }
    (after.len() == to).then_some(after)
}

/// Puts one download where the recipe says. `before` is told about each file first.
fn put(get: &Get, name: &str, bytes: &[u8], values: &BTreeMap<&str, String>, before: &mut dyn FnMut(&Path) -> Result<()>) -> Result<()> {
    let to = fill(&get.to, values);
    let (folder, renamed) = match to.split_once('=') { Some((folder, name)) => (folder.to_string(), Some(name)), None => (to, None) };
    let folder = PathBuf::from(folder);
    let mut place = |path: &Path, bytes: &[u8]| -> Result<()> {
        let target = as_it_is_spelled(&folder.join(path));
        before(&target)?;
        write(&target, bytes)
    };
    let inside = if get.packed { None } else { unpacked(name, bytes) };
    let mut files = match inside {
        Some(files) => files?,
        None => vec![(PathBuf::from(name), bytes.to_vec())],
    };
    // The files that say most about how a download is laid out are the ones that aren't deep inside it.
    let mut there: Vec<_> = files.iter().map(|(path, _)| path.display().to_string()).collect();
    there.sort_by_key(|path| path.matches(['/', '\\']).count());
    there.truncate(if cfg!(test) { 150 } else { 12 });
    if cfg!(test) && there.first().is_some_and(|only| files.len() > 1 || only != name) {
        println!("RECIPE HAS {name}: {there:?}");
    }
    if let Some(only) = &get.only {
        let only = regex::Regex::new(&format!("(?i)^(?:{only})")).or_say(BROKEN)?;
        files = files.into_iter().filter_map(|(path, data)| {
            let text = path.to_string_lossy().replace('\\', "/");
            let rest = text[only.find(&text)?.end()..].to_string();
            Some((if rest.is_empty() { path.file_name()?.into() } else { rest.into() }, data))
        }).collect();
    }
    if files.is_empty() {
        eprintln!("nothing to take from {name}, which has {there:?}");
        return Err(Error("This game's mod has changed, and Frapelago needs an update to use it.".into()));
    }
    if get.changes {
        let file = as_it_is_spelled(&folder.join(renamed.or_say(BROKEN)?));
        let after = change(&file, &files[0].1)?;
        before(&file)?;
        return write(&file, &after);
    }
    for (path, data) in files {
        place(renamed.map(Path::new).unwrap_or(&path), &data)?;
    }
    Ok(())
}

/// Where Windows keeps the player's own folders, or the game's pretend Windows does.
fn homes(prefix: Option<&Path>) -> BTreeMap<&'static str, String> {
    let mut found = BTreeMap::new();
    let mut add = |name, path: PathBuf| { found.insert(name, path.display().to_string()); };
    if let Some(prefix) = prefix {
        let user = prefix.join("drive_c/users/steamuser");
        add("documents", user.join("Documents"));
        add("roaming", user.join("AppData/Roaming"));
        add("local", user.join("AppData/Local"));
        add("user", user);
    } else {
        let user = PathBuf::from(std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).unwrap_or_default());
        let variable = |name: &str, or: &str| std::env::var_os(name).map_or_else(|| user.join(or), PathBuf::from);
        add("roaming", variable("APPDATA", "AppData/Roaming"));
        add("local", variable("LOCALAPPDATA", "AppData/Local"));
        #[cfg(windows)]
        let documents = winreg::RegKey::predef(winreg::enums::HKEY_CURRENT_USER)
            .open_subkey("Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Shell Folders")
            .and_then(|k| k.get_value::<String, _>("Personal")).map_or_else(|_| user.join("Documents"), PathBuf::from);
        #[cfg(not(windows))]
        let documents = user.join("Documents");
        add("documents", documents);
        add("user", user);
    }
    found
}

/// Whether anything from this folder is open.
fn is_open(folders: &[String]) -> bool {
    use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, System, UpdateKind};
    let mut system = System::new();
    system.refresh_processes_specifics(ProcessesToUpdate::All, true, ProcessRefreshKind::nothing().with_cmd(UpdateKind::Always).with_exe(UpdateKind::Always));
    let plain = |text: &str| text.replace('\\', "/").to_lowercase();
    let own = sysinfo::get_current_pid().ok();
    system.processes().iter().filter(|(pid, _)| Some(**pid) != own).any(|(_, p)| {
        let mut said: Vec<String> = p.cmd().iter().map(|c| plain(&c.to_string_lossy())).collect();
        said.extend(p.exe().map(|e| plain(&e.to_string_lossy())));
        said.iter().any(|s| folders.iter().any(|f| s.contains(f.as_str())))
    })
}

/// How this game's folder shows up in what is running. Proton calls the drive something else, so only the end counts.
fn signs(folder: &Path) -> String {
    let parts: Vec<_> = folder.iter().map(|p| p.to_string_lossy().to_lowercase()).collect();
    format!("/{}/", parts[parts.len().saturating_sub(2)..].join("/"))
}

/// Unpacked, it also starts on computers that can't open an AppImage.
pub(crate) fn unpack_appimage(file: &Path, to: &Path) -> Result<()> {
    let part = to.with_extension("image");
    let _ = std::fs::remove_dir_all(&part);
    std::fs::create_dir_all(&part).or_say(DISK)?;
    #[cfg(unix)]
    std::fs::set_permissions(file, std::os::unix::fs::PermissionsExt::from_mode(0o755)).or_say(DISK)?;
    let done = std::process::Command::new(file).arg("--appimage-extract").current_dir(&part).stdout(Stdio::null()).status().or_say(DISK)?;
    done.success().then_some(()).or_say(DISK)?;
    let _ = std::fs::remove_dir_all(to);
    // Some only leave a link by this name.
    std::fs::rename(part.join("squashfs-root").canonicalize().or_say(DISK)?, to).or_say(DISK)?;
    std::fs::remove_dir_all(&part).or_say(DISK)
}

impl Archipelago {
    /// Where the player has a recipe's game, if it needs to be anywhere.
    pub fn recipe_folder(&self, game: &Game, recipe: &Recipe) -> Option<steam::Installed> {
        let shown = std::fs::read_to_string(self.data.join(format!("steam/{}.txt", game.id))).ok().map(PathBuf::from).filter(|f| f.is_dir());
        match (recipe.steam, shown) {
            (Some(app), Some(folder)) => Some(steam::Installed::at(folder, app)),
            (Some(app), None) => steam::find(app),
            (None, Some(folder)) => Some(steam::Installed { folder, prefix: self.data.join("proton").join(&game.id).join("pfx") }),
            (None, None) => None,
        }
    }

    pub fn show_recipe_folder(&self, game: &Game, recipe: &Recipe, folder: &Path) -> Result<()> {
        let is_it = match recipe.program.as_deref().filter(|p| !p.is_empty()) {
            Some(program) => as_it_is_spelled(&folder.join(program)).is_file(),
            None => std::fs::read_dir(folder).into_iter().flatten().flatten().any(|e| e.file_name().to_string_lossy().to_lowercase().ends_with(".exe")),
        };
        if !is_it {
            return Err(Error(match recipe.program.as_deref().filter(|p| !p.is_empty()) {
                Some(program) => format!("The game isn't in that folder. Pick the folder that has {program} in it."),
                None => "The game isn't in that folder. Pick the folder that has the game's .exe in it.".into(),
            }));
        }
        std::fs::create_dir_all(self.data.join("steam")).or_say(DISK)?;
        std::fs::write(self.data.join(format!("steam/{}.txt", game.id)), folder.to_str().or_say(DISK)?).or_say(DISK)
    }

    /// The Workshop mods that Steam hasn't downloaded yet.
    pub fn missing_from_workshop(&self, game: &Game, recipe: &Recipe) -> Vec<u64> {
        let Some(place) = self.recipe_folder(game, recipe).zip(recipe.steam).and_then(|(g, app)| Some(g.folder.parent()?.parent()?.join(format!("workshop/content/{app}")))) else { return vec![] };
        recipe.workshop.iter().copied().filter(|id| !place.join(id.to_string()).is_dir()).collect()
    }

    /// Get the .NET a program was made for, or several. Answers with what to tell the program about it.
    async fn dotnet(&self, versions: &str) -> Result<BTreeMap<String, String>> {
        let mut told = BTreeMap::new();
        for version in versions.split(' ') {
            told.extend(self.one_dotnet(version).await?);
        }
        Ok(told)
    }

    /// The program of our own that makes changed copies of games, ready to be told how.
    pub(crate) async fn changer(&self) -> Result<Vec<String>> {
        const VERSION: &str = "8.0";
        let folder = self.data.join("dotnet").join(format!("{VERSION}-ours"));
        let program = folder.join(if cfg!(windows) { "dotnet.exe" } else { "dotnet" });
        if !folder.join("ready").exists() {
            let name = if cfg!(windows) { "win-x64.zip" } else { "linux-x64.tar.gz" };
            let release = Release { repo: format!("=https://aka.ms/dotnet/{VERSION}/dotnet-runtime-{name}"), file: ".*".into(), inside: None };
            let file = self.newest_file(&release, &folder.join("download"), "mods/dotnet-ours", as_it_is).await?;
            let to = folder.clone();
            tokio::task::spawn_blocking(move || {
                for (path, bytes) in unpacked(name, &std::fs::read(&file).or_say(DISK)?).or_say(BROKEN)?? {
                    write(&to.join(path), &bytes)?;
                }
                Ok::<_, Error>(())
            }).await.or_say(DISK)??;
            let _ = std::fs::remove_dir_all(folder.join("download"));
            std::fs::write(folder.join("ready"), "").or_say(DISK)?;
        }
        let changer = self.home.parent().or_say(BROKEN)?.join("changer/changer.dll");
        Ok(vec![program.display().to_string(), changer.display().to_string()])
    }

    async fn one_dotnet(&self, version: &str) -> Result<BTreeMap<String, String>> {
        let (version, bits) = version.split_once('-').unwrap_or((version, "x64"));
        let folder = self.data.join("dotnet").join(format!("{version}-{bits}"));
        if !folder.join("ready").exists() {
            for part in ["dotnet-runtime", "windowsdesktop-runtime"] {
                let release = Release { repo: format!("=https://aka.ms/dotnet/{version}/{part}-win-{bits}.zip"), file: ".*".into(), inside: None };
                let file = self.newest_file(&release, &folder.join("download"), &format!("mods/{part}-{version}-{bits}"), as_it_is).await?;
                let to = folder.clone();
                tokio::task::spawn_blocking(move || {
                    for (path, bytes) in unpacked("x.zip", &std::fs::read(&file).or_say(DISK)?).or_say(BROKEN)?? {
                        write(&to.join(path), &bytes)?;
                    }
                    Ok::<_, Error>(())
                }).await.or_say(DISK)??;
            }
            let _ = std::fs::remove_dir_all(folder.join("download"));
            std::fs::write(folder.join("ready"), "").or_say(DISK)?;
        }
        let place = folder.display().to_string();
        let place = if cfg!(windows) { place } else { format!("Z:{}", place.replace('/', "\\")) };
        let mut told = BTreeMap::from([(format!("DOTNET_ROOT_{}", bits.to_uppercase()), place.clone())]);
        if bits == "x64" {
            told.insert("DOTNET_ROOT".into(), place);
        } else {
            told.insert("DOTNET_ROOT(x86)".into(), place);
        }
        Ok(told)
    }

    pub(crate) async fn play_recipe(&self, game: &Game, recipe: &Recipe, connection: &Connection, patch: Option<Patch>, code: &str) -> Result<tokio::process::Child> {
        if recipe.windows_only && !cfg!(windows) {
            return Err(Error("This game's add-on only works on Windows for now.".into()));
        }
        let turn = playing::begin(&game.id);
        let opened = self.open_recipe(game, recipe, connection, patch, code).await;
        // Also when that didn't work out: then what's already in the game has to come out again.
        let mut folders = vec!["frapelago_recipe.py".to_string()];
        folders.extend(self.recipe_folder(game, recipe).map(|g| signs(&g.folder)));
        tokio::spawn(undo_after(self.data.clone(), game.id.clone(), folders, turn));
        opened
    }

    async fn open_recipe(&self, game: &Game, recipe: &Recipe, connection: &Connection, patch: Option<Patch>, code: &str) -> Result<tokio::process::Child> {
        let plan = self.prepare_recipe(game, recipe, connection, patch, code).await?;
        if recipe.type_in {
            self.relay(&self.connect_file(game))?;
        }
        let file = self.data.join("plan.json");
        std::fs::write(&file, plan.to_string()).or_say(DISK)?;
        let mut command = self.hook("recipe")?;
        command.arg(&file);
        let log = std::fs::File::create(self.data.join("play.log")).or_say(DISK)?;
        command.stdout(log.try_clone().or_say(DISK)?).stderr(log).spawn().or_say(BROKEN)
    }

    /// The file that says who a game should connect as, for as long as it's open.
    fn connect_file(&self, game: &Game) -> PathBuf {
        self.data.join("connect").join(format!("{}.txt", game.id))
    }

    /// Everything but opening it. Answers with what to open, for `hooks/recipe.py`.
    pub async fn prepare_recipe(&self, game: &Game, recipe: &Recipe, connection: &Connection, patch: Option<Patch>, code: &str) -> Result<Value> {
        self.install_addon(game).await?;
        let own = self.data.join("play").join(code).join(&game.id);
        let mut prefix = None;
        let mut values = BTreeMap::new();
        if recipe.steam.is_some() || recipe.program.is_some() {
            let found = self.recipe_folder(game, recipe).or_say("Install this game first, then press Play again.")?;
            if is_open(&[signs(&found.folder)]) {
                return Err(Error("The game is already open. Close it, then press Play again.".into()));
            }
            // A Linux version of a game has no pretend Windows, and needs none.
            let for_windows = !cfg!(windows) && !steam::is_for_linux(&found.folder);
            let text = serde_json::to_string(recipe).or_say(BROKEN)?;
            if let (true, true, Some(app)) = (for_windows, found.is_new(), recipe.steam.filter(|_| ["{documents}", "{roaming}", "{local}", "{user}", ".exe", ".dll"].iter().any(|t| text.contains(t)))) {
                steam::ask(&format!("rungameid/{app}"))?;
                return Err(Error("Steam is setting this game up. Once you see it open, close it and press Play again.".into()));
            }
            prefix = for_windows.then(|| found.prefix.clone());
            values.insert("home", homes(prefix.as_deref()).remove("user").unwrap_or_default());
            values.insert("game", found.folder.display().to_string());
        }
        // A program of the author's own still wants a pretend Windows of its own.
        let prefix = prefix.or_else(|| (!cfg!(windows)).then(|| self.data.join("proton").join(&game.id).join("pfx")));
        values.extend(homes(prefix.as_deref()));
        let (host, port) = connection.address.rsplit_once(':').or_say(BROKEN)?;
        for (name, value) in [("host", host), ("port", port), ("address", &connection.address), ("name", &connection.name)] {
            values.insert(name, value.into());
        }
        let shown = self.files();
        if let Some(file) = recipe.files.iter().find(|f| !f.setting.ends_with("_bios")) {
            let file = shown.get(&file.setting).or_say("Pick your own copy of this game first.")?;
            values.insert("file", file.display().to_string());
            for (name, folder) in ["beside", "above"].iter().zip(file.ancestors().skip(1)) {
                values.insert(name, folder.display().to_string());
            }
        }
        for (name, file) in ["file2", "file3", "file4"].iter().zip(recipe.files.iter().filter(|f| !f.setting.ends_with("_bios")).skip(1)) {
            values.insert(name, shown.get(&file.setting).or_say("Pick your own copies of this game's files first.")?.display().to_string());
        }
        if let Some(emulator) = &recipe.emulator {
            values.insert("emulator", emulators::home(&self.data, emulator.kind).display().to_string());
        }
        Journal::open(&self.data, &game.id).undo()?;

        values.insert("ap", self.home.display().to_string());
        values.insert("exe", if cfg!(windows) { ".exe" } else { "" }.into());
        values.insert("python", self.python.display().to_string());
        for path in &recipe.keep {
            Journal::open(&self.data, &game.id).keep(&as_it_is_spelled(Path::new(&fill(path, &values))))?;
        }
        let own_part = own.with_extension("part");
        let own_is_new = !own.exists();
        let _ = std::fs::remove_dir_all(&own_part);
        for (i, get) in recipe.get.iter().enumerate() {
            let ours = get.to.starts_with("{own}");
            if ours && !own_is_new {
                continue; // a shared game stays with the version it was started with
            }
            if get.repo.is_empty() {
                // Shops lay out some games in different ways, so there can be several places to look.
                let places: Vec<_> = get.file.split('|').map(|f| as_it_is_spelled(Path::new(&fill(f, &values)))).collect();
                let file = places.iter().find(|f| f.exists()).unwrap_or(&places[0]).clone();
                const MISSING: &str = "Part of this game is missing. Check its files in Steam, then press Play again.";
                values.insert("own", own_part.display().to_string());
                let mut before = |path: &Path| if ours { Ok(()) } else { Journal::open(&self.data, &game.id).about_to_write(path) };
                if file.is_dir() {
                    let to = fill(&get.to, &values);
                    let to = match to.rsplit_once('=') {
                        Some((folder, name)) => Path::new(folder).join(name),
                        None => Path::new(&to).join(file.file_name().or_say(BROKEN)?),
                    };
                    walk(&file, &mut |path| {
                        let target = to.join(path.strip_prefix(&file).or_say(DISK)?);
                        before(&target)?;
                        write(&target, &std::fs::read(path).or_say(MISSING)?)
                    })?;
                    continue;
                }
                put(get, &file.file_name().unwrap_or_default().to_string_lossy(), &std::fs::read(&file).or_say(MISSING)?, &values, &mut before)?;
                continue;
            }
            let release = Release { repo: get.repo.clone(), file: get.linux.as_ref().filter(|_| !cfg!(windows)).unwrap_or(&get.file).clone(), inside: None };
            let file = self.newest_file(&release, &self.data.join("files").join(&game.id).join(i.to_string()), &format!("mods/{}-{i}", game.id), as_it_is).await?;
            let mut values = values.clone();
            values.insert("own", own_part.display().to_string());
            let (get, data, id) = (get.clone(), self.data.clone(), game.id.clone());
            tokio::task::spawn_blocking(move || {
                let bytes = std::fs::read(&file).or_say(DISK)?;
                let mut journal = Journal::open(&data, &id);
                put(&get, &file.file_name().unwrap_or_default().to_string_lossy(), &bytes, &values, &mut |path| if ours { Ok(()) } else { journal.about_to_write(path) })
            }).await.or_say(DISK)??;
        }
        if own_is_new {
            std::fs::create_dir_all(&own_part).or_say(DISK)?;
            std::fs::rename(&own_part, &own).or_say(DISK)?;
        }
        values.insert("own", own.display().to_string());
        values.insert("own_slashed", own.display().to_string().replace('\\', "/")); // some only understand those
        let mut journal = Journal::open(&self.data, &game.id);
        let emulator = match &recipe.emulator {
            Some(emulator) => {
                let emulator = Emulator { kind: emulator.kind, settings: emulator.settings.iter().map(|s| fill(s, &values)).collect() };
                Some(emulators::ready(self, &emulator, &own, &shown).await?)
            }
            None => None,
        };
        if let Some(emulator) = &emulator {
            let program = Path::new(&emulator.command[0]);
            values.insert("program", program.display().to_string());
            values.insert("programs", program.parent().or_say(BROKEN)?.display().to_string());
        }
        if let (Some(to), Some(patch)) = (&recipe.patch, &patch) {
            let name = format!("{}{}", connection.name, patch.suffix);
            put(to, &name, &patch.bytes, &values, &mut |path| if path.starts_with(&own) { Ok(()) } else { journal.about_to_write(path) })?;
        }
        let patch = patch.map(|p| self.save_patch(game, p, &self.data.join("play").join(code), code)).transpose()?;
        values.extend(patch.as_ref().map(|p| ("patch", p.display().to_string())));
        values.extend(patch.as_ref().map(|p| ("made", p.with_extension("").display().to_string())));
        if recipe.write.iter().any(|w| w.to.contains("{godot}")) {
            let home = std::env::var_os("HOME").unwrap_or_default();
            let found = [Some(own.as_path()), values.get("game").map(Path::new)].into_iter().flatten().find_map(|f| connect::godot(f, Path::new(&values["roaming"]), Path::new(&home)));
            // A game that hides its name can still be told where to connect by hand.
            values.insert("godot", found.unwrap_or_else(|| self.data.join("connect")).display().to_string());
        }
        values.insert("connect_js", format!("{{ const to = {};\n{} }}\n", json!({ "host": host, "port": port, "name": connection.name, "site": "" }), crate::games::CONNECT_PAGE));
        for file in &recipe.write {
            let path = as_it_is_spelled(Path::new(&fill(&file.to, &values)));
            if !path.starts_with(&own) && !file.merge {
                journal.about_to_write(&path)?;
            }
            settle(file, &path, &values)?;
        }
        if recipe.type_in {
            let from = self.connect_file(game);
            write(&from, crate::archipelago::where_to(connection)?.as_bytes())?;
            let mut files: Vec<_> = journal.placed.iter().map(|p| p.path.clone()).collect();
            if own.is_dir() {
                walk(&own, &mut |path| { files.push(path.to_path_buf()); Ok(()) })?;
            }
            let all = files.len();
            let connected = self.connect_mods(&from, files).await;
            if cfg!(test) {
                println!("RECIPE CONNECTS {}: {connected:?} of {all} files", game.title);
            }
        }
        // Windows takes a library from the game's own folder first. Proton has to be told to.
        if let Some(prefix) = prefix.as_deref().filter(|p| p.join("user.reg").exists()) {
            for file in journal.placed.iter().filter(|p| p.path.extension().is_some_and(|e| e.eq_ignore_ascii_case("dll"))) {
                let name = file.path.file_stem().unwrap_or_default().to_string_lossy().to_lowercase();
                if STAND_INS.contains(&name.as_str()) {
                    steam::allow_in_proton(prefix, &name)?;
                }
            }
        }
        let dotnet = match &recipe.dotnet {
            Some(version) => self.dotnet(version).await?,
            None => BTreeMap::new(),
        };
        for change in &recipe.change {
            let to = fill(&change.to, &values);
            let (file, inside) = to.split_once('!').map_or((&*to, None), |(file, inside)| (file, Some(inside)));
            let path = as_it_is_spelled(Path::new(file));
            if change.maybe && !path.is_file() {
                if cfg!(test) {
                    println!("RECIPE MISSES {}: {to}", game.title);
                }
                continue;
            }
            let bytes = std::fs::read(&path).or_say("Open this game once without Frapelago and close it again, so it can set itself up. Then press Play.")?;
            let find = regex::Regex::new(&change.find).or_say(BROKEN)?;
            let with = fill(&change.with, &values.iter().map(|(name, value)| (*name, value.replace('$', "$$"))).collect());
            let found = std::cell::Cell::new(false);
            let changed = |text: &str| {
                found.set(found.get() || find.is_match(text));
                find.replace(text, &with).into_owned()
            };
            let after = match inside {
                Some(inside) => connect::in_zip(&bytes, inside, changed)?,
                None => changed(&String::from_utf8_lossy(&bytes)).into_bytes(),
            };
            if cfg!(test) && change.maybe && !found.get() {
                println!("RECIPE MISSES {}: {} in {to}", game.title, change.find);
            }
            if after != bytes {
                if !path.starts_with(&own) {
                    journal.about_to_write(&path)?;
                }
                write(&path, &after)?;
            }
        }
        let steps = recipe.open_on_linux.as_ref().filter(|_| !cfg!(windows)).unwrap_or(&recipe.open);
        let minecraft = steps.iter().any(|s| s[0] == "minecraft").then(|| self.hook("minecraft")).transpose()?;
        let web = steps.iter().any(|s| s[0] == "web").then(|| self.hook("web")).transpose()?;
        let changer = match recipe.first.iter().chain(&recipe.then).chain(steps).any(|s| s.iter().any(|w| w == "changer")) {
            true => self.changer().await?,
            false => vec![],
        };
        let game_id = &game.id;
        let ready = |step: &Vec<String>| -> Result<Value> {
            let mut words: Vec<String> = step.iter().map(|w| fill(w, &values)).collect();
            let unless = (words[0] == "unless").then(|| words.drain(..2).nth(1)).flatten();
            let after = (words[0] == "after").then(|| words.drain(..2).nth(1)).flatten();
            let first = words.first().cloned().or_say(BROKEN)?;
            let (mut env, mut folder) = (json!(dotnet), self.data.clone());
            let mut wait_for = None;
            if first == "steam" {
                words = opener(&format!("steam://rungameid/{}", recipe.steam.or_say(BROKEN)?));
            } else if let (true, Some(script)) = (first == "minecraft", &minecraft) {
                // Which kind, and what else that kind needs to know.
                let script = std::iter::once(script.as_std().get_program()).chain(script.as_std().get_args()).map(|w| w.to_string_lossy().into_owned());
                let (kind, extra) = (words[1].clone(), words.get(2).cloned().unwrap_or_default());
                words = script.collect();
                words[1] = self.home.join(&words[1]).display().to_string();
                words.extend([kind, self.data.join("minecraft").display().to_string(), values["own"].clone(), code.into(), connection.address.clone(), connection.name.clone(), extra]);
                words.extend(patch.iter().map(|p| p.display().to_string()));
            } else if let (true, Some(_)) = (first == "web", &web) {
                let mut page = words[1].clone();
                if !page.starts_with("https://") {
                    page = as_it_is_spelled(Path::new(&page)).display().to_string();
                    wait_for = Some(page.clone());
                }
                words = vec![values["python"].clone(), self.home.join("frapelago_web.py").display().to_string(), page, host.into(), port.into(), connection.name.clone(), code.into()];
            } else if first == "page" {
                // The launcher itself shows it. What comes after is what the page should remember.
                let us = std::env::var_os("APPIMAGE").map(PathBuf::from).or_else(|| std::env::current_exe().ok()).or_say(BROKEN)?;
                let script = as_it_is_spelled(Path::new(&words[2])).display().to_string();
                wait_for = Some(script.clone());
                let to = json!({ "host": host, "port": port, "name": connection.name, "site": "" }).to_string();
                words = [us.display().to_string(), "--page".into(), words[1].clone(), script, own.join("browser").display().to_string(), to].into_iter().chain(words.drain(3..)).collect();
            } else if first == "changer" {
                words.splice(..1, changer.iter().cloned());
            } else if first == "emulator" {
                let emulator = emulator.as_ref().or_say(BROKEN)?;
                wait_for = words.iter().skip(1).find(|w| !w.starts_with("--")).cloned();
                let mut game: Vec<_> = words.drain(1..).map(|w| if emulator.name == "dolphin" { format!("--exec={w}") } else { w }).collect();
                if let (true, Some(file)) = (emulator.name == "bizhawk", game.last_mut()) {
                    // It names saves after the file, so every shared game gets its own name.
                    *file = crate::archipelago::own_name(Path::new(&*file), &own, &format!("{game_id} {code}"))?.display().to_string();
                }
                words = emulator.command.iter().cloned().chain(game).collect();
                env = json!(emulator.env);
            } else if first.ends_with(".html") && first.starts_with(&values["own"]) {
                let page = as_it_is_spelled(Path::new(&first)).display().to_string();
                wait_for = Some(page.clone());
                words = opener(&page);
            } else if first.starts_with("https://") || first.starts_with("steam://") {
                words = opener(&first);
            } else {
                let program = as_it_is_spelled(Path::new(&first));
                // A script looks for what comes with it where it is itself.
                let beside = if words[0] == values["python"] { words.get(1).map(Path::new).filter(|w| w.is_absolute()).unwrap_or(&program) } else { &program };
                folder = beside.parent().or_say(BROKEN)?.into();
                words[0] = program.display().to_string();
                wait_for = Some(words[0].clone());
                if let Some(app) = recipe.steam {
                    env["SteamAppId"] = json!(app.to_string()); // so that it doesn't close to have Steam open the original
                }
                if !cfg!(windows) && first.to_lowercase().ends_with(".exe") {
                    let (with, more) = steam::proton(prefix.as_deref().or_say(BROKEN)?, &words)?;
                    words = with;
                    for (name, value) in more {
                        env[name] = json!(value);
                    }
                }
            }
            // What an Archipelago program makes is there later than the program we open it with.
            let wait_for = step.iter().find(|w| w.contains("{made}")).map(|w| fill(w, &values)).or(wait_for);
            let (after, wait_for) = (after.is_some(), after.or(wait_for));
            Ok(json!({ "after": after, "command": words, "env": env, "folder": folder, "wait_for": wait_for, "unless": unless }))
        };
        let open: Vec<Value> = steps.iter().map(ready).collect::<Result<_>>()?;
        let first: Vec<Value> = recipe.first.iter().map(ready).collect::<Result<_>>()?;
        let then: Vec<Value> = recipe.then.iter().map(ready).collect::<Result<_>>()?;
        let settings: BTreeMap<_, _> = recipe.settings.iter()
            .filter(|(k, _)| !k.starts_with(if cfg!(windows) { "linux " } else { "windows " })).map(|(k, v)| (k.trim_start_matches("windows ").trim_start_matches("linux ").to_string(), starred(fill(v, &values))))
            .chain(recipe.files.iter().filter_map(|f| Some((f.setting.clone(), shown.get(&f.setting)?.display().to_string()))).filter(|(k, _)| !k.starts_with("frapelago."))).collect();
        Ok(json!({
            "settings": settings, "client": recipe.client, "say": recipe.say.iter().map(|s| fill(s, &values)).collect::<Vec<_>>(), "first": first, "open": open, "then": then,
            "address": login(connection), "patch": patch.unwrap_or_default(), "emulator": emulator, "game": values.get("file").filter(|_| recipe.patch.is_none()),
            // Steam's own program ends right after it told Steam, and so does a browser.
            "close_with_game": recipe.then.last().or(steps.last()).is_some_and(|s| s[0] == "emulator" || s[0].starts_with("{own}") || s[0].starts_with("{ap}")),
        }))
    }

    /// Take out of the player's games what was left in, in case Frapelago closed before it could.
    /// False if that has to wait until the game closes.
    pub(crate) fn tidy_recipe(&self, game: &Game, recipe: &Recipe) -> bool {
        let connecting = self.connect_file(game);
        if playing::is(&game.id) || !self.data.join("placed").join(&game.id).exists() && !connecting.exists() {
            return true;
        }
        if self.recipe_folder(game, recipe).is_some_and(|g| is_open(&[signs(&g.folder)])) {
            return false;
        }
        let _ = std::fs::remove_file(connecting);
        Journal::open(&self.data, &game.id).undo().is_ok()
    }

    /// Install or update a program that comes as an archive, in `folder`. Answers with where it is.
    pub(crate) async fn newest_program(&self, release: &Release, folder: &Path, open: bool) -> Result<PathBuf> {
        let app = folder.join("app");
        let stamp = folder.join("frapelago.txt");
        let have = std::fs::read_to_string(&stamp).ok().filter(|_| app.is_dir());
        if open && have.is_some() {
            return Ok(app);
        }
        let name = folder.file_name().unwrap_or_default().to_string_lossy().into_owned();
        match self.newest_file(release, &folder.join("download"), &format!("mods/{name}"), as_it_is).await {
            Ok(file) => {
                let now = std::fs::read_to_string(self.data.join(format!("mods/{name}.txt"))).unwrap_or_default();
                if have.as_deref() != Some(now.as_str()) {
                    let (part, to) = (folder.join("part"), app.clone());
                    tokio::task::spawn_blocking(move || {
                        let _ = std::fs::remove_dir_all(&part);
                        let name = file.file_name().unwrap_or_default().to_string_lossy().into_owned();
                        if name.ends_with(".AppImage") {
                            unpack_appimage(&file, &part)?;
                        } else {
                            for (path, bytes) in unpacked(&name, &std::fs::read(&file).or_say(DISK)?).or_say(BROKEN)?? {
                                write(&part.join(path), &bytes)?;
                            }
                        }
                        let _ = std::fs::remove_dir_all(&to);
                        std::fs::rename(part, to).or_say(DISK)?;
                        std::fs::write(stamp, now).or_say(DISK)
                    }).await.or_say(DISK)??;
                }
            }
            Err(error) if have.is_none() => return Err(error),
            Err(_) => {}
        }
        Ok(app)
    }
}

/// Some games name a folder after a number of the player's. A star stands for the newest of those.
fn starred(path: String) -> String {
    let Some((folder, rest)) = path.split_once("/*") else { return path };
    let newest = std::fs::read_dir(folder).into_iter().flatten().flatten().filter(|e| e.path().is_dir() && e.file_name().to_string_lossy().chars().all(|c| c.is_ascii_digit()) && e.file_name() != "0")
        .max_by_key(|e| e.metadata().and_then(|m| m.modified()).ok());
    newest.map(|e| format!("{}{rest}", e.path().display())).unwrap_or(path)
}

fn opener(what: &str) -> Vec<String> {
    vec![if cfg!(windows) { "explorer".into() } else { "xdg-open".into() }, what.into()]
}

async fn undo_after(data: PathBuf, id: String, folders: Vec<String>, turn: u64) {
    let open = || { let f = folders.clone(); async move { tokio::task::spawn_blocking(move || is_open(&f)).await.unwrap_or(false) } };
    // The game takes a moment to appear, and our own script is there until then or until it's done.
    let mut quiet = 0;
    while quiet < 10 {
        tokio::time::sleep(Duration::from_secs(3)).await;
        quiet = if open().await { 0 } else { quiet + 1 };
    }
    let _ = tokio::task::spawn_blocking(move || playing::finish(&id, turn, || {
        let _ = Journal::open(&data, &id).undo();
        let _ = std::fs::remove_file(data.join("connect").join(format!("{id}.txt")));
    })).await;
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn what_goes_in_a_game_comes_out_again() {
        let place = tempfile::tempdir().unwrap();
        let (data, game) = (place.path().join("data"), place.path().join("Game"));
        std::fs::create_dir_all(game.join("Mods")).unwrap();
        std::fs::write(game.join("data.win"), "before").unwrap();
        let mut zip = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        for name in ["mod-1.2/mods\\inner\\a.txt", "mod-1.2/data.win", "readme.txt"] {
            zip.start_file(name, zip::write::SimpleFileOptions::default()).unwrap();
            zip.write_all(b"after").unwrap();
        }
        let zip = [b"signature".to_vec(), zip.finish().unwrap().into_inner()].concat();
        let get: Get = serde_json::from_value(json!({ "repo": "a/b", "file": "x", "to": "{game}", "only": "mod-[^/]+/" })).unwrap();
        let values = BTreeMap::from([("game", game.display().to_string())]);
        let mut journal = Journal::open(&data, "x");
        put(&get, "mod.zip", &zip, &values, &mut |p| journal.about_to_write(p)).unwrap();
        assert_eq!(std::fs::read_to_string(game.join("data.win")).unwrap(), "after");
        assert!(game.join("Mods/inner/a.txt").exists() && !game.join("readme.txt").exists());
        Journal::open(&data, "x").undo().unwrap();
        assert_eq!(std::fs::read_to_string(game.join("data.win")).unwrap(), "before");
        assert!(!game.join("Mods/inner").exists() && !data.join("placed/x").exists());
    }

    #[test]
    fn originals_outlive_a_damaged_list() {
        let place = tempfile::tempdir().unwrap();
        let (data, file) = (place.path().join("data"), place.path().join("data.win"));
        std::fs::write(&file, "before").unwrap();
        Journal::open(&data, "x").about_to_write(&file).unwrap();
        std::fs::write(data.join("placed/x/list.json"), "").unwrap();
        Journal::open(&data, "x").undo().unwrap();
        let kept = std::fs::read_dir(data.join("placed")).unwrap().flatten().next().unwrap().path();
        assert_eq!(std::fs::read_to_string(kept.join("0")).unwrap(), "before");
    }

    #[test]
    fn old_changes_work() {
        // "abcabcabcX" out of "abc..": three from the original, six repeated, one new.
        let mut patch = b"BPS1".to_vec();
        patch.extend([0x80 | 5, 0x80 | 10, 0x80]); // sizes, and nothing about it
        patch.extend([0x80 | (2 << 2), 0x80 | (5 << 2) | 3, 0x80, 0x80 | 1, b'X']);
        patch.extend([0; 12]);
        assert_eq!(bps(b"abc..", &patch).unwrap(), b"abcabcabcX");
        assert!(bps(b"abc", &patch).is_none());
    }

    #[test]
    fn a_running_game_is_noticed() {
        assert_eq!(signs(Path::new("/home/me/Steam/steamapps/common/Some Game")), "/common/some game/");
        assert!(!is_open(&["/common/no such game/".into()]));
    }

    /// Every recipe with the real downloads, in a pretend copy of each game. Says for each one whether it all fits.
    /// Which games don't care what is typed in them, with their real mods. Those are marked in list.json.
    #[tokio::test]
    async fn games_connect() {
        let (Ok(part), Ok(runtime)) = (std::env::var("FRAPELAGO_TEST_CONNECT"), std::env::var("FRAPELAGO_RUNTIME")) else {
            eprintln!("skipped: FRAPELAGO_TEST_CONNECT and FRAPELAGO_RUNTIME are not set");
            return;
        };
        let (part, parts) = part.split_once('/').unwrap();
        let typed = |g: &Game| match &g.play {
            crate::games::Play::Recipe(r) => r.type_in,
            crate::games::Play::Steam(s) => s.helper.is_none(),
            _ => false,
        };
        for game in crate::games::all().into_iter().filter(typed).skip(part.parse().unwrap()).step_by(parts.parse().unwrap()) {
            let place = tempfile::tempdir().unwrap();
            match &game.play {
                crate::games::Play::Recipe(recipe) => {
                    let told = try_recipe(place.path(), runtime.as_ref(), &game, *recipe.clone()).await;
                    println!("CONNECT recipe {}: {}", game.title, told.err().unwrap_or("done".into()));
                }
                crate::games::Play::Steam(about) => {
                    let ap = Archipelago::new(runtime.as_ref(), &place.path().join("data"));
                    println!("CONNECT steam {}: {}", game.title, ap.try_steam_mods(&game, about, &place.path().join("game")).await.unwrap_or_else(|e| format!("BAD {}", e.0)));
                }
                _ => {}
            }
        }
    }

    #[test]
    fn a_version_in_a_name_is_fine() {
        assert!(is_called("Bonkipelago-BepInEx-0.7.1.dll", "bonkipelago*.dll"));
        assert!(is_called("Bonkipelago.dll", "Bonkipelago*.dll"));
        assert!(is_called("Mod.DLL", "mod.dll"));
        assert!(!is_called("Mod2.dll", "Mod.dll"));
        assert!(!is_called("ab", "ab*b"));
    }

    #[tokio::test]
    async fn recipes_work() {
        let (Ok(part), Ok(runtime)) = (std::env::var("FRAPELAGO_TEST_RECIPES"), std::env::var("FRAPELAGO_RUNTIME")) else {
            eprintln!("skipped: FRAPELAGO_TEST_RECIPES and FRAPELAGO_RUNTIME are not set");
            return;
        };
        let (part, parts) = part.split_once('/').unwrap();
        let tried = std::env::var("FRAPELAGO_TRIED").map(|file| std::fs::read_to_string(file).unwrap()).unwrap_or_default();
        let games: Vec<Game> = crate::games::all().into_iter().filter(|g| matches!(g.play, crate::games::Play::Recipe(_)) && !tried.lines().any(|t| t == g.title)).collect();
        let mut bad = vec![];
        if part == "0" {
            // What happens once GitHub's answers run out.
            let file = crate::archipelago::from_pages("Kli333/LobCorp-AP", &regex::Regex::new(r"^LobCorp-AP-Mod[\w.-]*\.zip$").unwrap()).await;
            println!("PAGES {}", file.unwrap_or_else(|e| panic!("{}", e.0)).name);
        }
        for game in games.iter().skip(part.parse().unwrap()).step_by(parts.parse().unwrap()) {
            let crate::games::Play::Recipe(recipe) = &game.play else { continue };
            if recipe.windows_only && !cfg!(windows) {
                continue;
            }
            let place = tempfile::tempdir().unwrap();
            match try_recipe(place.path(), runtime.as_ref(), game, *recipe.clone()).await {
                Ok(notes) => println!("RECIPE GOOD {}: {notes}", game.title),
                Err(why) => { println!("RECIPE BAD {}: {why}", game.title); bad.push(&game.title) }
            }
        }
        assert!(bad.is_empty(), "{bad:?}");
    }

    async fn try_recipe(place: &Path, runtime: &Path, game: &Game, mut recipe: Recipe) -> std::result::Result<String, String> {
        let data = place.join("data");
        let ap = Archipelago::new(runtime, &data);
        let steam = place.join("Steam");
        std::env::set_var("FRAPELAGO_STEAM", &steam);
        let folder = steam.join("steamapps/common/Pretend");
        let touch = |path: &Path| { std::fs::create_dir_all(path.parent().unwrap()).unwrap(); if !path.exists() { std::fs::write(path, "pretend").unwrap() } };
        touch(&folder.join("Pretend.exe"));
        touch(&steam.join("steamapps/common/Proton/proton"));
        if let Some(app) = recipe.steam {
            std::fs::write(steam.join(format!("steamapps/appmanifest_{app}.acf")), "\"StateFlags\" \"4\"\n\"installdir\" \"Pretend\"").unwrap();
            touch(&steam.join(format!("steamapps/compatdata/{app}/pfx/user.reg")));
        } else if let Some(program) = &recipe.program {
            if !program.is_empty() { touch(&folder.join(program)) }
            ap.show_recipe_folder(game, &recipe, &folder).map_err(|e| e.0)?;
        }
        let prefix = (!cfg!(windows)).then(|| ap.recipe_folder(game, &recipe).map_or_else(|| data.join("proton").join(&game.id).join("pfx"), |g| g.prefix));
        let mut values = homes(prefix.as_deref());
        values.insert("game", folder.display().to_string());
        values.insert("ap", data.join("archipelago").display().to_string());
        let mut notes = vec![];
        for get in &mut recipe.get {
            if get.repo.is_empty() {
                touch(Path::new(&fill(get.file.split('|').next().unwrap(), &values)));
            }
            if get.changes { // there's no real game to change
                get.changes = false;
                get.to = "{own}/changes".into();
                notes.push("changes the game's own file".to_string());
            }
        }
        recipe.change.iter().filter(|c| !c.maybe).map(|c| fill(&c.to, &values)).filter(|p| !p.starts_with('{')).for_each(|p| touch(Path::new(&p)));
        for file in &recipe.files {
            let shown = place.join("shown").join(format!("{}.{}", file.setting, if file.page.is_some() { "zip" } else { "iso" }));
            touch(&shown);
            if file.page.is_some() { // a pretend download, with what we look for in it
                let mut zip = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
                for inside in file.has.iter().flat_map(|h| h.split('|')) {
                    zip.start_file(inside.replace("[^/]*", "x").replace('\\', ""), zip::write::SimpleFileOptions::default()).unwrap();
                }
                std::fs::write(&shown, zip.finish().unwrap().into_inner()).unwrap();
            }
            let mut all = ap.files();
            all.insert(file.setting.clone(), shown);
            std::fs::create_dir_all(&data).unwrap();
            std::fs::write(data.join("game-files.json"), json!(all).to_string()).unwrap();
        }
        let connection = Connection { address: "localhost:1234".into(), name: "Żaba".into(), game: game.game.clone() };
        let plan = ap.prepare_recipe(game, &recipe, &connection, None, "CODE").await.map_err(|e| e.0)?;
        if let (Ok(check), Some(open)) = (std::env::var("FRAPELAGO_CHECK_PAGES"), plan["open"][0]["command"].as_array().filter(|c| c.iter().any(|w| w.as_str().is_some_and(|w| w.ends_with("frapelago_web.py"))))) {
            let mut look = std::process::Command::new(check);
            look.arg("survey/pages.py").args(open.iter().filter_map(|w| w.as_str())).current_dir(concat!(env!("CARGO_MANIFEST_DIR"), "/.."));
            let told = look.output().map_err(|e| e.to_string())?;
            println!("PAGE {}: {} {}", game.title, String::from_utf8_lossy(&told.stdout).trim(), String::from_utf8_lossy(&told.stderr).trim().lines().last().unwrap_or_default());
        }
        let ours: Vec<String> = Journal::open(&data, &game.id).placed.iter().map(|p| p.path.strip_prefix(place).unwrap_or(&p.path).display().to_string()).collect();
        notes.push(format!("{} files placed, such as {:?}", ours.len(), &ours[..ours.len().min(4)]));
        let _ = walk(&data.join("play"), &mut |path| {
            let name = path.file_name().unwrap_or_default().to_string_lossy().to_lowercase();
            if name.contains("connection") && [".ini", ".json", ".txt", ".cfg"].iter().any(|e| name.ends_with(e)) {
                println!("RECIPE FILE {name}: {:?}", std::fs::read_to_string(path).unwrap_or_default().chars().take(500).collect::<String>());
            }
            Ok(())
        });
        // What the author's own installer makes isn't there yet.
        let after: Vec<_> = if recipe.first.is_empty() { plan["open"].as_array().unwrap().iter().collect() } else { plan["first"].as_array().unwrap().iter().collect() };
        for word in after.iter().flat_map(|s| s["command"].as_array().unwrap()).filter_map(|w| w.as_str()) {
            if word.replace('\\', "/").contains("/play/CODE/") && !word.starts_with('-') && Path::new(word).is_absolute() && !Path::new(word).exists() {
                notes.push(format!("NOT THERE: {word}"));
            }
        }
        let copied = recipe.get.iter().any(|g| g.repo.is_empty() && g.file == "{game}"); // a pretend copy of the game has little in it
        for step in after.into_iter().filter(|_| !copied) {
            // some only exist once the player has a file of their own, or did something
            let Some(program) = step["wait_for"].as_str().filter(|w| !w.contains(['*', '{'])).map(Path::new) else { continue };
            if !program.is_file() {
                match program.strip_prefix(&folder) {
                    Ok(theirs) => notes.push(format!("opens the game's own {}", theirs.display())),
                    Err(_) => {
                        let near: Vec<_> = std::fs::read_dir(data.join("play/CODE").join(&game.id)).into_iter().flatten().flatten().map(|e| e.file_name()).take(12).collect();
                        return Err(format!("there is no {} but {near:?}", program.display()));
                    }
                }
            }
        }
        std::fs::write(data.join("plan.json"), plan.to_string()).unwrap();
        let mut command = ap.hook("recipe").map_err(|e| e.0)?;
        let check = command.arg(data.join("plan.json")).env("FRAPELAGO_CHECK", "1").kill_on_drop(true).output();
        let said = tokio::time::timeout(Duration::from_secs(600), check).await.map_err(|_| "its program takes too long")?.map_err(|e| e.to_string())?;
        if !said.status.success() {
            let text = String::from_utf8_lossy(&said.stdout).into_owned() + &String::from_utf8_lossy(&said.stderr);
            println!("ITS PROGRAM SAID {}: {}", game.title, &text[text.char_indices().rev().nth(6000).map_or(0, |c| c.0)..]);
            return Err(text.lines().rev().take(9).collect::<Vec<_>>().into_iter().rev().collect::<Vec<_>>().join(" / "));
        }
        for line in String::from_utf8_lossy(&said.stdout).lines().filter(|l| l.starts_with("ready ")) {
            notes.push(line.into());
        }
        Journal::open(&data, &game.id).undo().map_err(|e| e.0)?;
        if let Some(left) = ours.iter().find(|p| !p.contains("Pretend.exe") && place.join(p).is_file() && std::fs::read(place.join(p)).unwrap() != b"pretend") {
            return Err(format!("{left} stayed behind"));
        }
        Ok(notes.join("; "))
    }
}
