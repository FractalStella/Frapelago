"""Opens a GameCube or Wii game in Dolphin, together with the add-on's own Archipelago program."""
import json
import logging
import multiprocessing
import os
import subprocess
import sys
import threading
import time

patch, address, files, emulator, name, disc = sys.argv[1:7]
files, emulator = json.loads(files), json.loads(emulator)
sys.argv = [sys.argv[0]]
# On Linux, a program may only look into another one's memory if it opened it. So Dolphin has to be opened from here.
os.environ["DME_DOLPHIN_PROCESS_NAME"] = os.path.basename(emulator[0])

import psutil  # noqa: E402
import settings  # noqa: E402
from worlds.LauncherComponents import components  # noqa: E402

DISCS = (".iso", ".gcm", ".ciso", ".rvz", ".wbfs", ".gcz", ".wia", ".elf", ".dol")
Popen = subprocess.Popen
all_processes = psutil.process_iter
opened = set()


def point_at_dolphin(group):
    """Every add-on has its own name for the setting that says where Dolphin is."""
    for key, kind in {k: v for c in reversed(type(group).__mro__) for k, v in getattr(c, "__annotations__", {}).items()}.items():
        value = group.__dict__.get(key, getattr(type(group), key, None))  # asking the group itself opens a window
        if isinstance(value, settings.Group):
            point_at_dolphin(value)
        elif key in ("dolphin_path", "executable_path") or getattr(value, "is_exe", False) or getattr(kind, "is_exe", False):
            setattr(group, key, type(value)(emulator[0]) if isinstance(value, settings.Path) else emulator[0])
        elif key in ("auto_open", "auto_start", "rom_start"):
            setattr(group, key, True)


class OurDolphin(Popen):
    """Whichever way a program opens the game, it's with our Dolphin and this game's own saves."""
    def __init__(self, args, *rest, **more):
        words = [args] if isinstance(args, (str, os.PathLike)) else list(args)
        words = [os.fspath(w) if isinstance(w, os.PathLike) else str(w) for w in words]
        games = [w.removeprefix("--exec=") for w in words[1:]]
        game = next((g for g in games if g.lower().endswith(DISCS) and os.path.isfile(g)), None)
        ours = words[0] == emulator[0]
        if ours or game and "dolphin" in os.path.basename(words[0]).lower():
            args = [*emulator, *([f"--exec={os.path.realpath(game)}"] if game else [])]
            print("opening", args, flush=True)
            super().__init__(args, stdin=subprocess.DEVNULL)
            opened.add(self.pid)
            threading.Thread(target=self.close_too, daemon=True).start()
        else:
            super().__init__(args, *rest, **more)

    def close_too(self):
        self.wait()
        os._exit(0)  # the player closed Dolphin, so there is nothing left to connect


def open_when_made():
    """Open the player's own version once it's there and has stopped growing."""
    made, size, since = os.path.splitext(patch)[0] + ".iso", 0, time.time()
    while not opened:
        time.sleep(2)
        now = os.path.getsize(made) if os.path.isfile(made) else 0
        if now != size:
            size, since = now, time.time()
        elif size and time.time() - since > 10:
            subprocess.Popen([emulator[0], made])


def without_others(*rest, **more):
    """Many programs don't open the game if they see a Dolphin, and a file manager on Linux has that name too."""
    for process in all_processes(*rest, **more):
        try:
            if "dolphin" in process.name().lower() and process.pid not in opened:
                continue
        except psutil.Error:
            pass
        yield process


class Here:
    """Many programs open themselves in a process of their own, where our changes would be gone."""
    waiting = []

    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, **_):
        self.run = lambda: target(*args, **(kwargs or {}))

    def start(self):
        self.waiting.append(self.run)

    def join(self, *_):
        pass


def start(component, arguments):
    Here.waiting.clear()
    real, multiprocessing.Process = multiprocessing.Process, Here
    try:
        component.func(*arguments)
    finally:
        multiprocessing.Process = real
    for run in Here.waiting:
        run()


if __name__ == "__main__":
    chosen = settings.get_settings()
    for setting, file in files.items():
        group, key = setting.rsplit(".", 1)
        if group in chosen:
            setattr(chosen[group], key, file)
            point_at_dolphin(chosen[group])
    component = next(c for c in components if c.display_name == name)
    subprocess.Popen = OurDolphin
    psutil.process_iter = without_others
    if disc == "made":
        threading.Thread(target=open_when_made, daemon=True).start()
    elif disc:
        subprocess.Popen([emulator[0], disc])
    link = [f"archipelago://{address}"]
    ways = [["--connect", address], link, []]
    if component.supports_uri:
        ways.insert(0, link)
    if patch and component.handles_file(patch):
        ways = [[patch, "--connect", address], [patch], *ways]
    for arguments in ways:
        began = time.time()
        try:
            start(component, arguments)
            break
        except (SystemExit, TypeError, ValueError, NotImplementedError) as error:
            # 2 means it didn't understand what we asked. Once it has been open for a while, it did.
            if isinstance(error, SystemExit) and error.code != 2 or time.time() - began > 15 or arguments == []:
                raise
            logging.warning("%s doesn't take %s: %r", name, arguments, error)
