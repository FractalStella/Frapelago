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
    let home = data.join(format!("{kind:?}").to_lowercase()).join("settings");
    match kind {
        Kind::Dolphin => data.join("dolphin-settings"),
        Kind::Azahar if !cfg!(windows) => home.join("azahar-emu"),
        // Archipelago programs look for it where it always is, so that's how it looks to them.
        Kind::Cemu if !cfg!(windows) => home.join(".local/share/Cemu"),
        Kind::Cemu => home.join("Cemu"),
        _ => home,
    }
}

/// The buttons of a Wii U GamePad in the order Cemu counts them, on the same keys as the other emulators.
fn wii_u_keys() -> String {
    // Letters, then up, down, left, right, Return and Backspace.
    let special: [u32; 6] = if cfg!(windows) { [38, 40, 37, 39, 13, 8] } else { [65362, 65364, 65361, 65363, 65293, 65288] };
    let letter = |c: char| if cfg!(windows) { c.to_ascii_uppercase() as u32 } else { c as u32 };
    let keys = "lkijqe13".chars().map(letter).chain([special[4], special[5]]).chain(special[..4].iter().copied()).chain("24wsadtgfh".chars().map(letter));
    let entries: String = keys.enumerate().map(|(i, key)| format!("<entry><mapping>{}</mapping><button>{key}</button></entry>\n", i + 1)).collect();
    format!("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<emulated_controller>\n<type>Wii U GamePad</type>\n<controller>\n<api>Keyboard</api>\n<uuid>keyboard</uuid>\n<display_name>Keyboard</display_name>\n<mappings>\n{entries}</mappings>\n</controller>\n</emulated_controller>\n")
}

/// Change values in RetroArch's settings, which have no sections.
fn change_plain(text: &str, new: &[(&str, String)]) -> String {
    let kept = text.lines().filter(|line| !line.split_once('=').is_some_and(|(key, _)| new.iter().any(|(name, _)| key.trim() == *name)));
    kept.map(String::from).chain(new.iter().map(|(name, value)| format!("{name} = \"{value}\""))).map(|line| line + "\n").collect()
}

/// The newest file with one of these names somewhere in a folder.
fn within(folder: &Path, names: &dyn Fn(&str) -> bool, depth: usize) -> Option<PathBuf> {
    let mut entries: Vec<_> = std::fs::read_dir(folder).ok()?.flatten().map(|e| e.path()).collect();
    entries.sort();
    let is = |p: &PathBuf| p.is_file() && p.file_name().is_some_and(|n| names(&n.to_string_lossy()));
    entries.iter().find(|p| is(p)).cloned().or_else(|| if depth == 0 { None } else { entries.iter().filter(|p| p.is_dir()).find_map(|p| within(p, names, depth - 1)) })
}

/// Let a folder also be found under another name.
fn stand_in(name: &Path, folder: &Path) -> Result<()> {
    std::fs::create_dir_all(folder).or_say(DISK)?;
    #[cfg(windows)]
    if !name.exists() {
        // Unlike other links, everyone may make this one.
        let done = std::process::Command::new("cmd").args(["/c", "mklink", "/J"]).arg(name).arg(folder).stdout(std::process::Stdio::null()).status().or_say(DISK)?;
        done.success().then_some(()).or_say(DISK)?;
    }
    #[cfg(not(windows))]
    if !name.exists() {
        std::os::unix::fs::symlink(folder, name).or_say(DISK)?;
    }
    Ok(())
}

