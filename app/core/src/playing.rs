//! Which games were opened from here and may still be running, so that each is put back once, and at the right moment.

use std::{collections::BTreeMap, sync::Mutex};

static OPEN: Mutex<BTreeMap<String, u64>> = Mutex::new(BTreeMap::new());

fn open() -> std::sync::MutexGuard<'static, BTreeMap<String, u64>> {
    OPEN.lock().unwrap_or_else(|broken| broken.into_inner())
}

/// This game is being opened. Whoever was still waiting to put it back leaves that to this turn.
pub fn begin(game: &str) -> u64 {
    let mut open = open();
    let turn = open.get(game).unwrap_or(&0) + 1;
    open.insert(game.into(), turn);
    turn
}

/// The game closed: put it back, unless it was opened again since.
pub fn finish(game: &str, turn: u64, put_back: impl FnOnce()) {
    let mut open = open();
    if open.get(game) == Some(&turn) {
        put_back();
        open.remove(game);
    }
}

/// Whether this game still has to be put back.
pub fn is(game: &str) -> bool {
    open().contains_key(game)
}

/// Whether any game still has to be put back, so this app has to stay for a while.
pub fn any() -> bool {
    !open().is_empty()
}

#[cfg(test)]
mod tests {
    #[test]
    fn only_the_last_turn_puts_a_game_back() {
        let (first, second) = (super::begin("test"), super::begin("test"));
        super::finish("test", first, || panic!("it was opened again"));
        assert!(super::is("test") && super::any());
        let mut done = false;
        super::finish("test", second, || done = true);
        assert!(done && !super::is("test"));
    }
}
