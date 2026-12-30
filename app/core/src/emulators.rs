//! Emulators for games that connect through a program of their own. Each is set up once, and every shared game keeps
//! its own saves.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use serde::Serialize;

use crate::archipelago::{Archipelago, BROKEN, DISK};
use crate::games::{Emulator, Kind, Release};
use crate::{steam, Error, OrSay, Result};

#[derive(Debug, Serialize)]
pub struct Ready {
    /// What its program is called, to recognize it.
    pub name: &'static str,
    /// How to start it. The game goes at the end.
    pub command: Vec<String>,
    pub env: BTreeMap<&'static str, String>,
    /// The kinds of file its games are.
    pub games: &'static [&'static str],
}

/// A button on the console, a key, and a button on a gamepad under each name the two emulators have for it.
const KEYS: &[(&str, &str, &[&str])] = &[
    ("Up", "Up", &["DPadUp"]), ("Right", "Right", &["DPadRight"]), ("Down", "Down", &["DPadDown"]), ("Left", "Left", &["DPadLeft"]),
    ("Triangle", "I", &["Y", "FaceNorth"]), ("Circle", "L", &["B", "FaceEast"]), ("Cross", "K", &["A", "FaceSouth"]), ("Square", "J", &["X", "FaceWest"]),
    ("Select", "Backspace", &["Back"]), ("Start", "Return", &["Start"]), ("L1", "Q", &["LeftShoulder"]), ("L2", "1", &["+LeftTrigger"]),
    ("R1", "E", &["RightShoulder"]), ("R2", "3", &["+RightTrigger"]), ("L3", "2", &["LeftStick"]), ("R3", "4", &["RightStick"]),
    ("LUp", "W", &["-LeftY"]), ("LRight", "D", &["+LeftX"]), ("LDown", "S", &["+LeftY"]), ("LLeft", "A", &["-LeftX"]),
    ("RUp", "T", &["-RightY"]), ("RRight", "H", &["+RightX"]), ("RDown", "G", &["+RightY"]), ("RLeft", "F", &["-RightX"]),
];

/// Change values in a settings file, and keep everything else the player has in it. The same name can be there twice.
fn change(text: &str, new: &[(String, String, Vec<String>)], only_missing: bool) -> String {
    let mut sections: Vec<(String, Vec<String>)> = vec![];
    for line in text.lines() {
        match line.trim().strip_prefix('[').and_then(|l| l.strip_suffix(']')) {
            Some(name) => sections.push((name.into(), vec![])),
            None if !line.trim().is_empty() => if let Some(last) = sections.last_mut() { last.1.push(line.into()) },
            None => {}
        }
    }
    for (section, name, values) in new {
        let at = sections.iter().position(|s| &s.0 == section).unwrap_or_else(|| { sections.push((section.clone(), vec![])); sections.len() - 1 });
        let lines = &mut sections[at].1;
        let is = |line: &String| line.split_once('=').is_some_and(|(key, _)| key.trim() == name);
        if only_missing && lines.iter().any(is) {
            continue;
        }
        lines.retain(|line| !is(line));
        lines.extend(values.iter().map(|value| format!("{name} = {value}")));
    }
    sections.iter().map(|(name, lines)| format!("[{name}]\n{}\n\n", lines.join("\n"))).collect()
}

fn keys(arrows: &str, enter: &str) -> Vec<(String, String, Vec<String>)> {
    KEYS.iter().map(|(button, key, pads)| {
        let key = match *key { "Up" | "Right" | "Down" | "Left" => format!("{key}{arrows}"), "Return" => enter.into(), key => key.into() };
        let pad = pads.iter().map(|p| match p.strip_prefix(['+', '-']) { Some(axis) => format!("SDL-0/{}{axis}", &p[..1]), None => format!("SDL-0/{p}") });
        ("Pad1".into(), button.to_string(), std::iter::once(format!("Keyboard/{key}")).chain(pad).collect())
    }).collect()
}

fn one(section: &str, name: &str, value: impl Into<String>) -> (String, String, Vec<String>) {
    (section.into(), name.into(), vec![value.into()])
}

