//! What Frapelago knows about each game. One small file per game in `app/games`.

use serde::{Deserialize, Serialize};

use crate::{OrSay, Result};

const FILES: &[&str] = &[include_str!("../../games/apquest.json")];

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

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Play {
    /// The Archipelago launcher entry that starts this game and accepts a connection link.
    pub component: String,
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
            assert_eq!(games.iter().filter(|g| g.id == game.id || g.game == game.game).count(), 1, "{}", game.id);
        }
    }
}
