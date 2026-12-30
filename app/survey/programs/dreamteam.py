"""Makes the player's own Dream Team with the author's randomizer, and gives it to the emulator.
The author's program has a window that asks for unpacked game files. This unpacks them, and answers for the window."""
import filecmp
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

own, game, patch, mods = map(Path, sys.argv[1:5])
modules, made = own / "modules", own / "made"


def unpack(to):
    from pyctr.type.cci import CCIReader, CCISection
    from pyctr.type.ncch import NCCHReader
    with open(game, "rb") as file:
        file.seek(0x100)
        kind = file.read(4)
    if kind == b"NCSD":
        inside = CCIReader(game, assume_decrypted=True).contents[CCISection.Application]
    elif kind == b"NCCH":
        inside = NCCHReader(game, assume_decrypted=True)
    else:
        sys.exit("Mario & Luigi: Dream Team has to be a decrypted .3ds, .cci, .cxi or .app file.")
    (to / "exefs").mkdir(parents=True)
    with inside.exefs.open(".code-decompressed" if inside.exefs.decompress_code() else ".code") as code:
        (to / "exefs/code.bin").write_bytes(code.read())

    def bring(path):
        info = inside.romfs.get_info_from_path("/" + path)
        if info.type == "dir":
            (to / "romfs" / path).mkdir(parents=True, exist_ok=True)
            for name in info.contents:
                bring((path + "/" + name).strip("/"))
        else:
            with inside.romfs.open("/" + path) as file, open(to / "romfs" / path, "wb") as out:
                shutil.copyfileobj(file, out, 1 << 20)
    bring("")


class Anything:
    """Stands in for its window and what's on it, so that nothing has to be drawn. Only the answers matter."""
    def __init__(self, *_, **__):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *_, **__: None


class Answer:
    value = 0

    def __init__(self, *_, value=None, **__):
        if value is not None:
            self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Text(Answer):
    value = ""


class Choice(Anything):
    def __init__(self, _, answer, chosen=None, *__, **___):
        answer.set(chosen)


def randomize(folder):
    said = []

    class Window(Anything):
        def mainloop(self):
            sys.modules["mldtr.main"].get_folder(self)
            sys.modules["mldtr.main"].repack_ap(self)
    tk = {n: types.ModuleType(n) for n in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox")}
    for name, module in tk.items():
        module.__getattr__ = lambda name: Anything
        if name != "tkinter":
            setattr(tk["tkinter"], name.partition(".")[2], module)
    tk["tkinter"].Tk, tk["tkinter"].StringVar, tk["tkinter"].IntVar = Window, Text, Answer
    tk["tkinter"].BooleanVar = tk["tkinter"].DoubleVar = Answer
    tk["tkinter.ttk"].OptionMenu = Choice
    tk["tkinter.filedialog"].askdirectory = lambda **_: str(folder)
    tk["tkinter.filedialog"].askopenfilename = lambda **_: str(patch)
    tk["tkinter.messagebox"].showinfo = lambda title, text=None, **_: said.append(text)
    sys.modules.update(tk)
    from mldtr import main
    main()
    if said[-1:] != ["Success!"]:
        sys.exit(f"The randomizer says: {said!s}")


sys.path[:0] = [str(own / "source"), str(modules)]
if not made.is_dir():
    print("Making your game. This takes a few minutes.", flush=True)
    if not modules.is_dir():
        part = own / "modules.part"
        shutil.rmtree(part, ignore_errors=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(part), "mnllib>=0.2.3,<0.3", "pymsbmnl>=1.1,<2", "mnlscript>=0.2.5,<0.3", "pyctr>=0.7.6,<0.8"], check=True)
        os.replace(part, modules)
    work = own / "work"
    shutil.rmtree(work, ignore_errors=True)
    unpack(work / "game")
    randomize(work / "game")
    done = next(p for p in work.iterdir() if p.name != "game")
    for file in [p for p in done.rglob("*") if p.is_file()]:  # the emulator takes the rest from the game itself
        before = work / "game" / file.relative_to(done)
        if before.is_file() and filecmp.cmp(file, before, shallow=False):
            file.unlink()
    made.mkdir()
    os.replace(done, made / done.name)
    shutil.rmtree(work)
for folder in made.iterdir():
    shutil.rmtree(mods / folder.name, ignore_errors=True)
    shutil.copytree(folder, mods / folder.name)
