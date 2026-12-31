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
once, open TCP ports 38300-38349, and give the lobby a site in Caddy: `reverse_proxy 127.0.0.1:8788`.

A game's port takes plain `ws://` and secure `wss://` connections, because games on an HTTPS page can only make secure
ones. The secure ones are passed to Caddy (`FRAPELAGO_TLS`), which has the certificate and hands them back to the lobby,
so they need no setting up. `FRAPELAGO_GAME_HOST` has to be the lobby's own address for that.

## Tests

```
pip install -r requirements.txt pytest pytest-asyncio websockets
ARCHIPELAGO_DIR=... FRAPELAGO_TEST_GAME=... python -m pytest
```

Without those two settings the tests that play a real game are skipped. `.github/workflows/server.yml` shows how to make both.
