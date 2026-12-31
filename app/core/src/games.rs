//! What Frapelago knows about each game. One small file per game in `app/games`.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

use crate::{OrSay, Result};

/// Games with their own recipe. Everything else comes from the list that `app/survey` makes.
const FILES: &[&str] = &[
    include_str!("../../games/apquest.json"),
    include_str!("../../games/cave_story.json"),
    include_str!("../../games/gbapquest.json"),
    include_str!("../../games/tmosth.json"),
];
const LIST: &str = include_str!("../../games/list.json");

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Game {
    pub id: String,
    /// The name Archipelago knows the game by.
    pub game: String,
    pub title: String,
    pub about: String,
    /// Unstable games are listed too, with a warning.
    pub stable: bool,
    /// Marked 18+ or unrated on the community's list.
    #[serde(default)]
    pub adult: bool,
    /// Its add-on is missing or doesn't work with the newest Archipelago, so nobody can play it right now.
    #[serde(default)]
    pub broken: bool,
    /// What the player needs to have for it, where that isn't Steam's or a file, like "Minecraft: Java Edition".
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub own: Option<String>,
    /// The community add-on, for games that don't come with Archipelago.
    #[serde(default)]
    pub addon: Option<Release>,
    /// Other add-ons that this one builds on.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub also: Vec<Release>,
    /// The game itself, for free games that may be passed on.
    #[serde(default)]
    pub files: Option<Files>,
    /// The player's own game files that creating a shared game with this one takes, on the host's computer.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub create: Vec<GameFile>,
    /// For games that are made on a page of their author's, which gives the player their settings and their game.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub made_on: Option<MadeOn>,
    /// Where the game asks where to connect, for games the player has to tell that.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ask: Option<Ask>,
    pub play: Play,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Ask {
    /// What to press or look for, in whole sentences. From `survey/where.txt`.
    #[serde(skip_serializing_if = "String::is_empty")]
    pub at: String,
    /// The whole line to type, for games that take one, with `{address}`, `{host}`, `{port}` and `{name}`.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub line: Option<String>,
    /// It gets to the right place under the right name, whatever is in its boxes. From `survey/leads.txt`.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub leads: bool,
    /// Nobody has to press anything.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub itself: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MadeOn {
    pub page: String,
    /// What to do there, a step at a time. `{name}` is the player's name, which the page asks for.
    pub steps: Vec<String>,
}

/// A file from a project's newest release. `repo` is a GitHub project, the address of a Codeberg-like one, of a GitLab
/// or GameBanana one, or an add-on. After `=`, it's the address of any other file.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Release {
    pub repo: String,
    /// Pattern the file's whole name has to match.
    pub file: String,
    /// For add-ons that come in a zip with other things: the add-on's name inside it. Or, for ones whose author only
    /// publishes what they're made of: a name for it, `=`, and the folder in the project that it's in.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub inside: Option<String>,
}

/// One folder out of a GitHub project's newest release.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Files {
    pub repo: String,
    pub keep: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Play {
    /// The Archipelago launcher entry that starts this game and accepts a connection link.
    Component(String),
    /// A script in `app/hooks`, for games whose own launcher asks questions we can answer. It is given the folder
    /// with the game's files, and the address to connect to.
    Hook(String),
    /// A console game, played in BizHawk.
    Console(Console),
    /// A game the player has in Steam, with a mod that is only on while it's played from here.
    Steam(Steam),
    /// Any other game that can be set up without the player: what to download, where it goes, and what to open.
    Recipe(Box<Recipe>),
    /// A game the player sets up from its author's guide. We do the rest: the add-on, the settings, the shared game, the
    /// game's own Archipelago program if it has one, and showing where to connect.
    Guided(Guided),
}

