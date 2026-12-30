"""Opens a game's own Archipelago program, connected if it lets us. Its author decides which ways of asking it knows."""
import logging
import multiprocessing
import runpy
import sys
import time

name, address, patch = sys.argv[1:4]
sys.argv = [sys.argv[0]]

import Utils  # noqa: E402
from worlds.LauncherComponents import components  # noqa: E402

component = next(c for c in components if c.display_name == name)


class Here:
    """Many programs open themselves in a process of their own, where we can't see that they didn't understand us."""
    waiting = []

    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, **_):
        self.run = lambda: target(*args, **(kwargs or {}))

    def start(self):
        self.waiting.append(self.run)

    def join(self, *_):
        pass


def start(*arguments):
    if not component.func:
        sys.argv = [component.script_name, *arguments]
        runpy.run_path(Utils.local_path(f"{component.script_name}.py"), run_name="__main__")
        return
    Here.waiting.clear()
    real, multiprocessing.Process = multiprocessing.Process, Here
    try:
        component.func(*arguments)
    finally:
        multiprocessing.Process = real
    for run in Here.waiting:
        run()


if __name__ == "__main__":
    link = [f"archipelago://{address}"]
    ways = [["--connect", address], link, []]
    if component.supports_uri:
        ways.insert(0, link)
    if patch and component.handles_file(patch):
        ways = [[patch, "--connect", address], [patch], *ways]
    for arguments in ways:
        began = time.time()
        try:
            start(*arguments)
            break
        except (SystemExit, TypeError, ValueError, NotImplementedError) as error:
            # 2 means it didn't understand what we asked. Once it has been open for a while, it did.
            if isinstance(error, SystemExit) and error.code != 2 or time.time() - began > 15 or arguments == []:
                raise
            logging.warning("%s doesn't take %s: %r", name, arguments, error)
