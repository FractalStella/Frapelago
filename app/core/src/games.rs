//! What Frapelago knows about each game. One small file per game in `app/games`.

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
    /// The community add-on, for games that don't come with Archipelago.
    #[serde(default)]
    pub addon: Option<Release>,
    /// The game itself, for free games that may be passed on.
    #[serde(default)]
    pub files: Option<Files>,
    /// The player's own game files that creating a shared game with this one takes, on the host's computer.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub create: Vec<GameFile>,
    pub play: Play,
}

/// A file from a project's newest release. `repo` is a GitHub project, the address of a Codeberg-like one, or a file.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Release {
    pub repo: String,
    /// Pattern the file's whole name has to match.
    pub file: String,
    /// For add-ons that come in a zip with other things: the add-on's name inside it.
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
    /// A game the player sets up from its author's guide. We do the rest: the add-on, the settings, the shared game, the
    /// game's own Archipelago program if it has one, and showing where to connect.
    Guided(Guided),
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
    /// The mod, as a zip to unpack in the game's folder.
    pub client: Release,
    /// Our own small mod that connects without asking, from `app/mods`.
    pub helper: String,
}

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
}

pub fn hook(name: &str) -> Option<&'static str> {
    match name {
        "cave_story" => Some(include_str!("../../hooks/cave_story.py")),
        "create" => Some(include_str!("../../hooks/create.py")),
        "client" => Some(include_str!("../../hooks/client.py")),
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
        for game in &games {
            if let Some(addon) = &game.addon {
                regex::Regex::new(&addon.file).unwrap();
            }
            match &game.play {
                super::Play::Component(_) | super::Play::Guided(_) => {}
                super::Play::Hook(name) => assert!(super::hook(name).is_some(), "{name}"),
                super::Play::Steam(steam) => {
                    regex::Regex::new(&steam.client.file).unwrap();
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
