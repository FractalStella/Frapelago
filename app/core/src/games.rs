//! What Frapelago knows about each game. One small file per game in `app/games`.

use serde::{Deserialize, Serialize};

use crate::{OrSay, Result};

const FILES: &[&str] = &[include_str!("../../games/apquest.json"), include_str!("../../games/cave_story.json")];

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
}

pub fn hook(name: &str) -> Option<&'static str> {
    match name {
        "cave_story" => Some(include_str!("../../hooks/cave_story.py")),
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
            if let super::Play::Hook(name) = &game.play {
                assert!(super::hook(name).is_some(), "{name}");
            }
            assert_eq!(games.iter().filter(|g| g.id == game.id || g.game == game.game).count(), 1, "{}", game.id);
        }
    }
}
