//! Games the player has in Steam: finding them, and putting a mod in them that is only on while they're played from
//! here. The mod loader (MelonLoader or BepInEx) wakes up through one file next to the game, the switch: `version.dll` or
//! `winhttp.dll`, depending on its version. Without that file the game is its normal self.

use std::path::{Component, Path, PathBuf};
use std::time::Duration;

use crate::games::Loader;
use crate::{Error, OrSay, Result};

/// Names the switch, if it is ours and not from a mod loader the player installed.
const OURS: &str = "frapelago-mod.txt";
/// Which mods we put in, and every file of theirs.
const PLACED: &str = "frapelago-files.txt";
/// Where the helper mod reads who to connect as.
const CONNECT: &str = "frapelago.txt";
const DISK: &str = "Couldn't change the game's files. Close the game and try again.";

#[derive(Debug, Clone, PartialEq)]
pub struct Installed {
    pub folder: PathBuf,
    /// Where Proton keeps this game's pretend Windows. Linux only, and only once the game has been opened.
    pub prefix: PathBuf,
}

fn roots() -> Vec<PathBuf> {
    if let Some(root) = std::env::var_os("FRAPELAGO_STEAM") {
        return vec![root.into()];
    }
    #[cfg(windows)]
    {
        let key = winreg::RegKey::predef(winreg::enums::HKEY_CURRENT_USER).open_subkey("Software\\Valve\\Steam");
        key.and_then(|k| k.get_value::<String, _>("SteamPath")).map(PathBuf::from).into_iter().collect()
    }
    #[cfg(not(windows))]
    {
        let home = PathBuf::from(std::env::var_os("HOME").unwrap_or_default());
        [".local/share/Steam", ".steam/steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam", "snap/steam/common/.local/share/Steam"]
            .iter().map(|p| home.join(p)).filter(|p| p.is_dir()).collect()
    }
}

