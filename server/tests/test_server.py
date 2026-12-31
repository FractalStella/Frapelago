"""Plays a whole session: lobby, invite, a real Archipelago game with a patch file, sleep and wake.

Needs ARCHIPELAGO_DIR (a checkout) and FRAPELAGO_TEST_GAME (a zip made by Archipelago's Generate.py for players
FreeFriend/APQuest, PcFriend/TUNIC and ConsoleFriend/Pokemon Emerald).
"""
import asyncio
import io
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

import pytest
import websockets
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).parents[1]))
from app import SERVER, Config, Log, household, look_after, make_app, unpack, whose  # noqa: E402

GAME = os.environ.get("FRAPELAGO_TEST_GAME")
PLAYERS = {"FreeFriend": "APQuest", "PcFriend": "TUNIC", "ConsoleFriend": "Pokemon Emerald"}


def config(tmp_path, **over):
    return Config(**{"data": tmp_path, "port_first": 38400, "port_last": 38401, **over})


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


async def play(address, name, send=False, tls=None):
    """Connect like a real game does. Returns the checks still open and how many items arrived."""
    async with websockets.connect(f"{'wss' if tls else 'ws'}://{address}", max_size=None, ssl=tls) as ws:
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


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_nobody_is_left_out(tmp_path):
    """Making a game takes minutes. Someone who joins in that time isn't in it, so it can't start like that."""
    async with TestClient(TestServer(make_app(config(tmp_path)))) as c:
        base, tokens = await lobby(c)
        await api(c, "POST", base + "/join", status=201, json={"name": "Late"})
        await api(c, "POST", base + "/start", tokens["FreeFriend"], status=409, data=Path(GAME).read_bytes())
        await api(c, "DELETE", base + "/me?name=Late", tokens["FreeFriend"])
        await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())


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

        # Everyone sees who is playing and what gets found, and someone with the wrong name is told.
        async with websockets.connect(f"ws://{where['address']}", max_size=None) as ws:
            hello = {"cmd": "Connect", "password": None, "uuid": "x", "version": {"major": 0, "minor": 6, "build": 8, "class": "Version"}, "items_handling": 7, "tags": []}
            await ws.send(json.dumps([{**hello, "name": "Pc Freind", "game": "TUNIC"}]))
            await asyncio.sleep(1)
            seen = await api(c, "GET", base, tokens["PcFriend"])
            assert seen["refused"] == {"name": "Pc Freind", "why": "name"} and not any(p["here"] for p in seen["players"])
            await ws.send(json.dumps([{**hello, "name": "PcFriend", "game": "TUNIC"}]))
            await asyncio.sleep(1)
            seen = await api(c, "GET", base, tokens["PcFriend"])
            assert "refused" not in seen and [p["name"] for p in seen["players"] if p["here"]] == ["PcFriend"]
            assert seen["finds"] > 50 and seen["found"][-1]["who"] == "PcFriend"
        await asyncio.sleep(1)
        assert not any(p["here"] for p in (await api(c, "GET", base, tokens["PcFriend"]))["players"])

        # The game goes to sleep, then the next person to connect wakes it with everything still there.
        code = base.rsplit("/", 1)[1]
        await app[SERVER].stop(code)
        where = await api(c, "GET", base + "/connect", tokens["FreeFriend"])
        missing, _ = await play(where["address"], "PcFriend")
        _, after = await play(where["address"], "FreeFriend")
        assert missing == [] and after == before


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_port_in_use(tmp_path):
    """Another program on this computer can have one of our ports, and then a game takes the next."""
    with socket.create_server(("127.0.0.1", 38400 + 1000)):
        async with TestClient(TestServer(make_app(config(tmp_path)))) as c:
            base, tokens = await lobby(c)
            made = await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())
            assert made["address"].endswith(":38401")


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_quiet_game_sleeps(tmp_path):
    app = make_app(config(tmp_path, idle_seconds=2))
    async with TestClient(TestServer(app)) as c:
        base, tokens = await lobby(c)
        await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())
        process, _, watching = app[SERVER].games[base.rsplit("/", 1)[1]]
        await asyncio.wait_for(watching, 20)
        assert process.returncode is not None and not app[SERVER].games  # its port is free for someone else
        await api(c, "GET", base + "/connect", tokens["PcFriend"])


