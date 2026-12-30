"""Puts this player's Monster Hunter World in the game's folder. The mod's own program makes it, the first time."""
import os
import shutil
import subprocess
import sys

own, game = sys.argv[1:]
made, there = os.path.join(own, "nativePC"), os.path.join(game, "nativePC")


def files():
    return {os.path.join(folder, name) for folder, _, names in os.walk(there) for name in names}


if os.path.isdir(made):
    shutil.copytree(made, there, dirs_exist_ok=True)
else:
    before = files()
    folder = os.path.join(own, "MHWGenerator")
    subprocess.run([os.path.join(folder, "ArchipelagoGenerator.exe")], cwd=folder, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    for file in files() - before:
        kept = os.path.join(made, os.path.relpath(file, there))
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copy2(file, kept)