/// Every value a Steam settings file has under this name.
fn values(text: &str, name: &str) -> Vec<String> {
    let pattern = regex::Regex::new(&format!(r#""{name}"\s+"((?:[^"\\]|\\.)*)""#)).expect("names are plain words");
    pattern.captures_iter(text).map(|c| c[1].replace("\\\\", "\\")).collect()
}

impl Installed {
    /// A game in the folder the player pointed at.
    pub fn at(folder: PathBuf, app: u32) -> Self {
        let apps = folder.parent().and_then(Path::parent).unwrap_or(&folder);
        Self { prefix: apps.join(format!("compatdata/{app}/pfx")), folder }
    }

    /// On Linux, Steam gets a game ready for Proton the first time it opens.
    pub fn is_new(&self) -> bool {
        !cfg!(windows) && !self.prefix.join("user.reg").exists()
    }
}

pub fn find(app: u32) -> Option<Installed> {
    let libraries = roots().into_iter().flat_map(|root| {
        let list = std::fs::read_to_string(root.join("steamapps/libraryfolders.vdf")).unwrap_or_default();
        let mut found = vec![root];
        found.extend(values(&list, "path").into_iter().map(PathBuf::from));
        found
    });
    for apps in libraries.map(|l| l.join("steamapps")) {
        let Ok(about) = std::fs::read_to_string(apps.join(format!("appmanifest_{app}.acf"))) else { continue };
        let done = values(&about, "StateFlags").first().and_then(|f| f.parse::<u32>().ok()).is_some_and(|f| f & 4 != 0);
        let Some(folder) = values(&about, "installdir").first().map(|d| apps.join("common").join(d)) else { continue };
        if done && folder.is_dir() {
            return Some(Installed::at(folder, app));
        }
    }
    None
}

/// The game's program, and whether it's a 64-bit one. Mod loaders come in both kinds.
pub fn program(folder: &Path) -> Option<(String, bool)> {
    // Unity names a game's data folder after its program.
    let name = std::fs::read_dir(folder).ok()?.flatten()
        .filter_map(|e| Some(format!("{}.exe", e.file_name().to_str()?.strip_suffix("_Data")?)))
        .find(|name| folder.join(name).is_file())?;
    let bytes = std::fs::read(folder.join(&name)).ok()?;
    let header = u32::from_le_bytes(bytes.get(0x3c..0x40)?.try_into().ok()?) as usize;
    let machine = u16::from_le_bytes(bytes.get(header + 4..header + 6)?.try_into().ok()?);
    Some((name, machine == 0x8664))
}

/// Steam on Linux gives you a game's own Linux version if it has one, and mods are made for the Windows one.
pub fn is_for_linux(folder: &Path) -> bool {
    !cfg!(windows) && std::fs::read_dir(folder).into_iter().flatten().flatten()
        .any(|e| e.file_name().to_str().is_some_and(|n| n.ends_with(".x86_64") || n.ends_with(".x86") || n == "UnityPlayer.so"))
}

/// Put the mod loader and mods in the game's folder, switched off. `store` keeps the switch meanwhile. A mod is a file's
/// name and what's in it.
pub fn install(folder: &Path, store: &Path, kind: Loader, loader: &[u8], mods: &[(String, Vec<u8>)]) -> Result<()> {
    std::fs::create_dir_all(store).or_say(DISK)?;
    let switch = names(loader)?.into_iter().map(|n| n.trim_start_matches("./").to_string())
        .find(|n| n.ends_with(".dll") && !n.contains(['/', '\\'])).or_say("The mod loader has changed, and Frapelago needs an update to use it.")?;
    let home = if kind.is_bepinex() { "BepInEx" } else { "MelonLoader" };
    let theirs = !folder.join(OURS).exists() && (folder.join(&switch).exists() || folder.join(home).exists());
    if !theirs {
        off(folder)?; // an older version may have had another switch
        unpack(loader, folder, |path| Some(if path == Path::new(&switch) { store.join(&switch) } else { folder.join(path) }))?;
        std::fs::write(folder.join(OURS), &switch).or_say(DISK)?;
    }
    // The mods only go in again when one changed, because some keep the player's settings in their own files.
    let mut sum = <md5::Md5 as md5::Digest>::new();
    mods.iter().for_each(|(_, bytes)| md5::Digest::update(&mut sum, bytes));
    let sum = format!("{:x}", md5::Digest::finalize(sum));
    let list = folder.join(PLACED);
    let before = std::fs::read_to_string(&list).unwrap_or_default();
    let mut before = before.lines();
    if before.next() == Some(&sum) {
        return Ok(());
    }
    for old in before.map(Path::new).filter(|p| p.components().all(|c| matches!(c, Component::Normal(_)))) {
        let _ = std::fs::remove_file(folder.join(old)); // an older version may use other names
    }
    let mut placed = vec![];
    for (name, bytes) in mods {
        let own = name.rsplit_once('.').map_or(name.as_str(), |(stem, _)| stem);
        let mut put = |path: Option<PathBuf>| -> Option<PathBuf> {
            let path = path?;
            // Never over a file of the game itself, or of a mod the player installed.
            if folder.join(&path).exists() && !placed.contains(&path) {
                return None;
            }
            placed.push(path.clone());
            Some(folder.join(path))
        };
        if name.to_lowercase().ends_with(".dll") {
            if let Some(target) = put(place(kind, own, &[], Path::new(name))) {
                std::fs::create_dir_all(target.parent().unwrap_or(folder)).or_say(DISK)?;
                std::fs::write(target, bytes).or_say(DISK)?;
            }
        } else {
            let all = names(bytes)?;
            unpack(bytes, folder, |path| put(place(kind, own, &all, path)))?;
            if !theirs {
                use_libraries(folder, bytes)?;
            }
        }
    }
    // MelonLoader only opens a mod's own folder if this file is in it, whatever it says.
    let folders: std::collections::BTreeSet<_> = placed.iter().filter(|p| p.starts_with("Mods") && p.extension().is_some_and(|e| e == "dll"))
        .filter_map(|p| p.iter().nth(2).and(p.iter().nth(1))).map(|own| Path::new("Mods").join(own).join("manifest.json")).collect();
    for path in folders.into_iter().filter(|p| !kind.is_bepinex() && !folder.join(p).exists()) {
        std::fs::write(folder.join(&path), "{}").or_say(DISK)?;
        placed.push(path);
    }
    let lines: Vec<_> = placed.iter().map(|p| p.display().to_string()).collect();
    std::fs::write(list, format!("{sum}\n{}\n", lines.join("\n"))).or_say(DISK)
}

/// The files of the mods we put in this game.
pub fn placed(folder: &Path) -> Vec<PathBuf> {
    std::fs::read_to_string(folder.join(PLACED)).unwrap_or_default().lines().skip(1).map(|l| folder.join(l)).collect()
}

/// The file in this game's folder that says who to connect as.
pub fn connect_file(folder: &Path) -> PathBuf {
    folder.join(CONNECT)
}

/// Some games lack parts of .NET that their mod needs. Such a mod brings them in a folder, and names the folder in its
/// own copy of the loader's settings.
fn use_libraries(folder: &Path, zipped: &[u8]) -> Result<()> {
    let setting = regex::Regex::new(r"(?im)^(dll_?search_?path_?override[ \t]*=)[ \t]*([^\r\n]*)").or_say(DISK)?;
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(zipped)).or_say(DISK)?;
    let Some(name) = archive.file_names().find(|n| n.ends_with("doorstop_config.ini")).map(String::from) else { return Ok(()) };
    let mut theirs = vec![];
    std::io::copy(&mut archive.by_name(&name).or_say(DISK)?, &mut theirs).or_say(DISK)?;
    let theirs = String::from_utf8_lossy(&theirs);
    let Some(libraries) = setting.captures(&theirs).map(|c| c[2].trim().to_string()).filter(|l| !l.is_empty()) else { return Ok(()) };
    let ours = folder.join("doorstop_config.ini");
    let text = std::fs::read_to_string(&ours).or_say(DISK)?;
    std::fs::write(ours, setting.replace(&text, |c: &regex::Captures| format!("{} {libraries}", &c[1])).as_ref()).or_say(DISK)
}

/// Where a file from a mod's download goes in the game's folder, or None if it isn't part of the mod. Authors pack
/// their mods in many ways: from the game's folder, from the loader's, in one more folder, or as loose files.
fn place(kind: Loader, name: &str, all: &[String], path: &Path) -> Option<PathBuf> {
    let parts: Vec<&str> = path.iter().filter_map(|p| p.to_str()).collect();
    let is = |part: &str, names: &[&str]| names.iter().any(|n| n.eq_ignore_ascii_case(part));
    let folders: &[&str] = if kind.is_bepinex() { &["plugins", "patchers", "config", "monomod"] } else { &["Mods", "UserLibs", "Plugins", "UserData"] };
    // How many folders deep the first one of these is, anywhere in the download.
    let depth = |wanted: &[&str]| all.iter().filter_map(|n| {
        let parts: Vec<&str> = n.split(['/', '\\']).collect();
        parts[..parts.len() - 1].iter().position(|p| is(p, wanted))
    }).min();
    // Some bring a folder of their own that goes next to the loader's, in the game's folder.
    let beside = |depth: usize, loader: &[&str]| parts.len() > depth + 1 && !is(parts[depth], loader);
    if kind.is_bepinex() {
        // Some bring the whole loader with their own files next to it, for an installer that we don't need.
        let loaders: Vec<Vec<&str>> = all.iter().map(|n| n.split(['/', '\\']).collect::<Vec<_>>()).filter(|p| p.iter().any(|p| is(p, &["BepInEx"]))).collect();
        let at = loaders.iter().filter_map(|p| p.iter().position(|p| is(p, &["BepInEx"]))).min().filter(|at| {
            *at > 0 && loaders.iter().all(|p| p.get(at + 1).is_none_or(|p| p.is_empty() || is(p, &["core"])))
        });
        if let Some(at) = at {
            let theirs = &loaders[0][..at];
            let tools = path.extension().is_some_and(|e| ["bat", "sh", "ini", "exe", "cmd", "ps1"].iter().any(|x| e.eq_ignore_ascii_case(x)));
            return (!tools && !parts.starts_with(theirs) && parts.starts_with(&theirs[..at - 1])).then(|| Path::new("BepInEx/plugins").join(parts[at - 1..].iter().collect::<PathBuf>()));
        }
        if let Some(depth) = depth(&["BepInEx"]) {
            if beside(depth, &["BepInEx", "dotnet"]) {
                return Some(parts[depth..].iter().collect());
            }
            let inside = parts.get(depth).is_some_and(|p| is(p, &["BepInEx"])) && !parts.get(depth + 1).is_some_and(|p| is(p, &["core"]));
            return inside.then(|| Path::new("BepInEx").join(parts[depth + 1..].iter().collect::<PathBuf>()));
        }
    }
    if let Some(depth) = depth(folders) {
        if !kind.is_bepinex() && beside(depth, &["Mods", "UserLibs", "Plugins", "UserData", "MelonLoader"]) {
            return Some(parts[depth..].iter().collect());
        }
        let folder = folders.iter().find(|f| parts.len() > depth + 1 && f.eq_ignore_ascii_case(parts[depth]))?;
        let rest: PathBuf = parts[depth + 1..].iter().collect();
        return Some(if kind.is_bepinex() { Path::new("BepInEx").join(folder).join(rest) } else { Path::new(folder).join(rest) });
    }
    let extra = parts.len() == 1 && path.extension().is_some_and(|e| ["apworld", "yaml", "md", "txt", "png", "json"].iter().any(|x| e.eq_ignore_ascii_case(x)));
    if kind.is_bepinex() {
        Some(Path::new("BepInEx/plugins").join(name).join(path))
    } else {
        (!extra).then(|| Path::new("Mods").join(path))
    }
}

/// The file that wakes up the mod loader, if we put it in this game.
fn switch(folder: &Path) -> Option<String> {
    std::fs::read_to_string(folder.join(OURS)).ok()
}

fn names(zipped: &[u8]) -> Result<Vec<String>> {
    Ok(zip::ZipArchive::new(std::io::Cursor::new(zipped)).or_say(DISK)?.file_names().map(|n| n.replace('\\', "/")).collect())
}

fn unpack(bytes: &[u8], folder: &Path, mut place: impl FnMut(&Path) -> Option<PathBuf>) -> Result<()> {
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(bytes)).or_say(DISK)?;
    for i in 0..archive.len() {
        let mut file = archive.by_index(i).or_say(DISK)?;
        // Some are packed with backslashes, which are part of a name on Linux.
        let path = PathBuf::from(file.name().replace('\\', "/"));
        if !path.components().all(|c| matches!(c, Component::Normal(_) | Component::CurDir)) {
            continue;
        }
        let path: PathBuf = path.components().filter(|c| *c != Component::CurDir).collect();
        if file.is_dir() || file.name().ends_with('\\') {
            continue;
        }
        let Some(target) = place(&path) else { continue };
        std::fs::create_dir_all(target.parent().unwrap_or(folder)).or_say(DISK)?;
        std::io::copy(&mut file, &mut std::fs::File::create(&target).or_say(DISK)?).or_say(DISK)?;
    }
    Ok(())
}

