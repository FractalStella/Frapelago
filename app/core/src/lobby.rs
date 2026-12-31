//! Client for the lobby server. The API is described in `server/README.md`.

use std::time::Duration;

use reqwest::{Client, Method, RequestBuilder};
use serde::{de::DeserializeOwned, Deserialize, Serialize};
use serde_json::{json, Value};

use crate::{Error, OrSay, Result};

const OFFLINE: &str = "Can't reach the Frapelago server. Check your internet connection and try again.";

/// One player's seat in one lobby. The token is what proves it's them.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Seat {
    pub code: String,
    pub token: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Lobby {
    pub code: String,
    pub state: String,
    pub you: String,
    pub players: Vec<Player>,
    pub has_patch: bool,
    /// How many things were found so far, and the last few of them.
    #[serde(default)]
    pub finds: u64,
    #[serde(default)]
    pub found: Vec<Find>,
    /// What our own game told the shared one, when it wasn't let in just now.
    #[serde(default)]
    pub refused: Option<Refused>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Find {
    pub who: String,
    pub item: String,
    pub to: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Refused {
    pub name: String,
    /// `name`, `game`, `version` or `other`.
    pub why: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Player {
    pub name: String,
    pub game: Option<String>,
    pub ready: bool,
    pub host: bool,
    /// Their game is connected right now.
    #[serde(default)]
    pub here: bool,
    /// They finished their game.
    #[serde(default)]
    pub won: bool,
    /// Only the host is told these.
    #[serde(default)]
    pub options: Value,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Connection {
    pub address: String,
    pub name: String,
    pub game: String,
}

/// A player's own changes to a console game.
pub struct Patch {
    /// Its file type, such as `.apgbpq`.
    pub suffix: String,
    pub bytes: Vec<u8>,
}

#[derive(Clone)]
pub struct Server {
    base: String,
    http: Client,
}

impl Server {
    pub fn new(base: &str) -> Self {
        let mut about = reqwest::header::HeaderMap::new();
        about.insert("X-Frapelago-Version", reqwest::header::HeaderValue::from_static(env!("CARGO_PKG_VERSION"))); // so it can tell us when we're too old
        let http = Client::builder().default_headers(about).connect_timeout(Duration::from_secs(10)).timeout(Duration::from_secs(60)).build().expect("TLS is built in");
        Self { base: base.trim_end_matches('/').into(), http }
    }

    /// Where to get the newest version of this app.
    pub fn home(&self) -> String {
        format!("{}/", self.base)
    }

    pub fn invite(&self, code: &str) -> String {
        format!("{}/j/{code}", self.base)
    }

    fn call(&self, method: Method, seat: &Seat, path: &str) -> RequestBuilder {
        self.http.request(method, format!("{}/api/lobbies/{}{path}", self.base, seat.code)).bearer_auth(&seat.token)
    }

    pub async fn create(&self, name: &str) -> Result<Seat> {
        read(self.http.post(format!("{}/api/lobbies", self.base)).json(&json!({ "name": name }))).await
    }

    pub async fn join(&self, code: &str, name: &str) -> Result<Seat> {
        let code = clean_code(code)?;
        read(self.http.post(format!("{}/api/lobbies/{code}/join", self.base)).json(&json!({ "name": name }))).await
    }

    pub async fn show(&self, seat: &Seat) -> Result<Lobby> {
        read(self.call(Method::GET, seat, "")).await
    }

    pub async fn choose(&self, seat: &Seat, game: &str, options: &Value, ready: bool) -> Result<Lobby> {
        read(self.call(Method::PUT, seat, "/me").json(&json!({ "game": game, "options": options, "ready": ready }))).await
    }

    pub async fn leave(&self, seat: &Seat) -> Result<()> {
        read::<Value>(self.call(Method::DELETE, seat, "/me")).await.map(drop)
    }

    /// The host can take out someone who isn't coming back.
    pub async fn remove(&self, seat: &Seat, name: &str) -> Result<()> {
        read::<Value>(self.call(Method::DELETE, seat, "/me").query(&[("name", name)])).await.map(drop)
    }

    pub async fn start(&self, seat: &Seat, game: Vec<u8>) -> Result<()> {
        read::<Value>(self.call(Method::POST, seat, "/start").timeout(Duration::from_secs(600)).body(game)).await.map(drop)
    }

    pub async fn connect(&self, seat: &Seat) -> Result<Connection> {
        read(self.call(Method::GET, seat, "/connect")).await
    }

    pub async fn patch(&self, seat: &Seat) -> Result<Patch> {
        const MISSING: &str = "Couldn't get your game from the server. Please try again.";
        let response = self.call(Method::GET, seat, "/patch").send().await.or_say(OFFLINE)?.error_for_status().or_say(MISSING)?;
        let suffix = response.headers().get("X-Patch-Suffix").and_then(|s| s.to_str().ok()).unwrap_or("").to_string();
        if !suffix.strip_prefix('.').is_some_and(|s| !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric())) {
            return Err(Error(MISSING.into()));
        }
        Ok(Patch { suffix, bytes: response.bytes().await.or_say(OFFLINE)?.to_vec() })
    }
}

/// Whether there's a newer version of this app than the one that's running.
pub async fn newer(page: &str) -> bool {
    let Ok(http) = Client::builder().redirect(reqwest::redirect::Policy::none()).timeout(Duration::from_secs(10)).build() else { return false };
    let Ok(answer) = http.get(page).send().await else { return false };
    // GitHub sends us on to the newest one: .../releases/tag/v1.2.3
    let newest = answer.headers().get("Location").and_then(|l| l.to_str().ok()).and_then(|l| l.rsplit_once("/tag/v")).map(|(_, v)| v.to_string());
    newest.is_some_and(|v| version(&v) > version(env!("CARGO_PKG_VERSION")))
}

fn version(text: &str) -> Vec<u32> {
    text.split('.').map_while(|n| n.parse().ok()).collect()
}

/// Accepts a code, an invite link or a frapelago:// link, however it was pasted.
pub fn clean_code(text: &str) -> Result<String> {
    let code = text.trim().trim_end_matches('/').rsplit('/').next().unwrap_or("").to_uppercase();
    if code.is_empty() || !code.chars().all(|c| c.is_ascii_alphanumeric()) {
        return Err(Error("That invite doesn't look right. Paste the whole link your friend sent.".into()));
    }
    Ok(code)
}

async fn read<T: DeserializeOwned>(request: RequestBuilder) -> Result<T> {
    let response = request.send().await.or_say(OFFLINE)?;
    let ok = response.status().is_success();
    let body: Value = response.json().await.or_say(OFFLINE)?;
    if !ok {
        return Err(Error(body["error"].as_str().unwrap_or("Something went wrong on the server.").into()));
    }
    serde_json::from_value(body).or_say("Frapelago is out of date. Please get the newest version.")
}

#[cfg(test)]
mod tests {
    use super::{clean_code, version};

    #[test]
    fn newer_versions_are_larger() {
        assert!(version("0.10.0") > version("0.9.3") && version("1.0.0") > version("0.99.9") && version("nonsense") < version("0.1.0"));
    }

    #[test]
    fn invites_are_read_however_they_are_pasted() {
        for text in ["abcd2345", " ABCD2345\n", "https://x.y/j/ABCD2345", "frapelago://join/ABCD2345/"] {
            assert_eq!(clean_code(text).unwrap(), "ABCD2345");
        }
        for text in ["", "hello there", "https://x.y/j/AB?CD"] {
            assert!(clean_code(text).is_err());
        }
    }
}