/// Where one keeps the player's settings, and mods for its games.
pub fn home(data: &Path, kind: Kind) -> PathBuf {
    data.join(format!("{kind:?}").to_lowercase()).join("settings")
}

/// Install or update one, and set it up for this shared game.
pub async fn ready(app: &Archipelago, wanted: &Emulator, own: &Path, shown: &BTreeMap<String, PathBuf>) -> Result<Ready> {
    let release = |repo: &str, windows: &str, linux: &str| Release { repo: repo.into(), file: if cfg!(windows) { windows } else { linux }.into(), inside: None };
    let (name, release) = match wanted.kind {
        Kind::Pcsx2 => ("pcsx2", release("PCSX2/pcsx2", r"pcsx2-.*-windows-x64-Qt\.7z", r"pcsx2-.*-linux-appimage-x64-Qt\.AppImage")),
        Kind::DuckStation => ("duckstation", release("stenzek/duckstation", r"duckstation-windows-x64-release\.zip", r"DuckStation-x64\.AppImage")),
        Kind::Ppsspp => ("ppsspp", release("hrydgard/ppsspp", r"(?i)ppsspp-v[\w.-]*windows-x64\.zip", r"(?i)ppsspp.*x86_64\.AppImage|ppsspp.*x64\.AppImage")),
    };
    let folder = app.data.join(name);
    let programs: &[&str] = match (wanted.kind, cfg!(windows)) {
        (Kind::Pcsx2, true) => &["pcsx2-qt.exe"],
        (Kind::DuckStation, true) => &["duckstation-qt-x64-ReleaseLTCG.exe", "duckstation-qt-x64-ReleaseLTCG-SSE2.exe"],
        (Kind::Ppsspp, true) => &["PPSSPPWindows64.exe", "ppsspp_win/PPSSPPWindows64.exe"],
        (_, false) => &["AppRun", "bin/PPSSPPSDL", "usr/bin/PPSSPPSDL"],
    };
    let running = if cfg!(windows) { programs.iter().any(|p| steam::is_running(p.rsplit('/').next().unwrap_or(p))) } else { [("pcsx2-qt"), ("duckstation-qt"), ("PPSSPPSDL")].iter().any(|p| p.to_lowercase().starts_with(name) && steam::is_running(p)) };
    if running {
        return Err(Error("The emulator is already open. Close it, then press Play again.".into()));
    }
    let installed = app.newest_program(&release, &folder, false).await?;
    let program = programs.iter().map(|p| installed.join(p)).find(|p| p.is_file());
    if program.is_none() {
        eprintln!("no {programs:?} in {:?}", std::fs::read_dir(&installed).map(|d| d.flatten().map(|e| e.path()).take(30).collect::<Vec<_>>()));
    }
    let program = program.or_say(BROKEN)?;
    let settings: Vec<_> = wanted.settings.iter().map(|s| {
        let (path, value) = s.split_once('=').or_say(BROKEN)?;
        let (section, name) = path.rsplit_once('.').or_say(BROKEN)?;
        Ok(one(section, name, value))
    }).collect::<Result<_>>()?;
    let saves = own.join("saves");
    std::fs::create_dir_all(&saves).or_say(DISK)?;
    let bios = |setting: &str| shown.get(setting).filter(|p| p.is_file()).cloned().or_say("Pick your console's BIOS file first.");
    let home = folder.join("settings");
    let update = |file: PathBuf, first: Vec<_>, always: Vec<_>| -> Result<()> {
        std::fs::create_dir_all(file.parent().or_say(DISK)?).or_say(DISK)?;
        let before = std::fs::read_to_string(&file).unwrap_or_default();
        let text = change(&change(&before, &first, true), &always.into_iter().chain(settings).collect::<Vec<_>>(), false);
        std::fs::write(file, text).or_say(DISK)
    };
    let part = |path: &Path| (path.parent().map(|p| p.display().to_string()).unwrap_or_default(), path.file_name().unwrap_or_default().to_string_lossy().into_owned());
    let mut env = BTreeMap::new();
    let mut command = vec![program.display().to_string()];
    let games: &[&str] = match wanted.kind {
        Kind::Pcsx2 => {
            let (bios_folder, bios_name) = part(&bios("frapelago.ps2_bios")?);
            let mut first = keys("", "Return");
            first.extend([one("Pad1", "Type", "DualShock2"), one("InputSources", "Keyboard", "true"), one("InputSources", "SDL", "true"), one("Hotkeys", "OpenPauseMenu", "Keyboard/Escape"),
                one("Hotkeys", "ToggleFullscreen", "Keyboard/F11"), one("Hotkeys", "SaveStateToSlot", "Keyboard/F1"), one("Hotkeys", "LoadStateFromSlot", "Keyboard/F3")]);
            update(home.join("inis/PCSX2.ini"), first, vec![
                one("UI", "SettingsVersion", "1"), one("UI", "SetupWizardIncomplete", "false"), one("AutoUpdater", "CheckAtStartup", "false"),
                one("EmuCore", "EnablePINE", "true"), one("EmuCore", "PINESlot", "28011"), one("EmuCore", "EnableDiscordPresence", "false"),
                one("Folders", "Bios", bios_folder), one("Filenames", "BIOS", bios_name),
                one("Folders", "MemoryCards", saves.display().to_string()), one("Folders", "Savestates", saves.display().to_string()),
                one("MemoryCards", "Slot1_Enable", "true"), one("MemoryCards", "Slot1_Filename", "card.ps2"),
            ])?;
            command.extend(["-datapath".into(), home.display().to_string(), "--".into()]);
            &[".iso", ".bin", ".chd", ".cso", ".zso", ".gz", ".mdf", ".img"]
        }
        Kind::DuckStation => {
            let (bios_folder, bios_name) = part(&bios("frapelago.ps1_bios")?);
            let mut first = keys("Arrow", "Enter");
            first.extend([one("Pad1", "Type", "AnalogController"), one("InputSources", "SDL", "true"), one("Hotkeys", "OpenPauseMenu", "Keyboard/Escape"), one("Hotkeys", "ToggleFullscreen", "Keyboard/F11")]);
            update(home.join("settings.ini"), first, vec![
                one("Main", "SettingsVersion", "3"), one("Main", "SetupWizardIncomplete", "false"), one("AutoUpdater", "CheckAtStartup", "false"),
                one("BIOS", "SearchDirectory", bios_folder), one("BIOS", "PathNTSCU", bios_name.clone()), one("BIOS", "PathPAL", bios_name.clone()), one("BIOS", "PathNTSCJ", bios_name),
                one("MemoryCards", "Directory", saves.display().to_string()), one("Folders", "SaveStates", saves.display().to_string()),
            ])?;
            command.extend(["-dataroot".into(), home.display().to_string(), "--".into()]);
            &[".cue", ".bin", ".chd", ".iso", ".img", ".pbp", ".m3u", ".ecm"]
        }
        Kind::Ppsspp => {
            let stick = if cfg!(windows) {
                std::fs::write(program.with_file_name("installed.txt"), saves.display().to_string()).or_say(DISK)?;
                saves.clone()
            } else {
                env.insert("XDG_CONFIG_HOME", saves.display().to_string());
                env.insert("HOME", saves.display().to_string());
                saves.join("ppsspp")
            };
            update(stick.join("PSP/SYSTEM/ppsspp.ini"), vec![], vec![
                one("General", "FirstRun", "False"), one("General", "CheckForNewVersion", "False"), one("General", "RemoteDebuggerOnStartup", "True"),
            ])?;
            &[".iso", ".cso", ".chd", ".pbp"]
        }
    };
    Ok(Ready { name, command, env, games })
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_players_own_settings_stay() {
        let before = "[UI]\nTheme = dark\n[Pad1]\nUp = Keyboard/Z\n";
        let keys = super::keys("", "Return");
        let after = super::change(&super::change(before, &keys, true), &[super::one("UI", "Wizard", "false")], false);
        assert!(after.contains("[UI]\nTheme = dark\nWizard = false\n"), "{after}");
        assert!(after.contains("Up = Keyboard/Z\n") && !after.contains("Up = Keyboard/Up"), "{after}");
        assert!(after.contains("L2 = Keyboard/1\nL2 = SDL-0/+LeftTrigger\n"), "{after}");
    }
}