/// Switch the mod on for the next time the game opens. The helper mod switches it off again as soon as it has.
pub fn on(game: &Installed, store: &Path, connect: &str) -> Result<()> {
    std::fs::write(game.folder.join(CONNECT), connect).or_say(DISK)?;
    let Some(switch) = switch(&game.folder) else { return Ok(()) };
    std::fs::copy(store.join(&switch), game.folder.join(&switch)).or_say(DISK)?;
    if cfg!(windows) { Ok(()) } else { allow_in_proton(&game.prefix, switch.trim_end_matches(".dll")) }
}

/// The game is its normal self again. A mod loader the player installed stays as it was.
pub fn off(folder: &Path) -> Result<()> {
    if let Some(file) = switch(folder).map(|s| folder.join(s)).filter(|f| f.exists()) {
        std::fs::remove_file(file).or_say(DISK)?;
    }
    let _ = std::fs::remove_file(folder.join(CONNECT));
    Ok(())
}

/// Proton uses its own copy of the switch unless this game's settings say otherwise. Harmless when the mod is off.
pub fn allow_in_proton(prefix: &Path, library: &str) -> Result<()> {
    let file = prefix.join("user.reg");
    let text = std::fs::read_to_string(&file).or_say(DISK)?;
    const SECTION: &str = "[Software\\\\Wine\\\\DllOverrides]";
    let rule = format!("\"{library}\"=\"native,builtin\"");
    if text.contains(&rule) {
        return Ok(());
    }
    let changed = match text.find(SECTION) {
        Some(start) => {
            let end = text[start..].find('\n').map_or(text.len(), |n| start + n + 1);
            format!("{}{rule}\n{}", &text[..end], &text[end..])
        }
        None => format!("{text}\n{SECTION}\n{rule}\n"),
    };
    let new = file.with_extension("frapelago");
    std::fs::write(&new, changed).or_say(DISK)?;
    std::fs::rename(new, file).or_say(DISK)
}

