"""Opens Bannerlord with Archipelago and what that needs turned on, the way its own launcher does it."""
import glob
import os
import re
import subprocess
import sys

game = sys.argv[1]
ids = {}
for file in glob.glob(os.path.join(glob.escape(game), "Modules", "*", "SubModule.xml")):
    found = re.search(r"<Id\s+value\s*=\s*\"([^\"]+)\"", open(file, encoding="utf-8", errors="replace").read())
    if found:
        ids[found[1].lower()] = found[1]
wanted = ["bannerlord.harmony", "bannerlord.butterlib", "bannerlord.uiextenderex", "bannerlord.mboptionscreen", "native", "sandboxcore", "birthanddeath", "sandbox", "custombattle", "storymode", "navaldlc"]
wanted += [i for i in ids if "archipelago" in i]
folder = os.path.join(game, "bin", "Win64_Shipping_Client")
subprocess.Popen([os.path.join(folder, "Bannerlord.exe"), "/singleplayer", "_MODULES_*" + "*".join(ids[w] for w in wanted if w in ids) + "*_MODULES_"], cwd=folder)
