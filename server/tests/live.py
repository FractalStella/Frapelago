"""Plays through the real container: python live.py start GAME.zip, then after a restart python live.py again."""
import asyncio
import json
import sys
from pathlib import Path

from aiohttp import ClientSession
from test_server import PLAYERS, api, lobby, play
from websockets import WebSocketException

NOTE = Path("live.json")


async def main(what: str, game: str = "") -> None:
    async with ClientSession("http://localhost:8788") as session:
        if what == "start":
            base, tokens = await lobby(session)
            made = await api(session, "POST", base + "/start", tokens["FreeFriend"], data=Path(game).read_bytes())
            missing, _ = await play(made["address"], "PcFriend", send=True)
            assert missing, "nothing to find"
            NOTE.write_text(json.dumps([base, tokens, made["address"]]))
        else:
            base, tokens, address = json.loads(NOTE.read_text())
            for _ in range(60):  # nobody presses anything: the game has to come back by itself
                try:
                    missing, _ = await play(address, "PcFriend")
                    break
                except (OSError, EOFError, WebSocketException):  # Docker answers before the game does
                    await asyncio.sleep(1)
            assert missing == [], "what was found before the restart is still found"
        view = await api(session, "GET", base, tokens["PcFriend"])
        assert len(view["players"]) == len(PLAYERS)
    print("fine")


asyncio.run(main(*sys.argv[1:]))