/// Text in it may name a place: `{game}` is where the player has the game, `{own}` a folder of this shared game's own,
/// `{documents}`, `{roaming}`, `{local}` and `{user}` the player's Windows folders (in the game's own pretend Windows on
/// Linux), and `{file}` the player's own copy of a console game, and `{emulator}` where its emulator keeps settings `{program}` that emulator and `{programs}` its folder. `{beside}` is the folder that file is in, `{above}` the one
/// around that, and `{made}` what its Archipelago program makes, without its ending. `{exe}` is `.exe` on Windows. `{ap}` is Archipelago's folder. `{host}`, `{port}`, `{address}` and `{name}` say where to
/// connect.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(deny_unknown_fields, default)]
pub struct Recipe {
    /// The game's number in Steam, if it's there.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub steam: Option<u32>,
    /// A program in the game's folder, for games that aren't in Steam. The player shows us the folder once.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub program: Option<String>,
    /// What that folder is, if it isn't just the game's.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub place: Option<String>,
    /// Which of the player's own files it takes, such as a console game.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub files: Vec<GameFile>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub get: Vec<Get>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub write: Vec<Write>,
    /// What to change in a file that is already there, such as the game's own settings.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub change: Vec<Change>,
    /// Where each player's own file goes, for games whose Archipelago program doesn't take it.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub patch: Option<Get>,
    /// Answers for Archipelago's settings, such as where the game is. After `windows ` or `linux `, only there.
    #[serde(skip_serializing_if = "BTreeMap::is_empty")]
    pub settings: BTreeMap<String, String>,
    /// The game's program in Archipelago's launcher, which we connect.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub client: Option<String>,
    /// What to tell that program once it's connected, such as `/patch`. After `first:`, just before.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub say: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub emulator: Option<Emulator>,
    /// Something only the player can do, once, in plain words.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub once: Option<String>,
    /// Mods from Steam's Workshop. The player presses Subscribe, and Steam does the rest.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub workshop: Vec<u64>,
    /// Which .NET its program was made for, such as `9.0`, `10.0-x86` or `9.0 9.0-x86`. We bring it, so nothing gets installed.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub dotnet: Option<String>,
    /// What the Archipelago program changes in the player's game, so we can put it back.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub keep: Vec<String>,
    /// What to run and wait for before anything opens, such as an author's own installer. After `<` is what to type in it. Starts with
    /// `unless` and a file for what only has to happen while that isn't there.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub first: Vec<Vec<String>>,
    /// What to open, each with its arguments: a file, a web page, `steam`, `emulator` or `page` for a
    /// web page with a script added to it. The last one is the game.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub open: Vec<Vec<String>>,
    /// What to open after that program did as it was told, for games it makes a changed copy of. Starts with `after` and a
    /// file if it has to wait for that.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub then: Vec<Vec<String>>,
    /// The same on Linux, where that differs. Without it, a Windows program runs in Proton.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub open_on_linux: Option<Vec<Vec<String>>>,
    /// The player types in where to connect, so we show it.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub type_in: bool,
    /// We wrote that where the game looks for it, so the player only has to press its own button.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub filled: bool,
    /// Its program looks into the game's memory in a way that only Windows has.
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub windows_only: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub guide: Option<String>,
}

/// Something to download and where it goes. In the game's folder it's only there while the game is played from here.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Get {
    /// As in a release. Without one, `file` is a file or folder of the player's to copy.
    #[serde(default)]
    pub repo: String,
    /// Pattern the file's whole name has to match.
    #[serde(default)]
    pub file: String,
    /// The same for Linux, if there's a different one.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub linux: Option<String>,
    /// The folder it goes in. If it ends with a name after `=`, that's the file's new name.
    pub to: String,
    /// Take only this folder out of the download.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub only: Option<String>,
    /// It isn't the file itself but the changes to one, in `to`.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub changes: bool,
    /// Keep the archive as it is.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub packed: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Write {
    pub to: String,
    pub text: String,
    /// It's the mod's own file and holds other things too. Only set these in it, and leave it there afterwards.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub merge: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Change {
    /// After a `!` is a file inside a zip.
    pub to: String,
    /// Pattern for what to replace. If it isn't there, nothing changes.
    pub find: String,
    pub with: String,
    /// It only saves the player some typing, so it's fine if the file isn't there.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub maybe: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Emulator {
    pub kind: Kind,
    /// Settings this game needs, as `Section.Name=value`.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub settings: Vec<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Pcsx2,
    DuckStation,
    Ppsspp,
    /// For games that need more done to their disc than `Dolphin` below does.
    Dolphin,
    /// Plays with the core that its settings name, as `core=genesis_plus_gx`.
    RetroArch,
    /// Nintendo 3DS.
    Azahar,
    /// Wii U.
    Cemu,
    /// For games whose Archipelago program is apart from the add-on.
    BizHawk,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Guided {
    #[serde(default)]
    pub guide: Option<String>,
    /// Where the author publishes the mod or game.
    #[serde(default)]
    pub files: Option<String>,
    /// The Archipelago launcher entry that connects this game.
    #[serde(default)]
    pub client: Option<String>,
    /// Whether every player gets their own file to put in the game.
    #[serde(default)]
    pub patch: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Steam {
    /// The game's number in Steam.
    pub app: u32,
    pub loader: Loader,
    /// The mod and whatever it needs, each a zip or a single file.
    pub mods: Vec<Release>,
    /// Our own small mod that connects without asking, from `app/mods`. Without one, the player types in where to connect.
    #[serde(default)]
    pub helper: Option<String>,
    /// Where its mod remembers where to connect, so that the player finds that filled in. From `survey/boxes.py`.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub boxes: Vec<Write>,
    /// The author's guide, for when something is unclear.
    #[serde(default)]
    pub guide: Option<String>,
}

/// What wakes up mods inside a Unity game. A mod is made for one of these.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Loader {
    MelonLoader,
    BepInEx5,
    /// BepInEx 6, for games made with Unity's older way of shipping code, Mono.
    BepInEx6Mono,
    BepInEx6Il2cpp,
}

