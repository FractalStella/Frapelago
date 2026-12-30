"""Opens a game that has its own Archipelago program and BizHawk script, from before there was one for all games."""
import json
import os
import runpy
import subprocess
import sys
import threading
import webbrowser

patch, address, files, emulator, name, script = sys.argv[1:7]
files, emulator = json.loads(files), json.loads(emulator)

sys.argv = [sys.argv[0], "--nogui"]  # Archipelago looks for this while it loads

import settings  # noqa: E402
import Utils  # noqa: E402
from worlds.LauncherComponents import components  # noqa: E402

for setting, file in files.items():
    group, key = setting.rsplit(".", 1)
    if group in settings.get_settings():
        setattr(settings.get_settings()[group], key, file)

browse = webbrowser.open


def open_game(game, *rest, **more):
    """These programs open the game with whatever the computer uses for such files. That should be our BizHawk."""
    if not os.path.isfile(game):
        return browse(game, *rest, **more)
    process = subprocess.Popen([*emulator["command"], f"--lua={Utils.local_path('data', 'lua', script)}", os.path.realpath(game)],
                               cwd=emulator["folder"], env={**os.environ, **emulator["env"]}, stdin=subprocess.DEVNULL)

    def wait():
        process.wait()
        os._exit(0)  # the player closed the game, so there is nothing left to connect
    threading.Thread(target=wait, daemon=True).start()
    return True


if __name__ == "__main__":
    webbrowser.open = open_game
    component = next(c for c in components if c.display_name == name)
    arguments = [patch, "--connect", address, "--nogui"]
    if component.func:
        component.func(*arguments)
    else:
        sys.argv = [component.script_name, *arguments]
        runpy.run_path(Utils.local_path(f"{component.script_name}.py"), run_name="__main__")
