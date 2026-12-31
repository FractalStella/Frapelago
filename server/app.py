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
import io
import json
import logging
import os
import re
import secrets
import shutil
import socket
import sqlite3
import string
import sys
import time
import zipfile
import zlib
from pathlib import Path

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
MAX_UNPACKED = 256 * 1024 * 1024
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
        self.port_first = env_int("FRAPELAGO_PORT_FIRST", 38300)
        self.port_last = env_int("FRAPELAGO_PORT_LAST", 38349)
        self.tls = os.environ.get("FRAPELAGO_TLS", "")  # the web server that holds our certificate, as host:port
        self.idle_seconds = env_int("FRAPELAGO_IDLE_SECONDS", 2 * 3600)  # a quiet game sleeps, its save stays
        self.keep_days = env_int("FRAPELAGO_KEEP_DAYS", 60)  # unused lobbies and their saves are deleted after this
        self.max_lobbies = env_int("FRAPELAGO_MAX_LOBBIES", 1000)
        self.max_players = env_int("FRAPELAGO_MAX_PLAYERS", 30)
        self.game_memory_mb = env_int("FRAPELAGO_GAME_MEMORY_MB", 1024)
        self.creates_per_hour = env_int("FRAPELAGO_CREATES_PER_HOUR", 20)
        self.joins_per_hour = env_int("FRAPELAGO_JOINS_PER_HOUR", 200)
        self.__dict__.update(over)