pub fn is_running(program: &str) -> bool {
    use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, System, UpdateKind};
    let mut system = System::new();
    system.refresh_processes_specifics(ProcessesToUpdate::All, true, ProcessRefreshKind::nothing().with_cmd(UpdateKind::Always));
    // Under Proton the program is only named in the command, as a Windows path.
    system.processes().values().any(|p| p.name() == program
        || p.cmd().first().and_then(|c| c.to_str()).is_some_and(|c| c.rsplit(['/', '\\']).next() == Some(program)))
}

/// Ask Steam to do something, such as `rungameid/123` or `install/123`.
pub fn ask(what: &str) -> Result<()> {
    open(&format!("steam://{what}")).map_err(|_| Error("Couldn't open Steam. Is it installed?".into()))
}

/// On Linux, our AppImage points programs at the libraries it brings. Those we start should use their own instead.
pub fn own_libraries() -> Vec<(&'static str, std::ffi::OsString)> {
    let Some(ours) = std::env::var_os("APPDIR") else { return vec![] };
    ["LD_LIBRARY_PATH", "QT_PLUGIN_PATH", "XDG_DATA_DIRS", "GSETTINGS_SCHEMA_DIR", "PERLLIB"]
        .into_iter()
        .filter_map(|name| {
            let value = std::env::var_os(name)?;
            let others = std::env::split_paths(&value).filter(|p| !p.as_os_str().is_empty() && !p.starts_with(&ours));
            Some((name, std::env::join_paths(others).ok()?))
        })
        .collect()
}

