"""Opens Cave Story by itself once connected, instead of asking the player to find folders and press Launch."""
import asyncio
import ctypes
import os
import shutil
import sys
from pathlib import Path

folder, address = sys.argv[1:3]
sys.argv = [sys.argv[0], "--nogui"]

from worlds.cave_story import CaveStoryClient as client, CaveStoryWorld  # noqa: E402

CaveStoryWorld.settings.game_dir = folder
follow_map = client.cr_autotab


def bring_sdl():
    """The Linux game needs a common library that not every PC has. We carry one for those."""
    try:
        ctypes.CDLL("libSDL2-2.0.so.0")
    except OSError:
        import sdl2dll
        libraries = Path(folder, "libraries")
        libraries.mkdir(exist_ok=True)
        shutil.copy(Path(sdl2dll.get_dllpath(), "libSDL2-2.0.so"), libraries / "libSDL2-2.0.so.0")
        os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(filter(None, [str(libraries), os.environ.get("LD_LIBRARY_PATH")]))


async def open_game(ctx):
    # The add-on writes the items into the game's files, so it needs to know what is where first.
    while not ctx.server_locations or not ctx.server_locations <= ctx.locations_info.keys():
        await asyncio.sleep(0.2)
    ctx.tweaked = True  # the edition that runs on both Windows and Linux
    if client.launch_game(ctx, tweaked=True):
        print("Frapelago: game opened", flush=True)
        while client.game_running(ctx):
            await asyncio.sleep(1)
    ctx.exit_event.set()


async def both(ctx):
    await asyncio.gather(open_game(ctx), follow_map(ctx))

if sys.platform == "linux":
    bring_sdl()
client.cr_autotab = both
client.launch("--connect", address)