SCHEMA = """
CREATE TABLE IF NOT EXISTS lobby (
    code TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'open', port INTEGER, used REAL NOT NULL);
CREATE TABLE IF NOT EXISTS player (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL REFERENCES lobby(code) ON DELETE CASCADE,
    name TEXT NOT NULL, slug TEXT NOT NULL, token TEXT NOT NULL UNIQUE, host INTEGER NOT NULL,
    game TEXT, options TEXT NOT NULL DEFAULT '{}', ready INTEGER NOT NULL DEFAULT 0, UNIQUE (code, slug));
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


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Log:
    """What goes on in a running game, from what Archipelago writes down about it."""
    NEWS = 5  # finds we remember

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
        self.no = re.compile(r"A client connection was refused due to: (.{1,200}?), the sent connect information was (\{.*\})\.$")

    def read(self) -> Log:
        try:
            with open(self.path, "rb") as file:
                file.seek(self.at)
                new = file.read(4 << 20)
        except OSError:
            return self
        lines = new[:new.rfind(b"\n") + 1]
        self.at += len(lines) or (len(new) if len(new) == 4 << 20 else 0)
        for line in lines.decode("utf-8", "replace").splitlines():
            text = re.sub(r"^\[\d[\d :,-]*\] ", "", line[:4000])  # some versions put the time in front
            if found := self.told.match(text):
                who, what = slug(found[1]), found[2].lower()
                if what.startswith("playing"):
                    self.playing[who] += 1
                    self.refused.pop(who, None)
                elif what.startswith("has left"):
                    self.playing[who] = max(0, self.playing[who] - 1)
                else:
                    self.won.add(who)
            elif found := self.sent.match(text):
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

    # ---- helpers

    def limit(self, request: web.Request, what: str, per_hour: int) -> None:
        # Only Caddy can reach this server, and it appends the real caller as the last entry.
        caller = request.headers.get("X-Forwarded-For", request.remote or "").split(",")[-1].strip()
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
        self.db.execute("UPDATE lobby SET used = ? WHERE code = ?", (time.time(), lobby["code"]))
        return row

    @staticmethod
    async def body(request: web.Request) -> dict:
        raw = await request.content.read(MAX_OPTIONS * 2 + 1)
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
            entry = {"name": p["name"], "game": p["game"], "ready": bool(p["ready"]), "host": bool(p["host"]),
                     "here": bool(news and news.playing[p["slug"]]), "won": bool(news and p["slug"] in news.won)}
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
        code = lobby["code"]
        async with self.locks[code]:
            if self.lobby(request)["state"] != "open":
                raise fail(web.HTTPConflict, "This game has already started.")
            raw = bytearray()
            async for chunk in request.content.iter_chunked(1 << 16):
                raw += chunk
                if len(raw) > MAX_UPLOAD:
                    raise fail(web.HTTPRequestEntityTooLarge, "The created game is too large.")
            room = self.rooms / code
            shutil.rmtree(room, ignore_errors=True)
            try:
                await asyncio.to_thread(unpack, bytes(raw), room, {p["slug"] for p in self.players(code)})
                # Closed before the game runs, so nobody joins a game that was created without them.
                self.db.execute("UPDATE lobby SET state = 'started' WHERE code = ?", (code,))
                port = await self.run(code)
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
        async with self.locks[lobby["code"]]:
            port = await self.run(lobby["code"])
        return web.json_response({"address": f"{self.config.game_host}:{port}", "name": me["name"], "game": me["game"]})

    async def get_patch(self, request: web.Request) -> web.StreamResponse:
        lobby = self.lobby(request)
        path = self.patch(lobby["code"], self.me(request, lobby)["slug"])
        if not path:
            raise fail(web.HTTPNotFound, "Your game doesn't need a file.")
        return web.FileResponse(path, headers={"Content-Type": "application/octet-stream",
                                               "X-Patch-Suffix": path.suffix})

    async def run(self, code: str) -> int:
        """Start the lobby's game server unless it is already up. Call with the lobby's lock held."""
        running = self.games.get(code)
        if running and running[0].returncode is None:
            return running[1]
        if running:
            await running[2]
        taken = {port for _, port, _ in self.games.values()}
        ports = [p for p in range(self.config.port_first, self.config.port_last + 1) if p not in taken and is_free(p)]
        if not ports:
            raise fail(web.HTTPServiceUnavailable, "Too many games are running right now. Please try again later.")
        last = self.db.execute("SELECT port FROM lobby WHERE code = ?", (code,)).fetchone()["port"]
        port = last if last in ports else ports[0]
        room = (self.rooms / code).resolve()
        memory = self.config.game_memory_mb * 1024 * 1024
        self.logs.pop(code, None)
        with open(room / "server.log", "wb") as out:
            process = await asyncio.create_subprocess_exec(
                sys.executable, "MultiServer.py", str(room / "game.archipelago"), "--host", "127.0.0.1",
                "--port", str(port + INSIDE), "--savefile", str(room / "game.apsave"), "--use_embedded_options",
                "--auto_shutdown", str(self.config.idle_seconds),
                cwd=self.config.archipelago, stdin=asyncio.subprocess.DEVNULL, stdout=out, stderr=out,
                env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"},
                preexec_fn=resource and (lambda: resource.setrlimit(resource.RLIMIT_AS, (memory, memory))))
        door = await asyncio.start_server(lambda *caller: self.answer(port, *caller), "0.0.0.0", port, start_serving=False)
        self.games[code] = (process, port, asyncio.create_task(self.watch(code, process, door)))
        for _ in range(300):
            if process.returncode is not None:
                break
            try:
                # From another address, because Linux can pick this very port to call from, and then we'd answer ourselves.
                _, writer = await asyncio.open_connection("127.0.0.1", port + INSIDE, local_addr=("127.0.0.2", 0))
                writer.close()
                await door.start_serving()
                self.logs[code] = Log(room / "server.log", {p["slug"]: p["game"] for p in self.players(code)})
                self.db.execute("UPDATE lobby SET port = ? WHERE code = ?", (port, code))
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

    async def answer(self, port: int, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Friends reach a game with plain and with secure connections on the same port: games on a secure web page can
        only make secure ones. Our web server has the certificate, so those go there, and come back to `secure`."""
        other = None
        try:
            first = await asyncio.wait_for(reader.read(1), 20)
            secure = first == b"\x16"  # how every TLS connection starts
            if not first or secure and not self.config.tls:
                return
            host, _, at = self.config.tls.rpartition(":") if secure else ("127.0.0.1", "", port + INSIDE)
            back, other = await asyncio.open_connection(host, int(at))
            other.write(first)
            both = [asyncio.create_task(copy(reader, other)), asyncio.create_task(copy(back, writer))]
            await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
            for task in both:
                task.cancel()
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            for end in filter(None, (writer, other)):
                end.close()

    async def secure(self, request: web.Request) -> web.StreamResponse:
        """A secure connection to a game, unwrapped by our web server. The port the player used says which game."""
        port = request.url.port
        if port not in {port for _, port, _ in self.games.values()}:
            raise fail(web.HTTPNotFound, "This game isn't running.")
        player = web.WebSocketResponse(max_msg_size=0)
        try:
            async with ClientSession() as session, session.ws_connect(f"ws://127.0.0.1:{port + INSIDE}", max_msg_size=0) as game:
                await player.prepare(request)
                both = [asyncio.create_task(tell(player, game)), asyncio.create_task(tell(game, player))]
                await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
                for task in both:
                    task.cancel()
        except (ClientError, OSError) as error:
            raise fail(web.HTTPBadGateway, "This game isn't running.") from error
        await player.close()
        return player

    async def clean(self) -> None:
        now = time.time()
        for (row,) in self.db.execute("SELECT code FROM lobby WHERE used < ?",
                                      (now - self.config.keep_days * 86400,)).fetchall():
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