impl Loader {
    pub fn release(self, is_64: bool) -> Release {
        let bits = if is_64 { "x64" } else { "x86" };
        let (repo, file) = match self {
            Self::MelonLoader => ("LavaGang/MelonLoader", format!(r"MelonLoader\.{bits}\.zip")),
            Self::BepInEx5 => ("BepInEx/BepInEx", format!(r"BepInEx_(win_)?{bits}_5\..*\.zip")),
            Self::BepInEx6Mono => (BEPINEX_BUILDS, format!(r"BepInEx-Unity\.Mono-win-{bits}-.*\.zip")),
            Self::BepInEx6Il2cpp => (BEPINEX_BUILDS, format!(r"BepInEx-Unity\.IL2CPP-win-{bits}-.*\.zip")),
        };
        Release { repo: repo.into(), file, inside: None }
    }

    pub fn is_bepinex(self) -> bool {
        self != Self::MelonLoader
    }
}

pub const GITLAB: &str = "https://gitlab.com/";
/// Followed by a mod's number.
pub const GAMEBANANA: &str = "https://gamebanana.com/mods/";
/// BepInEx 6 is only published here for now.
pub const DOLPHIN: &str = "https://dl.dolphin-emu.org/releases";
/// Part of the address of every game's page there.
pub const ITCH: &str = ".itch.io/";
/// Followed by the name of a mod for Vintage Story.
pub const VINTAGE_STORY: &str = "vintagestory:";
/// Followed by the name of a mod for Hollow Knight, or by nothing for what wakes them up.
pub const HOLLOW_KNIGHT: &str = "modlinks:";
pub const BEPINEX_BUILDS: &str = "https://builds.bepinex.dev/projects/bepinex_be";
/// Followed by a mod's author and name.
pub const THUNDERSTORE: &str = "https://thunderstore.io/api/experimental/package/";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Console {
    /// The unchanged game, for free games that may be passed on. Players bring their own copy of any other game.
    #[serde(default)]
    pub rom: Option<Release>,
    /// The game files the add-on looks for. Each player's own version is made from them.
    pub files: Vec<GameFile>,
    /// Super Nintendo games connect through one more program, SNI.
    #[serde(default)]
    pub snes: bool,
    /// The web page that connects such a game, instead of Archipelago's own program. `{address}` is where the game is.
    /// Or `patch`, the page that makes the player's own version, and how the file that it gives them ends.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub page: Option<String>,
    /// What in the add-on makes the player's own version out of their patch and their game, as `add_on.module.function`,
    /// or `changer` and how to tell our own program.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub make: Option<String>,
    /// The part of BizHawk that has to play this, by the console's name there.
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub cores: BTreeMap<String, String>,
    /// Older games have an Archipelago program and BizHawk script of their own.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub own: Option<OwnClient>,
    /// GameCube and Wii games open in Dolphin, and connect through their add-on's own program.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dolphin: Option<Box<Dolphin>>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Dolphin {
    /// The program's name in Archipelago's launcher.
    pub client: String,
    /// The program makes the player's own version and opens it. Otherwise the game is played as it is.
    #[serde(default)]
    pub opens: bool,
    /// The program makes the player's own version next to their patch, and leaves opening it to us.
    #[serde(default)]
    pub makes: bool,
    /// A mod that Dolphin puts over the disc, without changing it.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub over: Option<Release>,
    /// The player's own file is such a mod.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub own_over: bool,
    /// Codes this game needs, by the disc's own number.
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub codes: BTreeMap<String, String>,
    /// Settings of Dolphin's that this game needs, as `File.Section.Name=value`.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub settings: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OwnClient {
    /// Its name in Archipelago's launcher.
    pub client: String,
    /// The script's name in Archipelago's `data/lua`. The add-on may bring it. Without one, the program looks into the emulator.
    pub script: String,
    /// The game is played as it is, and the program leaves opening it to us.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub plain: bool,
    /// Where its author publishes that script, if it's apart from the add-on.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub from: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GameFile {
    /// Where the add-on looks for it, as `group.name` in Archipelago's settings.
    pub setting: String,
    pub title: String,
    /// The versions that work, if the add-on says so.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub md5s: Vec<String>,
    /// For a mod that only its own site may hand out: the page to get it from. The player downloads it there and shows it to us.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub page: Option<String>,
    /// What has to be in that download, so a wrong one is noticed right away.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub has: Option<String>,
}

