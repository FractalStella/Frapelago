//! What Frapelago knows about each game. One small file per game in `app/games`.

use serde::{Deserialize, Serialize};

use crate::{OrSay, Result};

const FILES: &[&str] = &[
    include_str!("../../games/apquest.json"),
    include_str!("../../games/cave_story.json"),
    include_str!("../../games/gbapquest.json"),
    include_str!("../../games/tmosth.json"),
];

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
    /// The community add-on, for games that don't come with Archipelago.
    #[serde(default)]
    pub addon: Option<Release>,
    /// The game itself, for free games that may be passed on.
    #[serde(default)]
    pub files: Option<Files>,
    pub play: Play,
}

/// A file from a GitHub project's newest release.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Release {
    pub repo: String,
    /// Pattern the file's whole name has to match.
    pub file: String,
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
    /// The unchanged game, for free games that may be passed on. Each player's own version is made from it.
    pub rom: Release,
    /// Where the add-on looks for it, as `group.name` in Archipelago's settings.
    pub setting: String,
}

pub fn hook(name: &str) -> Option<&'static str> {
    match name {
        "cave_story" => Some(include_str!("../../hooks/cave_story.py")),
        "wizard" => Some(include_str!("../../hooks/wizard.py")),
        "bizhawk" => Some(include_str!("../../hooks/bizhawk.py")),
        _ => None,
    }
}

pub fn all() -> Vec<Game> {
    FILES.iter().map(|f| serde_json::from_str(f).expect("game files are checked by a test")).collect()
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
                super::Play::Component(_) => {}
                super::Play::Hook(name) => assert!(super::hook(name).is_some(), "{name}"),
                super::Play::Steam(steam) => {
                    regex::Regex::new(&steam.client.file).unwrap();
                }
                super::Play::Console(console) => {
                    regex::Regex::new(&console.rom.file).unwrap();
                    assert_eq!(console.setting.split('.').count(), 2);
                }
            }
            assert_eq!(games.iter().filter(|g| g.id == game.id || g.game == game.game).count(), 1, "{}", game.id);
        }
    }
}
