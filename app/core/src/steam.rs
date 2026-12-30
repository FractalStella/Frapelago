//! Games the player has in Steam: finding them, and putting a mod in them that is only on while they're played from
//! here. The mod loader (MelonLoader) wakes up through one file next to the game, the switch: `version.dll` or
//! `winhttp.dll`, depending on its version. Without that file the game is its normal self.

use std::path::{Component, Path, PathBuf};
use std::time::Duration;

use crate::{Error, OrSay, Result};

/// Names the switch, if it is ours and not from a mod loader the player installed.
const OURS: &str = "frapelago-mod.txt";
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

/// Put the mod loader and mods in the game's folder, switched off. `store` keeps the switch meanwhile.
pub fn install(folder: &Path, store: &Path, loader: &[u8], mods: &[u8], helper: &[u8]) -> Result<()> {
    std::fs::create_dir_all(store).or_say(DISK)?;
    let switch = names(loader)?.into_iter().map(|n| n.trim_start_matches("./").to_string())
        .find(|n| n.ends_with(".dll") && !n.contains(['/', '\\'])).or_say("The mod loader has changed, and Frapelago needs an update to use it.")?;
    let theirs = !folder.join(OURS).exists() && (folder.join(&switch).exists() || folder.join("MelonLoader").exists());
    if !theirs {
        off(folder)?; // an older version may have had another switch
        unpack(loader, folder, |path| if path == Path::new(&switch) { store.join(&switch) } else { folder.join(path) })?;
        std::fs::write(folder.join(OURS), switch).or_say(DISK)?;
    }
    // Some authors put everything in one more folder.
    let outer = names(mods)?.iter().find_map(|name| name.split_once("Mods/").map(|(outer, _)| outer.to_string())).unwrap_or_default();
    unpack(mods, folder, |path| folder.join(path.strip_prefix(&outer).unwrap_or(path)))?;
    std::fs::create_dir_all(folder.join("Mods")).or_say(DISK)?;
    std::fs::write(folder.join("Mods/Frapelago.dll"), helper).or_say(DISK)
}

/// The file that wakes up the mod loader, if we put it in this game.
fn switch(folder: &Path) -> Option<String> {
    std::fs::read_to_string(folder.join(OURS)).ok()
}

fn names(zipped: &[u8]) -> Result<Vec<String>> {
    Ok(zip::ZipArchive::new(std::io::Cursor::new(zipped)).or_say(DISK)?.file_names().map(String::from).collect())
}

fn unpack(bytes: &[u8], folder: &Path, place: impl Fn(&Path) -> PathBuf) -> Result<()> {
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(bytes)).or_say(DISK)?;
    for i in 0..archive.len() {
        let mut file = archive.by_index(i).or_say(DISK)?;
        let Some(path) = file.enclosed_name() else { continue };
        let path: PathBuf = path.components().filter(|c| *c != Component::CurDir).collect();
        if file.is_dir() {
            continue;
        }
        let target = place(&path);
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
fn allow_in_proton(prefix: &Path, library: &str) -> Result<()> {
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

/// Open a page or folder in whatever the player uses for it.
pub fn open(what: &str) -> Result<()> {
    let mut command = if cfg!(windows) { std::process::Command::new("explorer") } else { std::process::Command::new("xdg-open") };
    command.env_remove("LD_LIBRARY_PATH").arg(what).spawn().map(drop).or_say("Couldn't open that.")
}

/// Wait for the game to open and close again, then switch the mod off.
pub async fn switch_off_after(folder: PathBuf, program: String) {
    let running = || { let p = program.clone(); async move { tokio::task::spawn_blocking(move || is_running(&p)).await.unwrap_or(false) } };
    let mut waited = 0;
    while !running().await && waited < 300 { // Steam may want to update it first
        tokio::time::sleep(Duration::from_secs(3)).await;
        waited += 3;
    }
    while running().await {
        tokio::time::sleep(Duration::from_secs(3)).await;
    }
    let _ = off(&folder);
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
        install(&folder, &store, &loader, &zip(&["Client v1/UserLibs/Lib.dll", "Client v1/Mods/Other.dll"]), b"helper").unwrap();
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
        install(&folder, &store, &loader, &zip(&["Mods/Other.dll"]), b"helper").unwrap();
        on(&game, &store, "somewhere").unwrap();
        off(&folder).unwrap();
        assert_eq!(std::fs::read_to_string(folder.join(SWITCH)).unwrap(), "theirs");
    }
}
