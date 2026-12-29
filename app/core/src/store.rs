//! What the app remembers between runs: the player's name and the games they're in.

use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

use crate::{lobby::Seat, OrSay, Result};

#[derive(Debug, Default, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Saved {
    pub name: String,
    pub seats: Vec<Seat>,
}

pub struct Store {
    file: PathBuf,
}

impl Store {
    pub fn new(data: &Path) -> Self {
        Self { file: data.join("frapelago.json") }
    }

    pub fn load(&self) -> Saved {
        std::fs::read(&self.file).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()
    }

    /// Written beside the old file and swapped in, so a crash can't lose someone's seat.
    pub fn save(&self, saved: &Saved) -> Result<()> {
        let message = "Couldn't save your settings. Is the disk full?";
        std::fs::create_dir_all(self.file.parent().unwrap()).or_say(message)?;
        let temporary = self.file.with_extension("new");
        std::fs::write(&temporary, serde_json::to_vec_pretty(saved).unwrap()).or_say(message)?;
        std::fs::rename(&temporary, &self.file).or_say(message)
    }

    pub fn seat(&self, code: &str) -> Result<Seat> {
        self.load().seats.into_iter().find(|s| s.code == code).or_say("You are not in that game any more.")
    }

    pub fn add(&self, name: &str, seat: &Seat) -> Result<()> {
        let mut saved = self.load();
        saved.name = name.into();
        saved.seats.retain(|s| s.code != seat.code);
        saved.seats.insert(0, seat.clone());
        self.save(&saved)
    }

    pub fn remove(&self, code: &str) -> Result<()> {
        let mut saved = self.load();
        saved.seats.retain(|s| s.code != code);
        self.save(&saved)
    }
}
