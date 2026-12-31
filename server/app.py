"""Frapelago server: invite lobbies, and the Archipelago games they turn into.

A lobby is where friends gather and pick games. The host's app then creates the shared game on the host's PC and
uploads it to /start, and this server runs it. Community add-ons never run here: only the finished game file does,
and Archipelago reads that with a restricted loader.
"""
from __future__ import annotations

import ast
import asyncio
import collections
import hashlib
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import socket
import sqlite3
import ssl
import string
import sys
import tempfile
import time
import zipfile
import zlib
from pathlib import Path
from typing import IO

from aiohttp import ClientError, ClientSession, WSMsgType, web

try:
    import resource
except ImportError:  # Windows, where this only runs for tests
    resource = None

log = logging.getLogger("frapelago")

CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O, 1/I/L: codes get read out loud
NAME_RE = re.compile(r"\w(?:[\w -]{0,14}[\w-])?")  # Archipelago allows 16 characters
PATCH_RE = re.compile(r"[_-]P\d+[_-](.+)\.[A-Za-z0-9]+$")
MAX_UPLOAD = 64 * 1024 * 1024
MAX_UNPACKED = 128 * 1024 * 1024
MAX_OPTIONS = 256 * 1024  # a few games come with a list of every place in them
INSIDE = 1000  # Archipelago listens this much above the port friends connect to


def env_int(name: str, default: int) -> int:
    return int(os.environ.get(name) or default)


class Config:
    def __init__(self, **over):
        self.data = Path(os.environ.get("FRAPELAGO_DATA", "data"))
        self.archipelago = Path(os.environ.get("ARCHIPELAGO_DIR", "archipelago"))
        self.game_host = os.environ.get("FRAPELAGO_GAME_HOST", "localhost")
        self.download_url = os.environ.get("FRAPELAGO_DOWNLOAD_URL", "")  # empty until there is something to download
        # Below 32768, because Linux hands out the ones from there to any program that calls somewhere.
        self.port_first = env_int("FRAPELAGO_PORT_FIRST", 28300)
        self.port_last = env_int("FRAPELAGO_PORT_LAST", 28349)
        self.tls = os.environ.get("FRAPELAGO_TLS", "")  # the web server that holds our certificate, as host:port
        self.idle_seconds = env_int("FRAPELAGO_IDLE_SECONDS", 2 * 3600)  # a quiet game sleeps, its save stays
        self.keep_days = env_int("FRAPELAGO_KEEP_DAYS", 60)  # unused lobbies and their saves are deleted after this
        self.max_lobbies = env_int("FRAPELAGO_MAX_LOBBIES", 1000)
        self.max_players = env_int("FRAPELAGO_MAX_PLAYERS", 30)
        self.min_free_mb = env_int("FRAPELAGO_MIN_FREE_MB", 1024)  # no new games when the disk is fuller than this
        self.games_each = env_int("FRAPELAGO_GAMES_EACH", 8)  # running at once for one household
        self.min_version = os.environ.get("FRAPELAGO_MIN_VERSION", "")  # older launchers are asked to update
        self.game_memory_mb = env_int("FRAPELAGO_GAME_MEMORY_MB", 1024)
        self.creates_per_hour = env_int("FRAPELAGO_CREATES_PER_HOUR", 20)
        self.starts_per_hour = env_int("FRAPELAGO_STARTS_PER_HOUR", 30)
        self.connects_per_hour = env_int("FRAPELAGO_CONNECTS_PER_HOUR", 2000)
        self.joins_per_hour = env_int("FRAPELAGO_JOINS_PER_HOUR", 200)
        self.__dict__.update(over)


SCHEMA = """
CREATE TABLE IF NOT EXISTS lobby (
    code TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'open', port INTEGER, used REAL NOT NULL,
    awake INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS player (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL REFERENCES lobby(code) ON DELETE CASCADE,
    name TEXT NOT NULL, slug TEXT NOT NULL, token TEXT NOT NULL UNIQUE, host INTEGER NOT NULL,
    game TEXT, options TEXT NOT NULL DEFAULT '{}', ready INTEGER NOT NULL DEFAULT 0,
    won INTEGER NOT NULL DEFAULT 0, UNIQUE (code, slug));
"""


def fail(status: type[web.HTTPException], message: str) -> web.HTTPException:
    return status(text=json.dumps({"error": message}), content_type="application/json")


def slug(name: str) -> str:
    return name.replace(" ", "_").casefold()


