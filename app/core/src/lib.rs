//! Everything Frapelago does that isn't drawing a window: talking to the lobby, creating the shared game, and
//! getting a player's own game running.

pub mod archipelago;
mod connect;
pub mod emulators;
pub mod games;
pub mod lobby;
pub mod recipe;
pub mod steam;
pub mod playing;
pub mod store;

/// An error whose text can be shown to a player as it is. Details go to the log.
#[derive(Debug, Clone, serde::Serialize)]
pub struct Error(pub String);

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Error {}

pub type Result<T> = std::result::Result<T, Error>;

/// Turn any error into one a player can read, and log what really happened.
pub trait OrSay<T> {
    fn or_say(self, message: &str) -> Result<T>;
}

impl<T, E: std::fmt::Display> OrSay<T> for std::result::Result<T, E> {
    fn or_say(self, message: &str) -> Result<T> {
        self.map_err(|error| {
            eprintln!("{message} ({error})");
            Error(message.into())
        })
    }
}

impl<T> OrSay<T> for Option<T> {
    fn or_say(self, message: &str) -> Result<T> {
        self.ok_or_else(|| Error(message.into()))
    }
}