/// What makes a game that is a web page connect to the right place. A page gets it with where that is.
pub const CONNECT_PAGE: &str = include_str!("../../hooks/connect.js");

pub fn hook(name: &str) -> Option<&'static str> {
    match name {
        "cave_story" => Some(include_str!("../../hooks/cave_story.py")),
        "create" => Some(include_str!("../../hooks/create.py")),
        "dolphin" => Some(include_str!("../../hooks/dolphin.py")),
        "client" => Some(include_str!("../../hooks/client.py")),
        "own_client" => Some(include_str!("../../hooks/own_client.py")),
        "recipe" => Some(include_str!("../../hooks/recipe.py")),
        "minecraft" => Some(include_str!("../../hooks/minecraft.py")),
        "relay" => Some(include_str!("../../hooks/relay.py")),
        "web" => Some(include_str!("../../hooks/web.py")),
        "snes" => Some(include_str!("../../hooks/snes.py")),
        "wizard" => Some(include_str!("../../hooks/wizard.py")),
        "bizhawk" => Some(include_str!("../../hooks/bizhawk.py")),
        _ => None,
    }
}

pub fn all() -> Vec<Game> {
    static ALL: std::sync::OnceLock<Vec<Game>> = std::sync::OnceLock::new();
    ALL.get_or_init(|| {
        let mut games: Vec<Game> = FILES.iter().map(|f| serde_json::from_str(f).expect("game files are checked by a test")).collect();
        let listed: Vec<Game> = serde_json::from_str(LIST).expect("game files are checked by a test");
        games.extend(listed);
        games
    }).clone()
}

pub fn find(name: &str) -> Result<Game> {
    all().into_iter().find(|g| g.game == name).or_say("This version of Frapelago doesn't know that game yet.")
}

#[cfg(test)]
mod tests {
    #[test]
    fn every_game_file_is_valid() {
        let games = super::all();
        let names = regex::Regex::new(r"\{([a-z_]+)\}").unwrap();
        for game in &games {
            if let Some(addon) = &game.addon {
                regex::Regex::new(&addon.file).unwrap();
            }
            match &game.play {
                super::Play::Component(_) | super::Play::Guided(_) => {}
                super::Play::Recipe(recipe) => {
                    recipe.get.iter().filter(|g| !g.repo.is_empty()).for_each(|g| drop(regex::Regex::new(&g.file).unwrap()));
                    recipe.get.iter().filter_map(|g| g.only.as_ref()).for_each(|o| drop(regex::Regex::new(o).unwrap()));
                    recipe.change.iter().for_each(|c| drop(regex::Regex::new(&c.find).unwrap()));
                    let settings: std::collections::BTreeSet<_> = recipe.files.iter().map(|f| &f.setting).collect();
                    assert_eq!(settings.len(), recipe.files.len(), "{} asks for two files under one name", game.id);
                    assert!(!recipe.open.is_empty() || recipe.client.is_some(), "{} opens nothing", game.id);
                    let text = serde_json::to_string(recipe).unwrap();
                    assert!(!text.contains("{game}") || recipe.steam.is_some() || recipe.program.is_some(), "{} needs a folder", game.id);
                    let known = ["game", "own", "documents", "roaming", "local", "user", "file", "host", "port", "address", "name", "emulator", "program", "ap", "python", "patch", "file2", "file3", "file4", "beside", "above", "made", "exe", "programs", "own_slashed", "home", "godot", "connect_js"];
                    names.captures_iter(&text).for_each(|n| assert!(known.contains(&&n[1]), "{} asks for {}", game.id, &n[1]));
                }
                super::Play::Hook(name) => assert!(super::hook(name).is_some(), "{name}"),
                super::Play::Steam(steam) => {
                    assert!(!steam.mods.is_empty(), "{}", game.id);
                    steam.mods.iter().for_each(|m| drop(regex::Regex::new(&m.file).unwrap()));
                }
                super::Play::Console(console) => {
                    assert!(!console.files.is_empty(), "{}", game.id);
                    assert!(console.files.iter().all(|f| f.setting.contains('.')), "{}", game.id);
                }
            }
            assert_eq!(games.iter().filter(|g| g.id == game.id || g.game == game.game).count(), 1, "{}", game.id);
        }
    }
}
