"""Opens a game that has its own Archipelago program and BizHawk script, from before there was one for all games."""
import asyncio
import inspect
import json
import os
import pkgutil
import runpy
import shutil
import subprocess
import sys
import threading
import webbrowser

patch, address, files, emulator, name, script, play, code, plain = sys.argv[1:10]
files, emulator = json.loads(files), json.loads(emulator)

sys.argv = [sys.argv[0], "--nogui"]  # Archipelago looks for this while it loads

import settings  # noqa: E402
import Utils  # noqa: E402
from worlds import LauncherComponents  # noqa: E402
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
    process = subprocess.Popen([*emulator["command"], *([f"--lua={Utils.local_path('data', 'lua', script)}"] if script else []), os.path.realpath(game)],
                               cwd=emulator["folder"], env={**os.environ, **emulator["env"]}, stdin=subprocess.DEVNULL)

    def wait():
        process.wait()
        os._exit(0)  # the player closed the game, so there is nothing left to connect
    threading.Thread(target=wait, daemon=True).start()
    return True


def script_for(component):
    """The script has to be where Archipelago keeps its own. Some add-ons bring it inside."""
    place = Utils.local_path("data", "lua", script)
    if os.path.isfile(script):  # we got it apart from the add-on
        shutil.copy(script, Utils.local_path("data", "lua", os.path.basename(script)))
        return os.path.basename(script)
    package = getattr(component.func, "__module__", "") or ""
    for inside in ("assets/", "", "lua/", "data/", "data/lua/", "connector/"):
        if script and package.startswith("worlds."):
            try:
                data = pkgutil.get_data(".".join(package.split(".")[:2]), inside + script)
            except OSError:
                continue
            with open(place, "wb") as file:
                file.write(data)
            break
    return script


def make_and_open(main):
    """Nintendo 64 programs change the player's game first, and only do so when they have a window. So we ask them to."""
    module = sys.modules[main.__module__]
    folder = os.path.join(os.path.abspath(play), "Archipelago")
    os.makedirs(folder, exist_ok=True)
    theirs = next(iter(files.values()))
    ours = os.path.join(folder, "game" + os.path.splitext(theirs)[1])
    shutil.copy(theirs, ours)
    Utils.open_filename = lambda *_, **__: ours
    group = settings.get_settings()[next(iter(files)).rsplit(".", 1)[0]] if next(iter(files)).rsplit(".", 1)[0] in settings.get_settings() else None
    for key, value in {"rom_path": ours, "patch_path": folder, "program_path": sys.executable, "program_args": "--lua="}.items():
        if hasattr(group, key):
            setattr(group, key, value)
    start = subprocess.Popen

    def open_with_ours(command, *rest, **more):
        if isinstance(command, list) and str(command[-1]).lower().endswith((".z64", ".n64")):
            return open_game(command[-1])
        return start(command, *rest, **more)

    for name in [n for n in sys.modules if n.startswith(".".join(main.__module__.split(".")[:2]))]:
        each = sys.modules[name]
        if hasattr(each, "open_filename"):
            each.open_filename = Utils.open_filename
        if hasattr(each, "apply_patch"):
            each.__file__ = os.path.join(folder, "part.py")  # they look for a folder called Archipelago above themselves
    started = []
    real_open = globals()["open_game"]

    def open_as_this_game(game):
        """The emulator names saves after the file, so every shared game gets its own name."""
        named = os.path.join(folder, f"game {code}{os.path.splitext(game)[1]}")
        shutil.copy(game, named)
        real_open(named)

    def once(game):
        started.append(game)
        subprocess.Popen = start
        open_as_this_game(game)
        return start([sys.executable, "-c", ""])  # they only ask whether it's still going
    globals()["open_game"] = once
    subprocess.Popen = open_with_ours
    work = getattr(module, "patch_and_run", None) or module.apply_patch
    asyncio.run(work(*([] if not inspect.signature(work).parameters else [getattr(module, "version_number", True)])))
    subprocess.Popen, globals()["open_game"] = start, real_open
    if not started:
        made = [os.path.join(folder, f) for f in os.listdir(folder) if f.endswith((".z64", ".n64")) and not f.startswith("game")]
        open_as_this_game(max(made, key=os.path.getmtime))


def run_here(main, name=None, args=()):
    if plain:
        open_game(next(iter(files.values())))
    elif hasattr(sys.modules[main.__module__], "patch_and_run") or hasattr(sys.modules[main.__module__], "apply_patch"):
        make_and_open(main)
    arguments = [*args, "--connect", address, "--nogui"]
    sys.argv = [sys.argv[0], *arguments]
    main(*(arguments if inspect.signature(main).parameters else []))


if __name__ == "__main__":
    webbrowser.open = open_game
    component = next(c for c in components if c.display_name == name)
    script = script_for(component)
    arguments = [patch, "--connect", address, "--nogui"] if patch else []
    if component.func and not patch:
        LauncherComponents.launch_subprocess = LauncherComponents.launch = run_here
        for module in list(sys.modules.values()):  # those that took it by name before we came
            if getattr(module, "__name__", "").startswith("worlds.") and hasattr(module, "launch_subprocess"):
                module.launch_subprocess = run_here
        component.func()
    elif component.func:
        component.func(*arguments)
    else:
        sys.argv = [component.script_name, *arguments]
        runpy.run_path(Utils.local_path(f"{component.script_name}.py"), run_name="__main__")
