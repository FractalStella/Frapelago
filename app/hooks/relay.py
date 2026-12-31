"""Many mods can only be told in the game where to connect, but start out with Archipelago's usual address on this computer
in the box. So this listens there, and passes everything on to the right place under the right name, whatever name was typed.
It reads that from a file each time, and stops once the file is gone."""
import asyncio
import json
import os
import sys

import websockets

PORT = 38281
QUIET = 12 * 3600


def named(text, name):
    """The same messages, but signing in as the right player."""
    if not isinstance(text, str) or '"Connect"' not in text:
        return text
    try:
        messages = json.loads(text)
        for message in messages:
            if message.get("cmd") == "Connect":
                message["name"] = name
        return json.dumps(messages)
    except (ValueError, TypeError, AttributeError):
        return text


async def theirs(host, port):
    try:
        return await websockets.connect(f"ws://{host}:{port}", max_size=None, ping_interval=None)
    except (OSError, asyncio.TimeoutError, websockets.WebSocketException):
        return await websockets.connect(f"wss://{host}:{port}", max_size=None, ping_interval=None)


async def main(where, port=PORT):
    now = {"open": 0, "since": asyncio.get_running_loop().time()}

    async def passed_on(game, *_):
        with open(where, encoding="utf-8") as file:
            host, to, name = file.read().split("\n")[:3]
        now["open"] += 1
        try:
            server = await theirs(host, to)
            try:
                async def answers():
                    async for text in server:
                        await game.send(text)

                async def asks():
                    async for text in game:
                        await server.send(named(text, name))
                tasks = [asyncio.create_task(answers()), asyncio.create_task(asks())]
                done, others = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in others:
                    task.cancel()
                for task in done:
                    task.exception()
            finally:
                await server.close()
        except (OSError, asyncio.TimeoutError, websockets.WebSocketException) as error:
            print("couldn't pass it on:", error, flush=True)
        finally:
            now["open"] -= 1
            now["since"] = asyncio.get_running_loop().time()
            await game.close()

    servers = []
    for address in ("127.0.0.1", "::1"):
        try:
            servers.append(await websockets.serve(passed_on, address, port, max_size=None, ping_interval=None))
        except OSError as error:  # already listening, or the player hosts a game here themselves
            print("can't listen at", address, error, flush=True)
    while servers and os.path.exists(where):
        await asyncio.sleep(3)
        if not now["open"] and asyncio.get_running_loop().time() - now["since"] > QUIET:
            break


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:2], *map(int, sys.argv[2:3])))
