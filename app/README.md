# Frapelago app

- `core/`: everything that isn't a window. Lobby client, creating the shared game, add-ons, starting games.
- `src-tauri/`: the window. Each command in `main.rs` is one thing a player can do.
- `ui/`: the screens, plain HTML, CSS and JavaScript with no build step.
- `games/`: one file per supported game, listed in `core/src/games.rs`.
- `hooks/`: scripts that open games whose own launcher would ask the player questions.
- `mods/`: our own small mods for Steam games. They connect by themselves, and switch the mod off again after opening.
- `survey/`: how the list of games is made. `recipes.py` says what each game needs, `list.py` turns that into
  `games/list.json`, and `tried.json` remembers which of those already passed on Linux and Windows.
  For games that ask where to connect, `boxes.py` says where a mod remembers that, so it's filled in, and `where.txt` says where the
  game asks. `leads.txt` lists the games that get to the right place whatever is typed.
- `runtime/`: a private Python and Archipelago, made by `tools/bundle.sh` and shipped in the installer.

## Running it

```
tools/bundle.sh                                                   # once
FRAPELAGO_RUNTIME=$PWD/runtime cargo run -p frapelago --features custom-protocol
```

It talks to `http://localhost:8788` (see `../server`) unless `FRAPELAGO_SERVER` says otherwise, when running or building.

## Tests

`cargo test -p frapelago-core`. With `FRAPELAGO_RUNTIME` and `FRAPELAGO_SERVER` set, two players go from nothing to a
created game. With `FRAPELAGO_TEST_PLAY=1` too, the real APQuest window opens and has to join.

The Recipes workflow sets up every game that changed since it last passed, with the real downloads and a pretend copy
of the game. That shows a mod arrives, not that the game likes it. The Survey workflow prints what is inside the
downloads that `links.json` and `ask.json` name.