/// Install or update one, and set it up for this shared game.
pub async fn ready(app: &Archipelago, wanted: &Emulator, own: &Path, shown: &BTreeMap<String, PathBuf>) -> Result<Ready> {
    if wanted.kind == Kind::Dolphin {
        let command = app.dolphin(&own.join("saves"), &wanted.settings).await?;
        return Ok(Ready { name: "dolphin", command, env: BTreeMap::new(), games: &[".iso", ".gcm", ".rvz", ".wbfs", ".ciso", ".gcz", ".wia", ".json"] });
    }
    if wanted.kind == Kind::BizHawk {
        if let Some(bios) = shown.get("frapelago.ps1_bios") {
            let folder = app.data.join("bizhawk/Firmware"); // it recognizes them by what's inside
            std::fs::create_dir_all(&folder).or_say(DISK)?;
            std::fs::copy(bios, folder.join(bios.file_name().or_say(BROKEN)?)).or_say(DISK)?;
        }
        let set_up = app.emulator(&BTreeMap::new()).await?;
        let command = serde_json::from_value(set_up["command"].clone()).or_say(BROKEN)?;
        let env = ["LD_LIBRARY_PATH", "MONO_PATH", "MONO_CFG_DIR", "MONO_CRASH_NOFILE", "MONO_WINFORMS_XIM_STYLE"].into_iter()
            .filter_map(|name| Some((name, set_up["env"][name].as_str()?.to_string()))).collect();
        return Ok(Ready { name: "bizhawk", command, env, games: &[".cue", ".chd", ".iso", ".z64", ".gba", ".gb", ".gbc", ".nes", ".sfc", ".nds"] });
    }
    let release = |repo: &str, windows: &str, linux: &str| Release { repo: repo.into(), file: if cfg!(windows) { windows } else { linux }.into(), inside: None };
    let (name, release) = match wanted.kind {
        Kind::Pcsx2 => ("pcsx2", release("PCSX2/pcsx2", r"pcsx2-.*-windows-x64-Qt\.7z", r"pcsx2-.*-linux-appimage-x64-Qt\.AppImage")),
        Kind::DuckStation => ("duckstation", release("stenzek/duckstation", r"duckstation-windows-x64-release\.zip", r"DuckStation-x64\.AppImage")),
        Kind::Ppsspp => ("ppsspp", release("hrydgard/ppsspp", r"(?i)ppsspp-v[\w.-]*windows-x64\.zip", r"(?i)ppsspp.*x86_64\.AppImage|ppsspp.*x64\.AppImage")),
        Kind::RetroArch => ("retroarch", Release { repo: format!("=https://buildbot.libretro.com/stable/1.22.2/{}/x86_64/RetroArch.7z", if cfg!(windows) { "windows" } else { "linux" }), file: ".*".into(), inside: None }),
        Kind::Azahar => ("azahar", release("azahar-emu/azahar", r"(?i)azahar-(windows|win)[\w.-]*\.zip", r"(?i)azahar(-linux)?(-appimage)?(-[\d.]+)?\.AppImage")),
        Kind::Cemu => ("cemu", release("cemu-project/Cemu", r"(?i)cemu-[\w.-]*windows-x64\.zip", r"(?i)cemu-[\w.-]*x86_64\.AppImage")),
        Kind::Dolphin | Kind::BizHawk => return Err(Error(BROKEN.into())), // handled above
    };
    let folder = app.data.join(name);
    let programs: &[&str] = match (wanted.kind, cfg!(windows)) {
        (Kind::Pcsx2, true) => &["pcsx2-qt.exe"],
        (Kind::DuckStation, true) => &["duckstation-qt-x64-ReleaseLTCG.exe", "duckstation-qt-x64-ReleaseLTCG-SSE2.exe"],
        (Kind::Ppsspp, true) => &["PPSSPPWindows64.exe", "ppsspp_win/PPSSPPWindows64.exe"],
        (Kind::RetroArch | Kind::Azahar | Kind::Cemu | Kind::Dolphin | Kind::BizHawk, true) => &["retroarch.exe", "azahar.exe", "Cemu.exe"],
        (_, false) => &["AppRun", "bin/PPSSPPSDL", "usr/bin/PPSSPPSDL"],
    };
    let running = if cfg!(windows) { programs.iter().any(|p| steam::is_running(p.rsplit('/').next().unwrap_or(p))) } else { ["pcsx2-qt", "duckstation-qt", "PPSSPPSDL", "retroarch", "azahar", "Cemu"].iter().any(|p| p.to_lowercase().starts_with(name) && steam::is_running(p)) };
    if running {
        return Err(Error("The emulator is already open. Close it, then press Play again.".into()));
    }
    let installed = app.newest_program(&release, &folder, false).await?;
    let mut program = programs.iter().map(|p| installed.join(p)).find(|p| p.is_file());
    if program.is_none() && !cfg!(windows) {
        // Some come as an archive with an AppImage in it.
        if let Some(image) = within(&installed, &|n| n.ends_with(".AppImage"), 2) {
            crate::recipe::unpack_appimage(&image, &installed.join("open"))?;
            std::fs::remove_file(image).or_say(DISK)?;
        }
        program = Some(installed.join("open/AppRun")).filter(|p| p.is_file());
    }
    // Others have a folder in their archive, with a version number in its name.
    let program = program.or_else(|| within(&installed, &|n| programs.contains(&n), 2));
    if program.is_none() {
        eprintln!("no {programs:?} in {:?}", std::fs::read_dir(&installed).map(|d| d.flatten().map(|e| e.path()).take(30).collect::<Vec<_>>()));
    }
    let program = program.or_say(BROKEN)?;
    let core = wanted.settings.iter().find_map(|s| s.strip_prefix("core="));
    let settings: Vec<_> = wanted.settings.iter().filter(|s| !s.starts_with("core=")).map(|s| {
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
        Kind::RetroArch => {
            let core = core.or_say(BROKEN)?;
            let (system, end) = if cfg!(windows) { ("windows", "dll") } else { ("linux", "so") };
            let from = Release { repo: format!("=https://buildbot.libretro.com/nightly/{system}/x86_64/latest/{core}_libretro.{end}.zip"), file: ".*".into(), inside: None };
            let library = within(&app.newest_program(&from, &folder.join("cores").join(core), false).await?, &|n| n.ends_with(end), 2).or_say(BROKEN)?;
            let file = home.join("retroarch.cfg");
            std::fs::create_dir_all(home.join("config")).or_say(DISK)?;
            let place = |path: &Path| path.display().to_string();
            let always = [
                ("network_cmd_enable", "true".into()), ("network_cmd_port", "55355".into()), ("quit_press_twice", "false".into()),
                ("savefile_directory", place(&saves)), ("savestate_directory", place(&saves)), ("rgui_config_directory", place(&home.join("config"))),
                ("sort_savefiles_enable", "false".into()), ("pause_nonactive", "false".into()),
            ];
            std::fs::write(&file, change_plain(&std::fs::read_to_string(&file).unwrap_or_default(), &always)).or_say(DISK)?;
            command.extend(["--config".into(), file.display().to_string(), "-L".into(), library.display().to_string()]);
            &[".sms", ".md", ".gen", ".bin", ".z64", ".n64", ".v64", ".sfc", ".smc", ".gb", ".gbc", ".gba", ".nes"]
        }
        Kind::Azahar => {
            // On Windows it looks for this name next to itself. The folder has to stay when a new version comes.
            let config = if cfg!(windows) {
                stand_in(&program.with_file_name("user"), &home)?;
                home.join("config")
            } else {
                env.insert("XDG_DATA_HOME", home.display().to_string());
                env.insert("XDG_CONFIG_HOME", home.join("config").display().to_string());
                std::fs::create_dir_all(home.join("azahar-emu")).or_say(DISK)?;
                home.join("config/azahar-emu")
            };
            let mut always = vec![one("Miscellaneous", "check_for_update_on_start", "false"), one("Debugging", "enable_rpc_server", "true"), one("UI", "firstStart", "false"), one("UI", "confirmClose", "false")];
            always.extend(["Miscellaneous.check_for_update_on_start", "Debugging.enable_rpc_server", "UI.firstStart", "UI.confirmClose"].iter().filter_map(|n| n.split_once('.')).map(|(section, name)| one(section, &format!("{name}\\default"), "false")));
            update(config.join("qt-config.ini"), vec![], always)?;
            &[".3ds", ".cci", ".cxi", ".app", ".zcci"]
        }
        Kind::Cemu => {
            let data = self::home(&app.data, Kind::Cemu);
            let config = if cfg!(windows) {
                stand_in(&program.with_file_name("portable"), &data)?;
                env.insert("APPDATA", home.display().to_string());
                data.clone()
            } else {
                for (name, place) in [("HOME", ""), ("XDG_DATA_HOME", ".local/share"), ("XDG_CONFIG_HOME", ".config"), ("XDG_CACHE_HOME", ".cache")] {
                    env.insert(name, home.join(place).display().to_string());
                }
                home.join(".config/Cemu")
            };
            for new in [&data, &config.join("controllerProfiles"), &saves] {
                std::fs::create_dir_all(new).or_say(DISK)?;
            }
            let first = [("settings.xml", "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<content>\n    <check_update>false</check_update>\n    <GraphicPack>\n    </GraphicPack>\n</content>\n".to_string()), ("controllerProfiles/controller0.xml", wii_u_keys())];
            for (name, text) in first {
                if !config.join(name).exists() {
                    std::fs::write(config.join(name), text).or_say(DISK)?;
                }
            }
            command.extend(["--mlc".into(), saves.display().to_string(), "-g".into()]);
            &[".wua", ".wud", ".wux", ".rpx", ".wuhb"]
        }
        Kind::Dolphin | Kind::BizHawk => &[],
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
