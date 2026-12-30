"""Opens everything a game needs, in order, and connects its Archipelago program. The plan is made in recipe.rs."""
import asyncio
import importlib
import inspect
import json
import os
import subprocess
import sys
import threading
import time

with open(sys.argv[1], encoding="utf-8") as file:
    plan = json.load(file)
sys.argv = [sys.argv[0]]

import frapelago_open  # noqa: E402
import settings  # noqa: E402

Popen = subprocess.Popen
opened = []
emulator = plan["emulator"]


def answer(chosen, path, value):
    """Fill in one of Archipelago's settings, so its program doesn't ask for it."""
    group, key = path.rsplit(".", 1)  # some groups have a dot in their name
    chosen = getattr(chosen, group)
    kind = getattr(type(chosen), "__annotations__", {}).get(key)
    if kind is None and not hasattr(type(chosen), key):
        raise AttributeError(f"{type(chosen).__name__} has no {key}")
    now = chosen.__dict__.get(key, getattr(type(chosen), key, None))  # asking the group itself opens a window
    if value in ("true", "false"):
        value = value == "true"
    elif isinstance(now, settings.Path):
        value = type(now)(value)
    elif isinstance(kind, type) and issubclass(kind, settings.Path):
        value = kind(value)
    setattr(chosen, key, value)


class OurEmulator(Popen):
    """Whichever way a program opens the game, it's in the emulator we set up, with this shared game's own saves."""
    def __init__(self, args, *rest, **more):
        words = [args] if isinstance(args, (str, os.PathLike)) else list(args)
        words = [os.fspath(w) if isinstance(w, os.PathLike) else str(w) for w in words]
        game = next((w for w in words[1:] if os.path.splitext(w)[1].lower() in emulator["games"] and os.path.isfile(w)), None)
        if words[0] == emulator["command"][0] or game and emulator["name"] in os.path.basename(words[0]).lower():
            args = [*emulator["command"], *([game] if game else [])]
            print("opening", args, flush=True)
            super().__init__(args, stdin=subprocess.DEVNULL, env={**os.environ, **emulator["env"]})
            opened.append(self)
        else:
            super().__init__(args, *rest, **more)


def tell_when_connected(lines, then):
    import CommonClient
    original = CommonClient.process_server_cmd
    told = []

    async def tell(ctx, line):
        print("telling it", line, flush=True)
        if line.startswith("call:"):  # for what only has a button
            module, name = line[5:].rsplit(".", 1)
            getattr(importlib.import_module(f"worlds.{module}"), name)()
            return
        answer = ctx.command_processor(ctx)(line)
        if inspect.isawaitable(answer):
            await answer

    async def later(ctx):
        await asyncio.sleep(1)
        for line in lines:
            if not line.startswith("first:"):
                await tell(ctx, line)
                await asyncio.sleep(1)
        for step in then:
            await finished(step["wait_for"])
            opened.append(run(step))
            if plan["close_with_game"]:
                threading.Thread(target=close_with, args=(opened[-1],), daemon=True).start()

    async def ours(ctx, args):
        if args.get("cmd") == "RoomInfo" and not told:
            for line in lines:
                if line.startswith("first:"):
                    await tell(ctx, line.removeprefix("first:"))
        result = await original(ctx, args)
        if args.get("cmd") == "Connected" and not told:
            told.append(asyncio.create_task(later(ctx)))
        return result
    CommonClient.process_server_cmd = ours


async def finished(program):
    """Wait until the changed copy of a game is all there."""
    for _ in range(600):
        await asyncio.sleep(1)
        if program and os.path.isfile(program):
            folder = os.path.dirname(program)
            if time.time() - max(os.stat(os.path.join(folder, f)).st_ctime for f in os.listdir(folder)) > 4:
                return


def run(step):
    print("opening", step["command"], flush=True)
    return Popen(step["command"], cwd=step["folder"], env={**os.environ, **step["env"]}, stdin=subprocess.DEVNULL)


def say_yes():
    """Some programs ask whether they may install or update their mod. That's what the player pressed Play for. The
    same question again means that it didn't work."""
    from tkinter import messagebox
    asked = set()

    def answer(title=None, message=None, **_):
        print("asked:", title, message, flush=True)
        new = (title, message) not in asked
        asked.add((title, message))
        return new
    for name in ("askyesno", "askokcancel", "askyesnocancel"):
        setattr(messagebox, name, answer)


def close_with(process):
    began = time.time()
    process.wait()
    if time.time() - began > 20:  # otherwise it had Steam open the game, and isn't the game itself
        os._exit(0)  # the player closed the game, so there is nothing left to connect


if __name__ == "__main__":
    chosen = settings.get_settings()
    wrong = []
    for path, value in plan["settings"].items():
        try:
            answer(chosen, path, value)
        except AttributeError as error:
            wrong.append(f"no such setting: {path} {error}")
            print(wrong[-1], flush=True)
    if "FRAPELAGO_CHECK" in os.environ:  # only see whether everything it needs is there
        from worlds.LauncherComponents import components
        if plan["client"] and plan["client"] != "patch" and plan["client"] not in [c.display_name for c in components]:
            wrong.append(f"no program {plan['client']} in {[c.display_name for c in components][-6:]}")
        for line in plan["say"]:
            if line.startswith("call:"):
                getattr(importlib.import_module(f"worlds.{line[5:].rsplit('.', 1)[0]}"), line.rsplit(".", 1)[1])
        for step in plan["open"]:
            if any("frapelago_minecraft" in word for word in step["command"]) and run(step).wait():
                wrong.append("Minecraft isn't ready")
        sys.exit("; ".join(wrong) or 0)
    if plan["client"] == "patch":  # the player's own file knows how to put itself in the game
        plan["client"] = None
        if plan["patch"]:
            import worlds  # noqa: F401
            from worlds.Files import AutoPatchRegister
            handler = AutoPatchRegister.get_handler(plan["patch"])
            if handler:
                handler(plan["patch"]).patch(os.path.splitext(plan["patch"])[0])
    for step in plan["first"]:
        print("first", step["command"], flush=True)
        done = subprocess.run(step["command"], cwd=step["folder"], env={**os.environ, **step["env"]}, stdin=subprocess.DEVNULL, timeout=900)
        print("ended with", done.returncode, flush=True)
    for step in plan["open"]:
        opened.append(run(step))
    if plan["client"]:
        if plan["say"] or plan["then"]:
            tell_when_connected(plan["say"], plan["then"])
        try:
            say_yes()
        except ImportError:
            pass  # without tkinter, nothing can ask
        if emulator:
            subprocess.Popen = OurEmulator
        if opened and plan["close_with_game"]:
            threading.Thread(target=close_with, args=(opened[-1],), daemon=True).start()
        frapelago_open.open_connected(plan["client"], plan["address"], plan["patch"])
    else:
        code = [process.wait() for process in opened]
        sys.exit(code[-1] if code else 0)