def is_free(port: int) -> bool:
    """Whether a game can have this port. Any other program, even one that is only calling somewhere, may be on it."""
    for host, at in ("0.0.0.0", port), ("127.0.0.1", port + INSIDE):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # one that only just closed is fine
            try:
                s.bind((host, at))
            except OSError:
                return False
    return True


def version(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d{1,6}", text)[:3])


def household(caller: str) -> str:
    """One home has a single older address, but countless new ones that start the same."""
    try:
        address = ipaddress.ip_address(caller)
    except ValueError:
        return caller
    return str(ipaddress.ip_network((address, 64), strict=False)) if address.version == 6 else caller


def asked_for(hello: bytes) -> str | None:
    """The name a secure connection asks for in its first message."""
    names: list[str | None] = []
    came = ssl.MemoryBIO()
    came.write(hello)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.sni_callback = lambda _, name, __: names.append(name)
    try:
        context.wrap_bio(came, ssl.MemoryBIO(), server_side=True).do_handshake()
    except ssl.SSLError:
        pass
    return names[0] if names else None


def whole(file: IO[bytes], most: int) -> bool:
    """Whether packed data is all there, and doesn't unpack to more than `most`."""
    inflate, size = zlib.decompressobj(), 0
    try:
        while not inflate.eof and (part := inflate.unconsumed_tail or file.read(1 << 16)):
            size += len(inflate.decompress(part, 1 << 20))
            if size > most:
                return False
    except zlib.error:
        return False
    return inflate.eof


def look_after(save: Path) -> None:
    """Before a game wakes up: keep a copy of a good save, and put that back over a damaged one."""
    spare, half = save.with_suffix(".good"), save.with_suffix(".half")
    try:
        with open(save, "rb") as file:
            good = whole(file, 1 << 30)
    except FileNotFoundError:
        good = False
    if good:
        shutil.copyfile(save, half)
        os.replace(half, spare)
    elif spare.exists():
        log.warning("%s was damaged or gone, using the copy", save)
        shutil.copyfile(spare, save)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Log:
    """What goes on in a running game, from what Archipelago writes down about it."""
    NEWS = 5  # finds we remember
    MOST = 256 * 1024  # to read at a time

    def __init__(self, path: Path, players: dict[str, str]):
        self.path, self.at = path, 0
        self.games = players  # by slug
        self.playing: collections.Counter = collections.Counter()
        self.won: set[str] = set()
        self.found: collections.deque = collections.deque(maxlen=self.NEWS)
        self.finds = 0
        self.refused: dict[str, tuple[float, str]] = {}
        who = "(?:.{0,40} \\()?(" + "|".join(sorted((re.escape(p).replace("_", "[ _]") for p in players), key=len, reverse=True)) + ")\\)?"
        self.told = re.compile(rf"Notice \(all\): {who} \(Team #1\) (playing .* has joined\. |has left the game\. |has completed their goal)", re.I)
        self.sent = re.compile(rf"\(Team #1\) {who} sent (.+) to {who} \((.+)\)$", re.I)
        self.no = re.compile(r"A client connection was refused due to: (.{1,200}?), the sent connect information was (\{.*)$")

    def read(self) -> Log:
        try:
            with open(self.path, "rb") as file:
                if file.seek(0, 2) < self.at:  # it got big and started over
                    self.at = 0
                file.seek(self.at)
                new = file.read(self.MOST)
        except OSError:
            return self
        lines = new[:new.rfind(b"\n") + 1]
        self.at += len(lines) or (len(new) if len(new) == self.MOST else 0)
        for line in lines.decode("utf-8", "replace").splitlines():
            text = re.sub(r"^\[\d[\d :,-]*\] ", "", line[:1000])  # some versions put the time in front
            if found := self.told.match(text):
                who, what = slug(found[1]), found[2].lower()
                if what.startswith("playing"):
                    self.playing[who] += 1
                    self.refused.pop(who, None)
                elif what.startswith("has left"):
                    self.playing[who] = max(0, self.playing[who] - 1)
                else:
                    self.won.add(who)
            elif " sent " in text and (found := self.sent.match(text)):
                self.finds += 1
                self.found.append({"who": slug(found[1]), "item": found[2][:80], "to": slug(found[3])})
            elif found := self.no.match(text):
                self.refuse(found[1], found[2])
        return self

    def refuse(self, why: str, sent: str) -> None:
        """Someone's game knocked and wasn't let in. Tell the player whose game it seems to be what it used."""
        def said(key: str) -> str:
            found = re.search(rf"'{key}': ('(?:[^'\\\\]|\\\\.)*'|\"(?:[^\"\\\\]|\\\\.)*\")", sent)
            try:
                return str(ast.literal_eval(found[1])) if found else ""
            except (ValueError, SyntaxError):
                return ""
        name, game = said("name")[:40], said("game")
        if not name:
            return
        whose = [slug(name)] if slug(name) in self.games else [p for p, g in self.games.items() if g == game and not self.playing[p]]
        kind = "name" if "InvalidSlot" in why else "version" if "Version" in why else "game" if "InvalidGame" in why else "other"
        for player in whose:
            self.refused[player] = (time.monotonic(), json.dumps({"name": name, "why": kind}))


class Server:
    def __init__(self, config: Config):
        self.config = config
        self.rooms = config.data / "rooms"
        self.rooms.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(config.data / "frapelago.db", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        self.games: dict[str, tuple[asyncio.subprocess.Process, int, asyncio.Task]] = {}
        self.logs: dict[str, Log] = {}
        self.locks: dict[str, asyncio.Lock] = collections.defaultdict(asyncio.Lock)
        self.hits: dict[tuple[str, str], collections.deque] = {}
        self.starting: set[int] = set()  # ports of games on their way up
        self.woken: dict[str, str] = {}  # which household each running game was started from
        self.unpacking = asyncio.Lock()  # one at a time, they take memory
        self.secured: set[web.WebSocketResponse] = set()
        self.closing = False

    # ---- helpers

    @staticmethod
    def caller(request: web.Request) -> str:
        # Only Caddy can reach this server, and it appends the real caller as the last entry.
        return household(request.headers.get("X-Forwarded-For", request.remote or "").split(",")[-1].strip())

    def limit(self, request: web.Request, what: str, per_hour: int) -> None:
        caller = self.caller(request)
        now = time.monotonic()
        hits = self.hits.setdefault((what, caller), collections.deque())
        while hits and hits[0] < now - 3600:
            hits.popleft()
        if len(hits) >= per_hour:
            raise fail(web.HTTPTooManyRequests, "Too many tries. Please wait a while and try again.")
        hits.append(now)

    def lobby(self, request: web.Request) -> sqlite3.Row:
        code = request.match_info["code"].upper()
        row = self.db.execute("SELECT * FROM lobby WHERE code = ?", (code,)).fetchone()
        if not row:
            raise fail(web.HTTPNotFound, "This invite doesn't exist or has expired.")
        return row

    def me(self, request: web.Request, lobby: sqlite3.Row, host: bool = False) -> sqlite3.Row:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        row = self.db.execute("SELECT * FROM player WHERE code = ? AND token = ?",
                              (lobby["code"], digest(token))).fetchone()
        if not row:
            raise fail(web.HTTPUnauthorized, "You are not in this lobby.")
        if host and not row["host"]:
            raise fail(web.HTTPForbidden, "Only the host can do that.")
        now = time.time()
        if lobby["used"] < now - 3600:  # people's apps ask every other second
            self.db.execute("UPDATE lobby SET used = ? WHERE code = ?", (now, lobby["code"]))
        return row

    @staticmethod
    async def body(request: web.Request) -> dict:
        raw = bytearray()
        async for part in request.content.iter_any():
            raw += part
            if len(raw) > MAX_OPTIONS * 2:
                raise fail(web.HTTPBadRequest, "That is too much data.")
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise fail(web.HTTPBadRequest, "Expected a JSON object.")
        return data

    def add_player(self, code: str, name: object, host: bool) -> str:
        name = " ".join(name.split()) if isinstance(name, str) else ""
        if not NAME_RE.fullmatch(name) or name.casefold() == "archipelago":
            raise fail(web.HTTPBadRequest, "Names can be 1 to 16 letters, numbers, spaces, - or _.")
        token = secrets.token_urlsafe(24)
        try:
            self.db.execute("INSERT INTO player (code, name, slug, token, host) VALUES (?, ?, ?, ?, ?)",
                            (code, name, slug(name), digest(token), host))
        except sqlite3.IntegrityError:
            raise fail(web.HTTPConflict, "Someone in this lobby already has that name.") from None
        return token

    def players(self, code: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM player WHERE code = ? ORDER BY id", (code,)).fetchall()

    def view(self, code: str, me: sqlite3.Row) -> dict:
        lobby = self.db.execute("SELECT * FROM lobby WHERE code = ?", (code,)).fetchone()
        players = []
        everyone = self.players(code)
        news = self.logs[code].read() if code in self.logs else None
        names = {p["slug"]: p["name"] for p in everyone}
        for p in everyone:
            won = bool(p["won"] or news and p["slug"] in news.won)
            if won and not p["won"]:  # the game forgets once it slept
                self.db.execute("UPDATE player SET won = 1 WHERE id = ?", (p["id"],))
            entry = {"name": p["name"], "game": p["game"], "ready": bool(p["ready"]), "host": bool(p["host"]),
                     "here": bool(news and news.playing[p["slug"]]), "won": won}
            if me["host"]:  # the host's app needs everyone's settings to create the game
                entry["options"] = json.loads(p["options"])
            players.append(entry)
        view = {"code": code, "state": lobby["state"], "you": me["name"], "players": players,
                "has_patch": self.patch(code, me["slug"]) is not None}
        if news:
            view["finds"] = news.finds
            view["found"] = [{**f, "who": names.get(f["who"], "?"), "to": names.get(f["to"], "?")} for f in news.found]
            when, tried = news.refused.get(me["slug"], (0, ""))
            if tried and time.monotonic() - when < 120:
                view["refused"] = json.loads(tried)
        return view

    def patch(self, code: str, player_slug: str) -> Path | None:
        return next(iter((self.rooms / code / "patches" / digest(player_slug)[:16]).glob("*")), None)

    # ---- lobby

    async def create(self, request: web.Request) -> web.Response:
        self.limit(request, "create", self.config.creates_per_hour)
        data = await self.body(request)
        if self.db.execute("SELECT count(*) FROM lobby").fetchone()[0] >= self.config.max_lobbies:
            raise fail(web.HTTPServiceUnavailable, "The server is full right now. Please try again later.")
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        self.db.execute("INSERT INTO lobby (code, used) VALUES (?, ?)", (code, time.time()))
        try:
            token = self.add_player(code, data.get("name"), host=True)
        except web.HTTPException:
            self.db.execute("DELETE FROM lobby WHERE code = ?", (code,))
            raise
        return web.json_response({"code": code, "token": token}, status=201)

    async def join(self, request: web.Request) -> web.Response:
        self.limit(request, "join", self.config.joins_per_hour)
        data = await self.body(request)
        lobby = self.lobby(request)
        if lobby["state"] != "open":
            raise fail(web.HTTPConflict, "This game has already started.")
        if len(self.players(lobby["code"])) >= self.config.max_players:
            raise fail(web.HTTPConflict, "This lobby is full.")
        return web.json_response({"code": lobby["code"], "token": self.add_player(lobby["code"], data.get("name"), False)},
                                 status=201)

    async def show(self, request: web.Request) -> web.Response:
        lobby = self.lobby(request)
        return web.json_response(self.view(lobby["code"], self.me(request, lobby)))

    async def choose(self, request: web.Request) -> web.Response:
        data = await self.body(request)
        lobby = self.lobby(request)
        me = self.me(request, lobby)
        if lobby["state"] != "open":
            raise fail(web.HTTPConflict, "This game has already started.")
        game, options, ready = data.get("game"), data.get("options", {}), data.get("ready", False)
        if not isinstance(game, str) or not 1 <= len(game) <= 100:
            raise fail(web.HTTPBadRequest, "Pick a game first.")
        if not isinstance(options, dict) or len(packed := json.dumps(options)) > MAX_OPTIONS:
            raise fail(web.HTTPBadRequest, "Those game settings can't be used.")
        self.db.execute("UPDATE player SET game = ?, options = ?, ready = ? WHERE id = ?",
                        (game, packed, ready is True, me["id"]))
        return web.json_response(self.view(lobby["code"], self.me(request, lobby)))

    async def leave(self, request: web.Request) -> web.Response:
        """Leave the lobby, or as the host remove someone else with ?name=."""
        lobby = self.lobby(request)
        me = self.me(request, lobby)
        if lobby["state"] != "open":
            raise fail(web.HTTPConflict, "This game has already started.")
        name = request.query.get("name", me["name"])
        if slug(name) != me["slug"]:
            self.me(request, lobby, host=True)
            self.db.execute("DELETE FROM player WHERE code = ? AND slug = ?", (lobby["code"], slug(name)))
        elif me["host"]:
            self.db.execute("DELETE FROM lobby WHERE code = ?", (lobby["code"],))
        else:
            self.db.execute("DELETE FROM player WHERE id = ?", (me["id"],))
        return web.json_response({"ok": True})

    # ---- game

    async def start(self, request: web.Request) -> web.Response:
        lobby = self.lobby(request)
        self.me(request, lobby, host=True)
        self.limit(request, "start", self.config.starts_per_hour)
        if shutil.disk_usage(self.config.data).free < self.config.min_free_mb << 20:
            log.error("the disk is nearly full, not taking new games")
            raise fail(web.HTTPServiceUnavailable, "The server is full right now. Please try again later.")
        code = lobby["code"]
        async with self.locks[code]:
            if self.lobby(request)["state"] != "open":
                raise fail(web.HTTPConflict, "This game has already started.")
            room = self.rooms / code
            try:
                with tempfile.TemporaryFile(dir=self.config.data) as raw:
                    async for chunk in request.content.iter_chunked(1 << 16):
                        raw.write(chunk)
                        if raw.tell() > MAX_UPLOAD:
                            raise fail(web.HTTPRequestEntityTooLarge, "The created game is too large.")
                    async with self.unpacking:
                        shutil.rmtree(room, ignore_errors=True)
                        await asyncio.to_thread(unpack, raw, room, {p["slug"] for p in self.players(code)})
                if not all(p["ready"] for p in self.players(code)):  # someone came in while the host's computer was busy
                    raise fail(web.HTTPConflict, "Someone joined while you were starting. Press Start again when everyone is ready.")
                # Closed before the game runs, so nobody joins a game that was created without them.
                self.db.execute("UPDATE lobby SET state = 'started' WHERE code = ?", (code,))
                port = await self.run(code, self.caller(request))
            except Exception as error:
                self.db.execute("UPDATE lobby SET state = 'open' WHERE code = ?", (code,))
                shutil.rmtree(room, ignore_errors=True)
                if isinstance(error, (ValueError, zipfile.BadZipFile)):
                    log.warning("bad upload for %s: %s", code, error)
                    raise fail(web.HTTPBadRequest, "The created game file is damaged.") from error
                raise
        return web.json_response({"address": f"{self.config.game_host}:{port}"})

    async def connect(self, request: web.Request) -> web.Response:
        """Where to connect. Wakes the game up if it went to sleep."""
        lobby = self.lobby(request)
        me = self.me(request, lobby)
        if lobby["state"] != "started":
            raise fail(web.HTTPConflict, "The host hasn't started the game yet.")
        self.limit(request, "connect", self.config.connects_per_hour)
        async with self.locks[lobby["code"]]:
            port = await self.run(lobby["code"], self.caller(request))
        return web.json_response({"address": f"{self.config.game_host}:{port}", "name": me["name"], "game": me["game"]})

    async def get_patch(self, request: web.Request) -> web.StreamResponse:
        lobby = self.lobby(request)
        path = self.patch(lobby["code"], self.me(request, lobby)["slug"])
        if not path:
            raise fail(web.HTTPNotFound, "Your game doesn't need a file.")
        return web.FileResponse(path, headers={"Content-Type": "application/octet-stream",
                                               "X-Patch-Suffix": path.suffix})

    async def run(self, code: str, caller: str = "") -> int:
        """Start the lobby's game server unless it is already up. Call with the lobby's lock held."""
        running = self.games.get(code)
        if running and running[0].returncode is None:
            return running[1]
        if running:
            await running[2]
        if caller and sum(self.woken.get(other) == caller for other in self.games) >= self.config.games_each:
            raise fail(web.HTTPTooManyRequests, "Too many of your games are running. One that nobody plays stops by itself after a while.")
        taken = self.starting | {port for _, port, _ in self.games.values()}
        ports = [p for p in range(self.config.port_first, self.config.port_last + 1) if p not in taken and is_free(p)]
        if not ports:
            raise fail(web.HTTPServiceUnavailable, "Too many games are running right now. Please try again later.")
        lobby = self.db.execute("SELECT port FROM lobby WHERE code = ?", (code,)).fetchone()
        # Someone may still have the address of a sleeping game, so take the port that was left alone the longest.
        used = dict(self.db.execute("SELECT port, max(used) FROM lobby WHERE port IS NOT NULL GROUP BY port").fetchall())
        port = lobby["port"] if lobby["port"] in ports else min(ports, key=lambda p: used.get(p, 0))
        self.starting.add(port)
        try:
            return await self.launch(code, port, caller)
        finally:
            self.starting.discard(port)

    async def launch(self, code: str, port: int, caller: str) -> int:
        room = (self.rooms / code).resolve()
        await asyncio.to_thread(look_after, room / "game.apsave")
        memory = self.config.game_memory_mb * 1024 * 1024

        def limits() -> None:
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_UNPACKED, MAX_UNPACKED))

        self.logs.pop(code, None)
        (room / "server.log").unlink(missing_ok=True)
        with open(room / "server.log", "ab") as out:  # adding only, so the game can empty it when it gets big
            process = await asyncio.create_subprocess_exec(
                sys.executable, str(GAME), str(room / "game.archipelago"), "--host", "127.0.0.1",
                "--port", str(port + INSIDE), "--savefile", str(room / "game.apsave"), "--use_embedded_options",
                "--auto_shutdown", str(self.config.idle_seconds),
                cwd=self.config.archipelago, stdin=asyncio.subprocess.DEVNULL, stdout=out, stderr=out,
                env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"}, preexec_fn=resource and limits)
        door = await asyncio.start_server(lambda *caller: self.answer(port, *caller), "0.0.0.0", port, start_serving=False)
        self.games[code] = (process, port, asyncio.create_task(self.watch(code, process, door)))
        self.woken[code] = caller
        for _ in range(300):
            if process.returncode is not None:
                break
            try:
                # From another address, because Linux can pick this very port to call from, and then we'd answer ourselves.
                _, writer = await asyncio.open_connection("127.0.0.1", port + INSIDE, local_addr=("127.0.0.2", 0))
                writer.close()
                await door.start_serving()
                self.logs[code] = Log(room / "server.log", {p["slug"]: p["game"] for p in self.players(code)})
                self.db.execute("UPDATE lobby SET port = ?, awake = 1 WHERE code = ?", (port, code))
                return port
            except OSError:
                await asyncio.sleep(0.1)
        await self.stop(code)
        log.error("game %s did not start, see %s", code, room / "server.log")
        raise fail(web.HTTPInternalServerError, "The game couldn't be started.")

    async def stop(self, code: str) -> None:
        process, _, watching = self.games.get(code, (None, None, None))
        if not process:
            return
        if process.returncode is None:
            process.send_signal(2) if resource else process.terminate()  # Archipelago saves on the way out of an interrupt
            try:
                await asyncio.wait_for(process.wait(), 10)
            except asyncio.TimeoutError:
                process.kill()
        await watching

    async def watch(self, code: str, process: asyncio.subprocess.Process, door: asyncio.Server) -> None:
        """Give the port back once a game stops or goes to sleep."""
        await process.wait()
        door.close()
        self.games.pop(code, None)
        self.logs.pop(code, None)
        self.woken.pop(code, None)
        if not self.closing:
            self.db.execute("UPDATE lobby SET awake = 0 WHERE code = ?", (code,))

    async def resume(self) -> None:
        """After we were restarted: bring back the games that were running, their players are trying to get back in."""
        for (code,) in self.db.execute("SELECT code FROM lobby WHERE awake AND state = 'started'").fetchall():
            try:
                async with self.locks[code]:
                    await self.run(code)
            except Exception:
                log.exception("couldn't bring back %s", code)

    async def answer(self, port: int, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Friends reach a game with plain and with secure connections on the same port: games on a secure web page can
        only make secure ones. Our web server has the certificate, so those go there, and come back to `secure`."""
        other = None
        try:
            first = await asyncio.wait_for(reader.read(1), 20)
            secure = first == b"\x16"  # how every TLS connection starts
            if not first or secure and not self.config.tls:
                return
            if secure:  # only our own name, not whatever else that web server has
                head = await asyncio.wait_for(reader.readexactly(4), 20)
                first += head + await asyncio.wait_for(reader.readexactly(int.from_bytes(head[2:], "big")), 20)
                if (asked_for(first) or "").lower() != self.config.game_host.lower():
                    return
            host, _, at = self.config.tls.rpartition(":") if secure else ("127.0.0.1", "", port + INSIDE)
            back, other = await asyncio.open_connection(host, int(at))
            other.write(first)
            both = [asyncio.create_task(copy(reader, other)), asyncio.create_task(copy(back, writer))]
            await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
            for task in both:
                task.cancel()
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            for end in filter(None, (writer, other)):
                end.close()

    async def secure(self, request: web.Request) -> web.StreamResponse:
        """A secure connection to a game, unwrapped by our web server. The port the player used says which game."""
        port = request.url.port
        if port not in {port for _, port, _ in self.games.values()}:
            raise fail(web.HTTPNotFound, "This game isn't running.")
        player = web.WebSocketResponse(max_msg_size=4 << 20, compress=False)  # small packed messages can unpack to gigabytes
        try:
            async with ClientSession() as session, session.ws_connect(f"ws://127.0.0.1:{port + INSIDE}", max_msg_size=0) as game:
                await player.prepare(request)
                self.secured.add(player)
                both = [asyncio.create_task(tell(player, game)), asyncio.create_task(tell(game, player))]
                await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
                for task in both:
                    task.cancel()
        except (ClientError, OSError) as error:
            raise fail(web.HTTPBadGateway, "This game isn't running.") from error
        finally:
            self.secured.discard(player)
        await player.close()
        return player

    async def close(self) -> None:
        """Let go of everyone's connections, so the games get their time to save."""
        self.closing = True
        await asyncio.gather(*(player.close(code=1012) for player in list(self.secured)))

    async def clean(self) -> None:
        now = time.time()
        for (row,) in self.db.execute("SELECT code FROM lobby WHERE used < ? OR state = 'open' AND used < ?",
                                      (now - self.config.keep_days * 86400, now - 7 * 86400)).fetchall():
            async with self.locks[row]:
                game = self.games.get(row)
                if game and game[0].returncode is None:  # people play without asking us for anything
                    self.db.execute("UPDATE lobby SET used = ? WHERE code = ?", (now, row))
                    continue
                self.db.execute("DELETE FROM lobby WHERE code = ?", (row,))
                shutil.rmtree(self.rooms / row, ignore_errors=True)
            self.locks.pop(row, None)
        cutoff = time.monotonic() - 3600
        self.hits = {k: v for k, v in self.hits.items() if v and v[-1] > cutoff}

    # ---- pages

    async def front(self, request: web.Request) -> web.StreamResponse:
        if request.headers.get("Upgrade", "").lower() == "websocket":
            return await self.secure(request)
        return page("Frapelago", FRONT + self.download())

    async def invite(self, request: web.Request) -> web.Response:
        lobby = self.lobby(request)
        host = html.escape(next((p["name"] for p in self.players(lobby["code"]) if p["host"]), "A friend"))
        title = f"{host} invited you to play"
        return page(title, INVITE.format(title=title, code=lobby["code"], download=self.download()))

    def download(self) -> str:
        url = html.escape(self.config.download_url.rstrip("/"))
        return DOWNLOAD.format(url=url) if url else SOON

    async def health(self, _: web.Request) -> web.Response:
        return web.json_response({"ok": True, "games": sum(p.returncode is None for p, _, _ in self.games.values())})


GAME = Path(__file__).resolve().parent / "game.py"
SITE = Path(__file__).parent / "site"

FRONT = """<h1 class="logo">Frapelago</h1>
<p>Play different games together. Everyone plays their own, and the things you find help your friends in theirs.</p>
"""

INVITE = """<h1>{title}</h1>
<h2 data-step>1. Get Frapelago</h2>
{download}
<h2 data-step>2. Come back here</h2>
<a class="button main join" data-step href="frapelago://join/{code}">Join the game</a>
<p class="soft" data-step>Or type this invite code into Frapelago: <b>{code}</b></p>"""

DOWNLOAD = """<div class="words">
<a class="button" data-os="windows" href="{url}/Frapelago-Windows.exe">Get it for Windows</a>
<a class="button" data-os="linux" href="{url}/Frapelago-Linux.AppImage">Get it for Linux</a>
</div>
<p class="soft" data-os="windows">Open the file you downloaded. If Windows says it protected your PC, press More info, then Run anyway.</p>
<p class="soft" data-os="linux">Right-click the file you downloaded, open its properties and allow it to run as a program. Then open it.</p>
<p class="soft" data-os="other">Frapelago runs on Windows and Linux computers. Open this page there to play.</p>"""

SOON = "<p>The first version is almost ready. Come back soon to download it.</p>"


def page(title: str, words: str) -> web.Response:
    text = string.Template((SITE / "page.html").read_text()).substitute(title=title, words=words)
    return web.Response(text=text, content_type="text/html", headers={"Content-Security-Policy": "default-src 'self'"})


async def copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except OSError:
        pass  # they left


async def tell(source, to) -> None:
    async for message in source:
        await (to.send_bytes(message.data) if message.type is WSMsgType.BINARY else to.send_str(message.data))


def whose(name: str, archive: zipfile.ZipFile, slugs: set[str]) -> str | None:
    """The player a file is for. Most are called like AP_123_P1_Name.apx, some have more behind the name, and mods come as
    a zip that says it inside."""
    found = PATCH_RE.search(name)
    if found and slug(found[1]) in slugs:
        return slug(found[1])
    if name.endswith(".zip"):
        try:
            with zipfile.ZipFile(archive.open(name)) as mod:
                about = mod.getinfo("archipelago.json")
                told = json.loads(mod.read(about)).get("player_name") if about.file_size < 100_000 else None
            if isinstance(told, str) and slug(told) in slugs:
                return slug(told)
        except (KeyError, ValueError, AttributeError, zipfile.BadZipFile):
            pass
    start = slug(found[1] if found else name.rsplit("/", 1)[-1])
    return max((s for s in slugs if re.match(re.escape(s) + r"[_.-]", start)), key=len, default=None)


def unpack(raw: IO[bytes], room: Path, slugs: set[str]) -> None:
    """Keep the game file and each player's patch from an Archipelago output zip. The spoiler log is dropped."""
    with zipfile.ZipFile(raw) as archive:
        files = [i for i in archive.infolist() if not i.is_dir()]
        if len(files) > 200 or sum(i.file_size for i in files) > MAX_UNPACKED:
            raise ValueError("archive too large")
        games = [i for i in files if i.filename.endswith(".archipelago")]
        if len(games) != 1:
            raise ValueError(f"expected one game file, found {len(games)}")
        with archive.open(games[0]) as file:
            file.read(1)  # which kind it is
            if not whole(file, 4 * MAX_UNPACKED):
                raise ValueError("game file is damaged or too large")
        room.mkdir(parents=True)
        (room / "game.archipelago").write_bytes(archive.read(games[0]))
        for info in files:
            if info is games[0] or not re.search(r"\.[A-Za-z0-9]+$", info.filename) or info.filename.endswith("_Spoiler.txt"):
                continue
            if player := whose(info.filename, archive, slugs):
                folder = room / "patches" / digest(player)[:16]
                folder.mkdir(parents=True, exist_ok=True)
                (folder / ("patch." + info.filename.rsplit(".", 1)[1])).write_bytes(archive.read(info))


SERVER = web.AppKey("server", Server)


def make_app(config: Config) -> web.Application:
    server = Server(config)
    needed = version(config.min_version)

    @web.middleware
    async def new_enough(request: web.Request, handler) -> web.StreamResponse:
        if needed and request.path.startswith("/api/") and version(request.headers.get("X-Frapelago-Version", "")) < needed:
            raise fail(web.HTTPUpgradeRequired, "Your Frapelago is too old to play with your friends. Get the new one, it keeps your games.")
        return await handler(request)

    app = web.Application(middlewares=[new_enough])
    app[SERVER] = server
    app.add_routes([
        web.get("/health", server.health),
        web.get("/", server.front),
        web.static("/site", SITE),
        web.get("/j/{code}", server.invite),
        web.post("/api/lobbies", server.create),
        web.get("/api/lobbies/{code}", server.show),
        web.post("/api/lobbies/{code}/join", server.join),
        web.put("/api/lobbies/{code}/me", server.choose),
        web.delete("/api/lobbies/{code}/me", server.leave),
        web.post("/api/lobbies/{code}/start", server.start),
        web.get("/api/lobbies/{code}/connect", server.connect),
        web.get("/api/lobbies/{code}/patch", server.get_patch),
    ])

    async def background(_: web.Application):
        async def loop():
            while True:
                try:
                    await server.clean()
                except Exception:
                    log.exception("cleaning failed")
                await asyncio.sleep(3600)
        tasks = [asyncio.create_task(loop()), asyncio.create_task(server.resume())]
        yield
        server.closing = True
        for task in tasks:
            task.cancel()
        await asyncio.gather(*(server.stop(code) for code in list(server.games)))
        server.db.close()

    async def closing(_: web.Application):
        await server.close()

    app.cleanup_ctx.append(background)
    app.on_shutdown.append(closing)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(make_app(Config()), port=env_int("PORT", 8788), shutdown_timeout=3, access_log=None)  # that log would hold invites