/// How to open a Windows program on Linux, in the pretend Windows at `prefix`. A game and its helper have to use the
/// same Proton to see each other, so this is the game's own if it has one.
pub fn proton(prefix: &Path, words: &[String]) -> Result<(Vec<String>, std::collections::BTreeMap<&'static str, String>)> {
    let home = prefix.parent().or_say(DISK)?;
    let about = std::fs::read_to_string(home.join("config_info")).unwrap_or_default();
    let of_the_game = about.lines().find_map(|l| ["/files/", "/dist/"].iter().find_map(|part| l.split_once(part)).map(|(folder, _)| PathBuf::from(folder).join("proton")));
    let roots = roots();
    let newest = || {
        let mut found: Vec<PathBuf> = roots.iter().flat_map(|r| [r.join("steamapps/common"), r.join("compatibilitytools.d")])
            .flat_map(|f| std::fs::read_dir(f).into_iter().flatten().flatten().map(|e| e.path().join("proton"))).filter(|p| p.is_file()).collect();
        found.sort_by_key(|p| std::fs::metadata(p).and_then(|m| m.modified()).ok());
        found.pop()
    };
    let Some(proton) = of_the_game.filter(|p| p.is_file()).or_else(newest) else {
        let _ = ask("install/1493710");
        return Err(Error("This is a Windows program, which needs Proton to run here. Steam is asking to install it now. Press Play again when it's done.".into()));
    };
    std::fs::create_dir_all(home).or_say(DISK)?;
    let words = words.iter().enumerate().map(|(i, w)| if i > 0 && w.starts_with('/') { format!("Z:{}", w.replace('/', "\\")) } else { w.clone() });
    let command = [proton.display().to_string(), "run".into()].into_iter().chain(words).collect();
    let steam = roots.first().map(|r| r.display().to_string()).unwrap_or_default();
    Ok((command, [("STEAM_COMPAT_DATA_PATH", home.display().to_string()), ("STEAM_COMPAT_CLIENT_INSTALL_PATH", steam)].into()))
}

/// Open a page or folder in whatever the player uses for it.
pub fn open(what: &str) -> Result<()> {
    let mut command = if cfg!(windows) { std::process::Command::new("explorer") } else { std::process::Command::new("xdg-open") };
    command.envs(own_libraries()).arg(what).spawn().map(drop).or_say("Couldn't open that.")
}

