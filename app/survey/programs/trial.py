"""Adds the saved game that Trial Mode starts from to the player's own, in a place that's free."""
import glob
import os
import shutil
import sys

own, saves = sys.argv[1:]
for folder in glob.glob(os.path.join(glob.escape(saves), "*", "")):
    free = next((n for n in range(1, 100) if not os.path.exists(os.path.join(folder, f"FFXII_{n!s:0>3}"))), None)
    if free and os.path.basename(folder.rstrip("\\/")).isdigit():
        shutil.copy2(os.path.join(own, "FFXII_001"), os.path.join(folder, f"FFXII_{free!s:0>3}"))
        open(os.path.join(own, "saved.txt"), "w").close()