@pytest.mark.skipif(not GAME or not shutil.which("caddy"), reason="FRAPELAGO_TEST_GAME not set, or no Caddy")
async def test_secure_connections(tmp_path):
    """Browser games on a secure page connect securely, to the same port as everyone else."""
    app = make_app(config(tmp_path, tls="localhost:38443"))
    async with TestClient(TestServer(app)) as c:
        (tmp_path / "Caddyfile").write_text(f"""{{
            admin off
            skip_install_trust
            http_port 38480
            https_port 38443
            storage file_system {tmp_path / "caddy"}
        }}
        localhost {{
            tls internal
            reverse_proxy 127.0.0.1:{c.port}
        }}""")
        caddy = subprocess.Popen(["caddy", "run", "--config", tmp_path / "Caddyfile", "--adapter", "caddyfile"])
        try:
            base, tokens = await lobby(c)
            where = await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())
            root = tmp_path / "caddy/pki/authorities/local/root.crt"
            for _ in range(100):
                if root.exists() and list((tmp_path / "caddy/certificates").rglob("*.crt")):
                    break
                await asyncio.sleep(0.1)
            missing, _ = await play(where["address"], "PcFriend", tls=ssl.create_default_context(cafile=root), send=True)
            _, items = await play(where["address"], "FreeFriend")
            assert len(missing) > 100 and items > 0
            other = ssl.create_default_context(cafile=root)
            other.check_hostname = False
            with pytest.raises((OSError, websockets.InvalidHandshake)):  # another site of that web server isn't reached this way
                await websockets.connect(f"wss://{where['address']}", ssl=other, server_hostname="other.example")
            async with websockets.connect(f"wss://{where['address']}", ssl=ssl.create_default_context(cafile=root)) as ws:
                await ws.recv()
                with pytest.raises(websockets.ConnectionClosed):
                    await ws.send("x" * (5 << 20))
                    for _ in range(100):
                        await ws.recv()
        finally:
            caddy.terminate()
            caddy.wait()


async def test_large_settings_arrive_in_pieces(tmp_path):
    async with TestClient(TestServer(make_app(config(tmp_path)))) as c:
        base, tokens = await lobby(c)

        async def pieces():
            text = json.dumps({"game": "TUNIC", "options": {"x": "y" * 100_000}, "ready": True}).encode()
            for at in range(0, len(text), 9000):
                yield text[at:at + 9000]
                await asyncio.sleep(0.01)
        await api(c, "PUT", base + "/me", tokens["PcFriend"], data=pieces())


async def test_old_launchers_are_told(tmp_path):
    async with TestClient(TestServer(make_app(config(tmp_path, min_version="0.2.0")))) as c:
        for told, status in ({}, 426), ({"X-Frapelago-Version": "0.1.9"}, 426), ({"X-Frapelago-Version": "0.10.0"}, 201):
            assert (await c.post("/api/lobbies", json={"name": "a"}, headers=told)).status == status
        assert (await c.get("/")).status == 200


def test_one_home_counts_once():
    assert household("2001:db8:1:2::1") == household("2001:db8:1:2:ffff::9") != household("2001:db8:1:3::1")
    assert household("192.0.2.1") == "192.0.2.1"


def test_bombs_are_refused(tmp_path):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.archipelago", b"\x03" + zlib.compress(bytes(600 << 20), 9))
    with pytest.raises(ValueError):
        unpack(out, tmp_path / "room", {"a"})
    assert not (tmp_path / "room").exists()


def test_damaged_saves_come_back(tmp_path):
    save = tmp_path / "game.apsave"
    look_after(save)
    assert not list(tmp_path.iterdir())
    save.write_bytes(good := zlib.compress(os.urandom(200_000)))
    look_after(save)
    for bad in (good[:1000], b"", b"junk"):
        save.write_bytes(bad)
        look_after(save)
        assert save.read_bytes() == good


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_games_come_back_after_a_restart(tmp_path):
    settings = config(tmp_path, port_last=38402)
    app = make_app(settings)
    async with TestClient(TestServer(app)) as c:
        rooms = [await lobby(c) for _ in range(3)]
        made = await asyncio.gather(*(api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes()) for base, tokens in rooms))
        assert len({m["address"] for m in made}) == 3, "each has its own port, also when they start together"
        await play(made[1]["address"], "PcFriend", send=True)
        _, before = await play(made[1]["address"], "FreeFriend")
        await app[SERVER].stop(rooms[2][0].rsplit("/", 1)[1])
    app = make_app(settings)
    async with TestClient(TestServer(app)) as c:
        for _ in range(200):
            if len(app[SERVER].logs) == 2:
                break
            await asyncio.sleep(0.1)
        assert len(app[SERVER].games) == 2, "the sleeping one stays asleep"
        assert await play(made[1]["address"], "FreeFriend") == (await play(made[1]["address"], "FreeFriend"))
        assert (await play(made[1]["address"], "FreeFriend"))[1] == before