/// Wait for the game to open and close again, then switch the mod off.
pub async fn switch_off_after(folder: PathBuf, program: String, turn: u64) {
    let running = || { let p = program.clone(); async move { tokio::task::spawn_blocking(move || is_running(&p)).await.unwrap_or(false) } };
    let mut waited = 0;
    while !running().await && waited < 300 { // Steam may want to update it first
        tokio::time::sleep(Duration::from_secs(3)).await;
        waited += 3;
    }
    while running().await {
        tokio::time::sleep(Duration::from_secs(3)).await;
    }
    crate::playing::finish(&folder.to_string_lossy(), turn, || drop(off(&folder)));
}

#[cfg(test)]
mod tests {
    const SWITCH: &str = "winhttp.dll";
    use super::*;
    use std::io::Write;

    fn zip(files: &[&str]) -> Vec<u8> {
        let mut zip = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
        for file in files {
            zip.start_file(*file, zip::write::SimpleFileOptions::default()).unwrap();
            zip.write_all(b"x").unwrap();
        }
        zip.finish().unwrap().into_inner()
    }

    #[test]
    fn a_game_on_another_drive_is_found_and_modded_only_while_played() {
        let place = tempfile::tempdir().unwrap();
        let (steam, drive) = (place.path().join("Steam"), place.path().join("Second Drive"));
        std::fs::create_dir_all(steam.join("steamapps")).unwrap();
        let folder = drive.join("steamapps/common/Some Game");
        std::fs::create_dir_all(folder.join("Some Game_Data")).unwrap();
        let mut exe = vec![0; 0x100];
        exe[0x3c] = 0x80;
        exe[0x84..0x86].copy_from_slice(&0x8664u16.to_le_bytes());
        std::fs::write(folder.join("Some Game.exe"), exe).unwrap();
        let path = drive.display().to_string().replace('\\', "\\\\");
        std::fs::write(steam.join("steamapps/libraryfolders.vdf"), format!("\"libraryfolders\"\n{{\n\t\"1\"\n\t{{\n\t\t\"path\"\t\t\"{path}\"\n\t}}\n}}")).unwrap();
        let about = drive.join("steamapps/appmanifest_42.acf");
        std::fs::write(&about, "\"AppState\"\n{\n\t\"StateFlags\"\t\t\"1026\"\n\t\"installdir\"\t\t\"Some Game\"\n}").unwrap();
        std::env::set_var("FRAPELAGO_STEAM", &steam);
        assert_eq!(find(42), None, "still downloading");
        std::fs::write(&about, "\"AppState\"\n{\n\t\"StateFlags\"\t\t\"4\"\n\t\"installdir\"\t\t\"Some Game\"\n}").unwrap();
        let game = find(42).unwrap();
        assert_eq!(game.folder, folder);
        assert_eq!(find(43), None);
        assert_eq!(program(&folder), Some(("Some Game.exe".into(), true)));

        std::fs::create_dir_all(&game.prefix).unwrap();
        std::fs::write(game.prefix.join("user.reg"), "WINE REGISTRY Version 2\n\n[Software\\\\Wine\\\\DllOverrides] 1700000000\n#time=1\n\"atl\"=\"builtin\"\n").unwrap();
        let store = place.path().join("store");
        let loader = zip(&["winhttp.dll", "MelonLoader/net35/MelonLoader.dll"]);
        install(&folder, &store, Loader::MelonLoader, &loader, &[("a.zip".into(), zip(&["Client v1/UserLibs/Lib.dll", "Client v1/Mods/Other.dll"])), ("Frapelago.dll".into(), b"helper".to_vec())]).unwrap();
        assert!(folder.join("Mods/Frapelago.dll").exists());
        assert!(folder.join("Mods/Other.dll").exists() && folder.join("UserLibs/Lib.dll").exists() && folder.join("MelonLoader/net35/MelonLoader.dll").exists());
        assert!(!folder.join(SWITCH).exists(), "off until played from here");
        on(&game, &store, "somewhere").unwrap();
        on(&game, &store, "somewhere").unwrap();
        assert!(folder.join(SWITCH).exists());
        if !cfg!(windows) {
            let rules = std::fs::read_to_string(game.prefix.join("user.reg")).unwrap();
            assert_eq!(rules.matches("\"winhttp\"=\"native,builtin\"").count(), 1);
            assert!(rules.contains("\"atl\"=\"builtin\""));
        }
        off(&folder).unwrap();
        assert!(!folder.join(SWITCH).exists() && !folder.join(CONNECT).exists());

        // Someone who already uses MelonLoader keeps it.
        std::fs::remove_file(folder.join(OURS)).unwrap();
        std::fs::write(folder.join(SWITCH), "theirs").unwrap();
        install(&folder, &store, Loader::MelonLoader, &loader, &[("a.zip".into(), zip(&["Mods/New.dll"]))]).unwrap();
        assert!(folder.join("Mods/New.dll").exists() && !folder.join("Mods/Other.dll").exists(), "the old version goes");
        on(&game, &store, "somewhere").unwrap();
        off(&folder).unwrap();
        assert_eq!(std::fs::read_to_string(folder.join(SWITCH)).unwrap(), "theirs");
    }