SITE = Path(__file__).parent / "site"

FRONT = """<h1 class="logo">Frapelago</h1>
<p>Play different games together. Everyone plays their own, and the things you find help your friends in theirs.</p>
"""

INVITE = """<h1>{title}</h1>
<h2>1. Get Frapelago</h2>
{download}
<h2>2. Come back here</h2>
<a class="button main join" href="frapelago://join/{code}">Join the game</a>
<p class="soft">Or type this invite code into Frapelago: <b>{code}</b></p>"""

DOWNLOAD = """<div class="words">
<a class="button" data-os="windows" href="{url}/Frapelago-Windows.exe">Get it for Windows</a>
<a class="button" data-os="linux" href="{url}/Frapelago-Linux.AppImage">Get it for Linux</a>
</div>
<p class="soft" data-os="windows">Open the file you downloaded. If Windows says it protected your PC, press More info, then Run anyway.</p>
<p class="soft" data-os="linux">Right-click the file you downloaded, open its properties and allow it to run as a program. Then open it.</p>
<p class="soft" data-os="other">Frapelago runs on Windows and Linux computers. Open this page there to get it.</p>"""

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
            with zipfile.ZipFile(io.BytesIO(archive.read(name))) as mod:
                about = mod.getinfo("archipelago.json")
                told = json.loads(mod.read(about)).get("player_name") if about.file_size < 100_000 else None
            if isinstance(told, str) and slug(told) in slugs:
                return slug(told)
        except (KeyError, ValueError, AttributeError, zipfile.BadZipFile):
            pass
    start = slug(found[1] if found else name.rsplit("/", 1)[-1])
    return max((s for s in slugs if re.match(re.escape(s) + r"[_.-]", start)), key=len, default=None)


def unpack(raw: bytes, room: Path, slugs: set[str]) -> None:
    """Keep the game file and each player's patch from an Archipelago output zip. The spoiler log is dropped."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = [i for i in archive.infolist() if not i.is_dir()]
        if len(files) > 200 or sum(i.file_size for i in files) > MAX_UNPACKED:
            raise ValueError("archive too large")
        games = [i for i in files if i.filename.endswith(".archipelago")]
        if len(games) != 1:
            raise ValueError(f"expected one game file, found {len(games)}")
        data = archive.read(games[0])
        try:
            inflate = zlib.decompressobj()
            inflate.decompress(data[1:], MAX_UNPACKED)
        except zlib.error as error:
            raise ValueError("game file is not readable") from error
        if not inflate.eof:
            raise ValueError("game file is cut short or too large")
        room.mkdir(parents=True)
        (room / "game.archipelago").write_bytes(data)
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
    app = web.Application()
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
        task = asyncio.create_task(loop())
        yield
        task.cancel()
        await asyncio.gather(*(server.stop(code) for code in list(server.games)))
        server.db.close()

    app.cleanup_ctx.append(background)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    web.run_app(make_app(Config()), port=env_int("PORT", 8788))
