"""What the other scripts here share: opening a game's own Archipelago program, connected if it lets us."""
import logging
import multiprocessing
import runpy
import sys
import time


class Here:
    """Many programs open themselves in a process of their own, where our changes would be gone, and where we can't see
    that they didn't understand us."""
    waiting = []

    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, **_):
        self.run = lambda: target(*args, **(kwargs or {}))

    def start(self):
        self.waiting.append(self.run)

    def join(self, *_):
        pass


def load():
    """Load all add-ons. Some ask for a file while they do, before we could tell them, or although nobody plays them."""
    import settings
    before, settings.no_gui = settings.no_gui, True
    try:
        import frapelago_mend
        import worlds  # noqa: F401
        frapelago_mend.settle()
    finally:
        settings.no_gui = before


def start(component, arguments):
    if not component.func:
        import Utils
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


def open_connected(name, address, patch=""):
    """Its author decides which ways of asking the program knows."""
    load()
    from worlds.LauncherComponents import components
    component = next(c for c in components if c.display_name == name)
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
