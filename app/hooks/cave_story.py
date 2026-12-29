"""Opens Cave Story by itself once connected, instead of asking the player to find folders and press Launch."""
import asyncio
import sys

folder, address = sys.argv[1:3]
sys.argv = [sys.argv[0], "--nogui"]

from worlds.cave_story import CaveStoryClient as client, CaveStoryWorld  # noqa: E402

CaveStoryWorld.settings.game_dir = folder
follow_map = client.cr_autotab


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

client.cr_autotab = both
client.launch("--connect", address)