@pytest.mark.skipif(not GAME, reason="FRAPELAGO_TEST_GAME not set")
async def test_strangers_cant_fill_the_disk(tmp_path):
    async with TestClient(TestServer(make_app(config(tmp_path)))) as c:
        base, tokens = await lobby(c)
        where = await api(c, "POST", base + "/start", tokens["FreeFriend"], data=Path(GAME).read_bytes())
        async with websockets.connect(f"ws://{where['address']}") as ws:
            for _ in range(100):
                await ws.send(json.dumps([{"cmd": "Connect", "password": None, "name": "x", "game": "y" * 900_000, "uuid": "", "tags": [],
                                           "version": {"major": 0, "minor": 6, "build": 8, "class": "Version"}, "items_handling": 7}]))
            await asyncio.sleep(2)
        assert sum(f.stat().st_size for f in tmp_path.rglob("server.log")) < 1_000_000
        assert (await play(where["address"], "PcFriend"))[0]


def test_reading_what_happens(tmp_path):
    log = Log(tmp_path / "log", {"mika": "Doom", "ann_b": "Megabonk"})
    write = lambda *lines: (tmp_path / "log").open("a").write("".join(f"[2026-01-01 00:00:00] {l}\n" for l in lines))
    write("Notice (all): Mika (Team #1) playing Doom has joined. Client(0.6.8), [].",
          "Notice (all): Mika (Team #1) tracking Doom has joined. Client(0.6.8), ['Tracker'].",
          "Notice (all): star (Ann B) (Team #1) playing Megabonk has joined. Client(0.6.8), [].",
          "Notice (all): Ann B: Mika (Team #1) has left the game. haha",
          "(Team #1) Mika sent Key to Success to star (Ann B) (Shop (upstairs))")
    log.read()
    assert log.playing["mika"] == 1 and log.playing["ann_b"] == 1 and log.finds == 1
    assert log.found[0] == {"who": "mika", "item": "Key to Success", "to": "ann_b"}
    write("Notice (all): Mika (Team #1) has left the game. Client(0.6.8), [].",
          "Notice (all): Ann B (Team #1) has completed their goal.",
          "A client connection was refused due to: {'InvalidSlot'}, the sent connect information was {'cmd': 'Connect', 'name': 'mikka', 'game': 'Doom'}.",
          "A client connection was refused due to: {'x'}, the sent connect information was {broken.")
    log.read()
    assert not log.playing["mika"] and log.won == {"ann_b"}
    assert json.loads(log.refused["mika"][1]) == {"name": "mikka", "why": "name"}
    write("Notice (all): Mika (Team #1) playing Doom has joined. Client(0.6.8), [].")
    assert "mika" not in log.read().refused


def test_every_way_of_naming_a_players_file():
    def zipped(files):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
        return out.getvalue()

    mod = zipped({"archipelago.json": json.dumps({"player_name": "Two Fish"})})
    names = {"AP_1_P1_Fish.apx": "fish", "AP-1-P2-Two_Fish_0.6.8.zip": "two_fish", "AP-1-P1-Fish-30Dec2026-020938-0.6.8.zip": "fish",
             "AP-1-P2-Two_Fish.zip": "two_fish", "Fish_ccs_ap_config.zip": "fish", "Fisherman_ccs_ap_config.zip": None, "readme.txt": None}
    with zipfile.ZipFile(io.BytesIO(zipped({n: mod if n == "AP-1-P2-Two_Fish.zip" else b"x" for n in names}))) as archive:
        assert {n: whose(n, archive, {"fish", "two_fish"}) for n in names} == names
