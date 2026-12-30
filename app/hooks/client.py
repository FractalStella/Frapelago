"""Opens a game's own Archipelago program, connected if it lets us. Its author decides which ways of asking it knows."""
import logging
import runpy
import sys

name, address, patch = sys.argv[1:4]
sys.argv = [sys.argv[0]]

import Utils  # noqa: E402
from worlds.LauncherComponents import components  # noqa: E402

component = next(c for c in components if c.display_name == name)


def start(*arguments):
    if component.func:
        component.func(*arguments)
    else:
        sys.argv = [component.script_name, *arguments]
        runpy.run_path(Utils.local_path(f"{component.script_name}.py"), run_name="__main__")


for arguments in ([patch, "--connect", address], ["--connect", address], [f"archipelago://{address}"], []):
    if "" in arguments:
        continue
    try:
        start(*arguments)
        break
    except SystemExit as stopped:
        if stopped.code != 2:  # 2 means it didn't understand what we asked
            raise
    except TypeError as error:
        logging.warning("%s doesn't take %s: %s", name, arguments, error)
