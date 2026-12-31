"""Builds the player's own Zelda's Adventure from their disc, as its author describes, and opens it.
The pictures and sounds come from the disc, so this happens on their computer, and only once."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

own, disc, name, address = Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:5]
source, java, modules = own / "source", own / "java", own / "modules"
export = source / "assets/export"
if not export.is_dir():
    if disc.suffix.lower() != ".chd":
        sys.exit("Zelda's Adventure has to be a .chd file.")
    print("Taking the pictures and sounds from your disc. This takes a while.", flush=True)
    if not modules.is_dir():
        part = own / "modules.part"
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(part), "tqdm", "pillow"], check=True)
        os.replace(part, modules)
    here = source / "za.chd"
    if not here.exists():
        shutil.copy(disc, here)
    part = source / "assets/export.part"
    shutil.rmtree(part, ignore_errors=True)
    subprocess.run([sys.executable, "scripts/build_assets.py", str(here), "--output", str(part)], cwd=source, check=True, env={**os.environ, "PYTHONPATH": str(modules)})
    os.replace(part, export)
    here.unlink()
(source / "assets/archipelago/config.json").write_text(json.dumps({"server": address, "slotName": name, "password": "", "tags": []}), encoding="utf-8")
print("Opening the game. The first time, it has to be built.", flush=True)
run = java / "bin" / ("java.exe" if os.name == "nt" else "java")
sys.exit(subprocess.run([str(run), "-cp", "gradle/wrapper/gradle-wrapper.jar", "org.gradle.wrapper.GradleWrapperMain", "lwjgl3:run", "-x", "initSubmodules", "-x", "buildAssets"],
                        cwd=source, env={**os.environ, "JAVA_HOME": str(java), "GRADLE_USER_HOME": str(own / "gradle")}).returncode)
