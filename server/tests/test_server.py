"""Plays a whole session: lobby, invite, a real Archipelago game with a patch file, sleep and wake.

Needs ARCHIPELAGO_DIR (a checkout) and FRAPELAGO_TEST_GAME (a zip made by Archipelago's Generate.py for players
FreeFriend/APQuest, PcFriend/TUNIC and ConsoleFriend/Pokemon Emerald).
"""
import asyncio
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path

import pytest
import websockets
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).parents[1]))
from app import SERVER, Config, make_app  # noqa: E402

GAME = os.environ.get("FRAPELAGO_TEST_GAME")
PLAYERS = {"FreeFriend": "APQuest", "PcFriend": "TUNIC", "ConsoleFriend": "Pokemon Emerald"}


def config(tmp_path, **over):
    return Config(data=tmp_path, port_first=38400, port_last=38401, **over)


async def api(client, method, path, token="", status=200, **kw):
    r = await client.request(method, path, headers={"Authorization": f"Bearer {token}"}, **kw)
    assert r.status == status, await r.text()
    return await r.json()


async def lobby(client):
    made = await api(client, "POST", "/api/lobbies", status=201, json={"name": "FreeFriend"})
    base, tokens = f"/api/lobbies/{made['code']}", {"FreeFriend": made["token"]}
    for name in list(PLAYERS)[1:]:
        tokens[name] = (await api(client, "POST", base + "/join", status=201, json={"name": name}))["token"]
    for name, game in PLAYERS.items():
        await api(client, "PUT", base + "/me", tokens[name], json={"game": game, "options": {"x": 1}, "ready": True})
    return base, tokens


async def play(address, name, send=False):
    """Connect like a real game does. Returns the checks still open and how many items arrived."""
    async with websockets.connect(f"ws://{address}", max_size=None) as ws:
        await ws.send(json.dumps([{"cmd": "Connect", "password": None, "name": name, "game": PLAYERS[name],
                                   "uuid": name, "version": {"major": 0, "minor": 6, "build": 8, "class": "Version"},
                                   "items_handling": 7, "tags": []}]))
        missing, items = None, 0
        try:
            while True:
                for m in json.loads(await asyncio.wait_for(ws.recv(), 1.5)):
                    assert m["cmd"] != "ConnectionRefused", m
                    if m["cmd"] == "Connected":
                        missing = m["missing_locations"]
                        if send:
                            await ws.send(json.dumps([{"cmd": "LocationChecks", "locations": missing}]))
                    if m["cmd"] == "ReceivedItems":
                        items += len(m["items"])
        except asyncio.TimeoutError:
            return missing, items


async def test_lobby_rules(tmp_path):
    async with TestClient(TestServer(make_app(config(tmp_path)))) as c:
        base, tokens = await lobby(c)
        await api(c, "POST", base + "/join", status=409, json={"name": "pcfriend"})
        for bad in ("", "a" * 17, "<b>", "Archipelago", "{player}", 5, None):
            await api(c, "POST", base + "/join", status=400, json={"name": bad})
        host_view = await api(c, "GET", base, tokens["FreeFriend"])
        friend_view = await api(c, "GET", base, tokens["PcFriend"])
        assert all("options" in p for p in host_view["players"])
        assert not any("options" in p for p in friend_view["players"])
        await api(c, "GET", base, "wrong", status=401)
        await api(c, "POST", base + "/start", tokens["PcFriend"], status=403, data=b"")
        await api(c, "GET", base + "/connect", tokens["PcFriend"], status=409)
        await api(c, "DELETE", base + "/me?name=FreeFriend", tokens["PcFriend"], status=403)
        page = await c.get("/j/" + base.rsplit("/", 1)[1].lower())
        assert "FreeFriend invited you" in await page.text()
        assert (await c.get("/j/NOPE")).status == 404
        front = await (await c.get("/")).text()
        assert "almost ready" in front, "nothing to download yet"
        for file in re.findall(r'(?:href|src)="(/site/[^"]+)', front):
            assert (await c.get(file)).status == 200, file
        await api(c, "DELETE", base + "/me?name=PcFriend", tokens["FreeFriend"])
        await api(c, "GET", base, tokens["PcFriend"], status=401)
        await api(c, "DELETE", base + "/me", tokens["FreeFriend"])
        await api(c, "GET", base, tokens["ConsoleFriend"], status=404)


async def test_bad_uploads_leave_the_lobby_open(tmp_path):
    def packed(files):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
        return out.getvalue()

    async with TestClient(TestServer(make_app(config(tmp_path)))) as c:
        base, tokens = await lobby(c)
        for bad in (b"junk", packed({"a.txt": b""}), packed({"a.archipelago": b"\x03junk"})):
            await api(c, "POST", base + "/start", tokens["FreeFriend"], status=400, data=bad)
        assert (await api(c, "GET", base, tokens["FreeFriend"]))["state"] == "open"


async def test_create_limit(tmp_path):
    async with TestClient(TestServer(make_app(config(tmp_path, creates_per_hour=1)))) as c:
        await api(c, "POST", "/api/lobbies", status=201, json={"name": "a"})
        await api(c, "POST", "/api/lobbies", status=429, json={"name": "a"})


async def test_old_lobbies_are_deleted(tmp_path):
    app = make_app(config(tmp_path))
    async with TestClient(TestServer(app)) as c:
        base, tokens = await lobby(c)
        await app[SERVER].clean()
        await api(c, "GET", base, tokens["FreeFriend"])
        app[SERVER].db.execute("UPDATE lobby SET used = 0")
        await app[SERVER].clean()
        await api(c, "GET", base, tokens["FreeFriend"], status=404)


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_whole_game(tmp_path):
    app = make_app(config(tmp_path))
    async with TestClient(TestServer(app)) as c:
        base, tokens = await lobby(c)
        started = await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())
        await api(c, "POST", base + "/join", status=409, json={"name": "Late"})
        await api(c, "POST", base + "/start", tokens["FreeFriend"], status=409, data=b"")

        assert (await api(c, "GET", base, tokens["ConsoleFriend"]))["has_patch"]
        patch = await c.get(base + "/patch", headers={"Authorization": f"Bearer {tokens['ConsoleFriend']}"})
        assert patch.headers["X-Patch-Suffix"] == ".apemerald" and len(await patch.read()) > 1000
        await api(c, "GET", base + "/patch", tokens["PcFriend"], status=404)
        assert not [f for f in tmp_path.rglob("*") if "spoiler" in f.name.lower()]

        where = await api(c, "GET", base + "/connect", tokens["PcFriend"])
        assert where == {"address": started["address"], "name": "PcFriend", "game": "TUNIC"}
        missing, _ = await play(where["address"], "PcFriend", send=True)
        assert len(missing) > 100
        _, before = await play(where["address"], "FreeFriend")
        assert before > 0

        # The game goes to sleep, then the next person to connect wakes it with everything still there.
        code = base.rsplit("/", 1)[1]
        await app[SERVER].stop(code)
        where = await api(c, "GET", base + "/connect", tokens["FreeFriend"])
        missing, _ = await play(where["address"], "PcFriend")
        _, after = await play(where["address"], "FreeFriend")
        assert missing == [] and after == before


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_quiet_game_sleeps(tmp_path):
    app = make_app(config(tmp_path, idle_seconds=2))
    async with TestClient(TestServer(app)) as c:
        base, tokens = await lobby(c)
        await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())
        process, _ = app[SERVER].games[base.rsplit("/", 1)[1]]
        await asyncio.wait_for(process.wait(), 20)
        await api(c, "GET", base + "/connect", tokens["PcFriend"])
