"""Opens a Super Nintendo game in BizHawk and connects it. Archipelago reads these games through a program called SNI."""
import asyncio
import json
import logging
import os
import shutil
import subprocess
import sys
import threading

patch, address, files, emulator, archive, page = sys.argv[1:7]
files, emulator = json.loads(files), json.loads(emulator)
sys.argv = [sys.argv[0], "--nogui", "--connect", address]

sni = os.path.splitext(archive)[0].removesuffix(".tar") + "-unpacked"
if not os.path.isdir(sni):
    shutil.rmtree(sni + ".part", ignore_errors=True)
    shutil.unpack_archive(archive, sni + ".part")
    os.rename(sni + ".part", sni)
while len(os.listdir(sni)) == 1:  # everything sits in one more folder
    sni = os.path.join(sni, os.listdir(sni)[0])

import settings  # noqa: E402
import Patch  # noqa: E402
import SNIClient  # noqa: E402
import Utils  # noqa: E402

for setting, file in files.items():
    group, name = setting.rsplit(".", 1)
    if group in settings.get_settings():
        setattr(settings.get_settings()[group], name, file)

Utils.init_logging("SNIClient", exception_logger="Client")
game = Patch.create_rom_file(patch)[1] if patch else next(iter(files.values()))

program = os.path.join(sni, "sni.exe" if sys.platform == "win32" else "sni")
helper = subprocess.Popen([program], cwd=sni, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
SNIClient.launch_sni = lambda: None
process = subprocess.Popen([*emulator["command"], f"--lua={os.path.join(sni, 'lua', 'Connector.lua')}", os.path.realpath(game)],
                           cwd=emulator["folder"], env={**os.environ, **emulator["env"]}, stdin=subprocess.DEVNULL)


def wait():
    process.wait()
    helper.terminate()
    os._exit(0)  # the player closed the game, so there is nothing left to connect


threading.Thread(target=wait, daemon=True).start()
logging.info("Playing %s", game)
if page:
    import webbrowser
    webbrowser.open(page.replace("{address}", address.rpartition("@")[2]))
    threading.Event().wait()
asyncio.run(SNIClient.main())