    #[test]
    fn mods_end_up_where_their_loader_looks() {
        let to = |kind, all: &[&str], path: &str| {
            let all: Vec<String> = all.iter().map(|s| s.to_string()).collect();
            place(kind, "Mod", &all, Path::new(path)).map(|p| p.to_string_lossy().replace('\\', "/"))
        };
        use Loader::{BepInEx5, MelonLoader};
        assert_eq!(to(BepInEx5, &["A/BepInEx/plugins/x/M.dll", "A/winhttp.dll"], "A/BepInEx/plugins/x/M.dll").unwrap(), "BepInEx/plugins/x/M.dll");
        assert_eq!(to(BepInEx5, &["A/BepInEx/plugins/x/M.dll", "A/winhttp.dll"], "A/winhttp.dll"), None, "it would always be on");
        assert_eq!(to(BepInEx5, &["BepInEx/core/BepInEx.dll", "BepInEx/plugins/M.dll"], "BepInEx/core/BepInEx.dll"), None, "we bring the loader");
        let whole = ["M/M.dll", "M/assets/a.png", "M/install.bat", "M/BepInEx_win/BepInEx/core/BepInEx.dll", "M/BepInEx_win/winhttp.dll"];
        assert_eq!(whole.map(|path| to(BepInEx5, &whole, path)), [Some("BepInEx/plugins/M.dll".into()), Some("BepInEx/plugins/assets/a.png".into()), None, None, None]);
        assert_eq!(to(BepInEx5, &["plugins/M.dll", "manifest.json"], "plugins/M.dll").unwrap(), "BepInEx/plugins/M.dll");
        assert_eq!(to(BepInEx5, &["plugins/M.dll", "manifest.json"], "manifest.json"), None);
        assert_eq!(to(BepInEx5, &["M/M.dll", "M/assets"], "M/assets").unwrap(), "BepInEx/plugins/Mod/M/assets");
        assert_eq!(to(BepInEx5, &[], "M.dll").unwrap(), "BepInEx/plugins/Mod/M.dll");
        assert_eq!(to(MelonLoader, &["V/Mods/M.dll", "V/README.md"], "V/Mods/M.dll").unwrap(), "Mods/M.dll");
        assert_eq!(to(MelonLoader, &["M.dll", "README.md"], "README.md"), None);
        assert_eq!(to(MelonLoader, &["A.M/M.dll", "A.M/Data/x.txt"], "A.M/Data/x.txt").unwrap(), "Mods/A.M/Data/x.txt");
        assert_eq!(to(MelonLoader, &["Mods/M.dll", "art/a.png"], "art/a.png").unwrap(), "art/a.png");
        assert_eq!(to(BepInEx5, &["BepInEx/plugins/M.dll", "Extra/a.txt"], "Extra/a.txt").unwrap(), "Extra/a.txt");
        assert_eq!(to(BepInEx5, &["BepInEx/plugins/M.dll", "dotnet/a.dll"], "dotnet/a.dll"), None);
        assert_eq!(to(MelonLoader, &["M.dll", "README.md"], "M.dll").unwrap(), "Mods/M.dll");
    }
}
