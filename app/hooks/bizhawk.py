"""Opens a console game in BizHawk, already connected, instead of asking the player to find files and load scripts."""
import asyncio
import json
import os
import subprocess
import sys

patch, address, rom, setting, emulator = sys.argv[1:6]
emulator = json.loads(emulator)
sys.argv = [sys.argv[0], "--nogui"]

import settings  # noqa: E402
import Utils  # noqa: E402
from worlds._bizhawk import context  # noqa: E402

group, name = setting.split(".")
setattr(settings.get_settings()[group], name, rom)


async def run_game(game):
    script = Utils.local_path("data", "lua", "connector_bizhawk_generic.lua")
    process = subprocess.Popen([*emulator["command"], f"--lua={script}", os.path.realpath(game)], cwd=emulator["folder"],
                               env={**os.environ, **emulator["env"]}, stdin=subprocess.DEVNULL)
    while process.poll() is None:
        await asyncio.sleep(1)
    os._exit(0)  # the player closed the game, so there is nothing left to connect

connect = context.connect


async def connect_to_bizhawk(ctx):
    # Until BizHawk listens, Linux can hand us a connection to ourselves, and Archipelago stops at its own echo.
    if not await connect(ctx):
        return False
    writer = ctx.streams[1]
    if writer.get_extra_info("sockname") == writer.get_extra_info("peername"):
        context.disconnect(ctx)
        return False
    return True

context._run_game = run_game
context.connect = connect_to_bizhawk
context.launch(patch, "--connect", address, "--nogui")
