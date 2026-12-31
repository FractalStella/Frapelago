# Frapelago server

Runs invite lobbies, and the Archipelago games they turn into.

1. The host's app makes a lobby and gets an invite link, `/j/CODE`.
2. Friends open it, pick a name, a game and settings, and press ready.
3. The host's app creates the shared game on the host's PC and uploads Archipelago's output zip.
4. The server runs the game and tells each player's app where to connect.

Community add-ons never run here, only the finished game file. A game nobody plays for 2 hours goes to sleep; asking
where to connect wakes it with its progress intact. Lobbies unused for 60 days are deleted with their saves.

`/` is the download page. An invite link shows the same download, then a button that opens the app in that lobby.

## API

`create` and `join` answer with a `token`. Every other call needs it as `Authorization: Bearer <token>`.
Errors are `{"error": "message a player can read"}`.

| Call | Does |
| --- | --- |
| `POST /api/lobbies` `{"name"}` | New lobby, the caller is the host. Answers `code` and `token` |
| `POST /api/lobbies/CODE/join` `{"name"}` | Join as a player |
| `GET /api/lobbies/CODE` | State and players. The host also sees everyone's `options`. Once started, players have `here` (connected now) and `won`, and there are `finds` (how many), `found` (the last five) and `refused` (your game knocked in the last two minutes and was turned away, with the wrong `name`, `game` or `version`) |
| `PUT /api/lobbies/CODE/me` `{"game", "options", "ready"}` | Pick a game |
| `DELETE /api/lobbies/CODE/me` | Leave (the host leaving closes the lobby). The host can remove someone with `?name=` |
| `POST /api/lobbies/CODE/start` | Host only: the body is Archipelago's output zip |
| `GET /api/lobbies/CODE/connect` | Address to connect to, waking the game if needed |
| `GET /api/lobbies/CODE/patch` | The caller's patch file, for games that have one. Its type is in `X-Patch-Suffix` |

## Putting it live

Copy `deploy.env.example` to `deploy.env`, fill it in, and run `./deploy.sh`. On the server, copy `.env.example` to `.env`
once, open TCP ports 28300-28349, and give the lobby a site in Caddy: `reverse_proxy 127.0.0.1:8788`.

A game's port takes plain `ws://` and secure `wss://` connections, because games on an HTTPS page can only make secure
ones. The secure ones are passed to Caddy (`FRAPELAGO_TLS`), which has the certificate and hands them back to the lobby,
so they need no setting up. `FRAPELAGO_GAME_HOST` has to be the lobby's own address for that.

The first time, in this order:

1. Look at what the machine has to spare: `free -m`, `df -h`, `nproc`. A game takes 80 to 300 MB. Set `FRAPELAGO_MEMORY` and
   `FRAPELAGO_CPUS` in `.env` so that whatever else runs there keeps enough.
2. Point the domain at the machine, add the site to Caddy, and open the ports.
3. If another site of that Caddy only lets certain addresses in, set `strict_sni_host on` there: secure game connections
   reach Caddy from this machine.
4. Run `./deploy.sh`. `https://DOMAIN/health` should say `"ok": true`.
5. Play APQuest through it from two computers.
6. Merge, then push a tag like `v0.1.0`. The App workflow tests that version and publishes its installers.
7. Set `FRAPELAGO_DOWNLOAD_URL` in `.env` and run `./deploy.sh` again. The page offers the download from then on.

Running `./deploy.sh` later restarts the games that are running. They save, come back by themselves, and players' games
connect again. Each game keeps a spare of its save. For a copy elsewhere, keep `data/`, with the database copied by
`sqlite3 data/frapelago.db ".backup copy.db"`.

An update that old launchers can't work with needs `FRAPELAGO_MIN_VERSION`. Those then ask their player to get the new one.
Launchers also look for a newer release by themselves and offer it on their first screen.

## Tests

```
pip install -r requirements.txt pytest pytest-asyncio websockets
ARCHIPELAGO_DIR=... FRAPELAGO_TEST_GAME=... python -m pytest
```

Without those two settings the tests that play a real game are skipped. `.github/workflows/server.yml` shows how to make both.
