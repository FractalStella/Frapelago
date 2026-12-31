"""Gets a Minecraft game ready: the player's own Minecraft with the mods it needs, or a world of theirs that runs here.

`fabric`: the mods are in `mods` in the game's folder, and Minecraft's own launcher gets an entry that uses them.
`neoforge_mods`: the same, for another kind of mods.
`neoforge` and `forge`: the add-on's mod runs in a server on this computer, which the player joins with Minecraft as it is."""
import base64
import io
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

kind, shared, own, code, address, name, extra, patch = (sys.argv[1:] + [""] * 8)[:8]
shared, own = Path(shared), Path(own)
WINDOWS = os.name == "nt"
CHECK = "FRAPELAGO_CHECK" in os.environ
FOLDERS = ["~/AppData/Roaming/.minecraft"] if WINDOWS else ["~/.minecraft", "~/.var/app/com.mojang.Minecraft/.minecraft"]


def fetch(url):
    print("getting", url, flush=True)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Frapelago"}), timeout=60) as reply:
                return reply.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)


def home():
    """Where Minecraft keeps its things. It's there once its launcher was opened."""
    places = [Path(f).expanduser() for f in FOLDERS]
    found = next((p for p in places if any(p.glob("launcher_profiles*.json"))), None)
    if CHECK and not found:
        found = shared / "check"
        found.mkdir(parents=True, exist_ok=True)
        (found / "launcher_profiles.json").write_text('{"profiles": {}}')
    if not found:
        open_launcher()
        sys.exit("Open Minecraft's launcher once and sign in, then press Play again.")
    return found


def add_entry(minecraft, folder, version):
    """An entry in Minecraft's launcher with a folder of its own, so the player's other worlds and mods stay as they are."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for file in minecraft.glob("launcher_profiles*.json"):
        known = json.loads(file.read_text(encoding="utf-8"))
        known.setdefault("profiles", {})[f"frapelago-{code}"] = {
            "name": f"Frapelago {name}", "type": "custom", "created": now, "lastUsed": now, "icon": "Compass", "lastVersionId": version, "gameDir": str(folder)}
        part = file.with_suffix(".part")
        part.write_text(json.dumps(known, indent=2), encoding="utf-8")
        os.replace(part, file)


def open_launcher():
    if CHECK:
        return
    ways = [["minecraft-launcher"], ["flatpak", "run", "com.mojang.Minecraft"]]
    if WINDOWS:
        ways = [[str(Path(os.environ.get(v, "C:/")) / "Minecraft Launcher/MinecraftLauncher.exe")] for v in ("ProgramFiles(x86)", "ProgramFiles")]
        ways = [w for w in ways if os.path.isfile(w[0])] + [["explorer.exe", r"shell:AppsFolder\Microsoft.4297127D64EC6_8wekyb3d8bbwe!Minecraft"]]
    for way in ways:
        if WINDOWS or shutil.which(way[0]):
            subprocess.Popen(way, stdin=subprocess.DEVNULL)
            return
    sys.exit("Install Minecraft's own launcher first, then press Play again.")


def bring_world(folder, name, parts, resources, replace):
    """A map to play on. These are gigabytes, so they go to disk piece by piece. `replace` is what its Archipelago version changes in it."""
    to = folder / "saves" / name
    if to.is_dir():
        return
    part = folder / "getting-world"
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    for url in parts:
        print("getting", url, flush=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Frapelago"}), timeout=60) as reply:
            if CHECK:
                continue
            with open(folder / "world.zip", "wb") as file:
                shutil.copyfileobj(reply, file, 1 << 20)
        with zipfile.ZipFile(folder / "world.zip") as archive:
            archive.extractall(part)
        os.remove(folder / "world.zip")
    if not CHECK:
        (folder / "resourcepacks").mkdir(exist_ok=True)
        (folder / "resourcepacks" / f"{name}.zip").write_bytes(fetch(resources))
        inner = next(part.rglob("level.dat")).parent
        packs = inner / "datapacks"
        packs.mkdir(exist_ok=True)
        old = next(packs.glob(replace + "*"), packs / f"{replace}.zip")  # the world only knows it by this name
        new = next((own / "datapacks").glob("*.zip"))
        if old.is_dir():
            shutil.rmtree(old)
            with zipfile.ZipFile(new) as archive:
                archive.extractall(old)
        else:
            shutil.copy(new, old)
        to.parent.mkdir(exist_ok=True)
        os.replace(inner, to)
    shutil.rmtree(part, ignore_errors=True)


def fabric():
    mods = own / "mods"
    needs, had = {}, set()
    for jar in mods.glob("*.jar"):
        with zipfile.ZipFile(jar) as inside:
            about = json.loads(inside.read("fabric.mod.json"), strict=False)
        had.add(about["id"])
        needs.update(about.get("depends", {}))
    wanted = needs["minecraft"]
    version = re.search(r"\d+(\.\d+)+", wanted if isinstance(wanted, str) else wanted[0])[0]
    folder = home() / "frapelago" / code
    to = folder / "mods"
    if not to.is_dir():  # a shared game stays with the mods it was started with
        part = folder / "getting"
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(mods, part)
        for project in {*extra.split(), "fabric-api"} - had:
            ask = urllib.parse.urlencode({"game_versions": json.dumps([version]), "loaders": '["fabric"]'})
            found = json.loads(fetch(f"https://api.modrinth.com/v2/project/{project}/version?{ask}"))
            range_ = needs.get(project, "*")
            range_ = range_ if isinstance(range_, str) else range_[0]
            fits = [f for f in found if fitting(f["version_number"], range_)] or found
            file = next((f for f in fits[0]["files"] if f["primary"]), fits[0]["files"][0])
            (part / os.path.basename(file["filename"])).write_bytes(fetch(file["url"]))
        os.replace(part, to)
    loader = json.loads(fetch(f"https://meta.fabricmc.net/v2/versions/loader/{version}"))[0]["loader"]["version"]
    profile = json.loads(fetch(f"https://meta.fabricmc.net/v2/versions/loader/{version}/{loader}/profile/json"))
    entry = home() / "versions" / profile["id"] / f"{profile['id']}.json"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(json.dumps(profile), encoding="utf-8")
    if (own / "world.json").is_file():
        bring_world(folder, **json.loads((own / "world.json").read_text(encoding="utf-8")))
    add_entry(home(), folder, profile["id"])
    print("ready", version, loader, sorted(p.name for p in to.iterdir()), flush=True)
    open_launcher()


NEOFORGE = "https://maven.neoforged.net/releases/net/neoforged/neoforge/{0}/neoforge-{0}-installer.jar"


def newest_neoforge(minecraft):
    start = minecraft.removeprefix("1.") + ("" if minecraft.count(".") > 1 or not minecraft.startswith("1.") else ".0")
    listed = re.findall(r"<version>([^<]+)</version>", fetch("https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml").decode())
    mine = [v for v in listed if v.startswith(start + ".")]
    return max([v for v in mine if "-" not in v] or mine, key=number), listed


def neoforge_mods():
    """Like `fabric`, for mods made for NeoForge. Its own installer puts it in the player's Minecraft."""
    folder, mods = home() / "frapelago" / code, own / "mods"
    with zipfile.ZipFile(next(mods.glob("*.jar"))) as inside:
        version = re.search(r'modId\s*=\s*"minecraft"[^\[]*?versionRange\s*=\s*"\[([\d.]+)', inside.read("META-INF/neoforge.mods.toml").decode())[1]
    loader, _ = newest_neoforge(version)
    if not (home() / "versions" / f"neoforge-{loader}").is_dir():
        shared.mkdir(parents=True, exist_ok=True)
        (shared / "installer.jar").write_bytes(fetch(NEOFORGE.format(loader)))
        subprocess.run([java("21"), "-jar", "installer.jar", "--install-client", str(home().absolute())], cwd=shared, check=True, stdin=subprocess.DEVNULL)
    if not (folder / "mods").is_dir():  # a shared game stays with the mods it was started with
        shutil.copytree(mods, folder / "mods")
    add_entry(home(), folder, f"neoforge-{loader}")
    print("ready", version, loader, sorted(p.name for p in (folder / "mods").iterdir()), flush=True)
    open_launcher()


def number(text):
    return [int(n) for n in re.findall(r"\d+", text.split("+")[0])]


def fitting(version, wanted):
    """Whether a version such as v4.2.15 is in a range such as `>=4.2.14 <4.3.0`."""
    have = number(version)
    for sign, limit in re.findall(r"(>=|<)\s*([\d.]+)", wanted):
        if (have >= number(limit)) != (sign == ">="):
            return False
    return True


def java(version):
    folder = shared / f"java-{version}"
    exe = "java.exe" if WINDOWS else "java"
    found = next(folder.glob(f"*/bin/{exe}"), None)
    if not found:
        system, chip = "windows" if WINDOWS else "linux", "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
        packed = io.BytesIO(fetch(f"https://api.adoptium.net/v3/binary/latest/{version}/ga/{system}/{chip}/jre/hotspot/normal/eclipse"))
        part = folder.with_suffix(".part")
        shutil.rmtree(part, ignore_errors=True)
        if WINDOWS:
            zipfile.ZipFile(packed).extractall(part)
        else:
            tarfile.open(fileobj=packed).extractall(part, filter="data")
        shutil.rmtree(folder, ignore_errors=True)
        os.replace(part, folder)
        found = next(folder.glob(f"*/bin/{exe}"))
    return str(found)


def world():
    """The player's own file, with where to connect. The mod reads it when the world opens."""
    host, port = address.rsplit(":", 1)
    if zipfile.is_zipfile(patch):
        with zipfile.ZipFile(patch) as inside:
            inner = next(n for n in inside.namelist() if n.endswith((".apmc", ".apmcmeta")) or n == "data.json")
            text = inside.read(inner)
    else:
        text = Path(patch).read_bytes()
    about = json.loads(text if text.lstrip().startswith(b"{") else base64.b64decode(text))
    about.update(server=host, port=int(port))
    return about


def text_tag(kind, key, value):
    key = key.encode()
    return bytes([kind]) + struct.pack(">H", len(key)) + key + value


def server_list():
    """Minecraft's list of servers, with only ours on it."""
    def words(value):
        return struct.pack(">H", len(value.encode())) + value.encode()
    entry = text_tag(8, "name", words("Frapelago")) + text_tag(8, "ip", words("localhost")) + b"\0"
    return text_tag(10, "", text_tag(9, "servers", b"\x0a" + struct.pack(">i", 1) + entry) + b"\0")


def known_versions():
    """Which mod goes with which Minecraft. The add-on knows where its author keeps that list."""
    for file in Path(__file__).parent.glob("custom_worlds/*.apworld"):
        with zipfile.ZipFile(file) as inside:
            if f"{extra}/__init__.py" in inside.namelist():
                source = b"".join(inside.read(n) for n in inside.namelist() if n.endswith("Client.py")).decode()
                return json.loads(fetch(re.search(r'version_file_endpoint = "(https://[^"]+)"', source)[1]))
    sys.exit("This game's add-on is missing. Press Play again.")


def serve():
    """The newest that goes with this shared game, unless that one doesn't start: then what its author made it with, or the one before."""
    versions = known_versions()
    old = isinstance(versions, dict)
    if CHECK and not patch:
        about = {"client_version": versions["release"][0]["version"] if old else next(v["data"] for v in versions if v["channel"] == "release"), "world_seed": 1, "seed_name": "1", "player_name": "Fish", "player_id": 1,
                 "structures": {"Overworld Structure 1": "Village", "Overworld Structure 2": "Pillager Outpost", "Nether Structure 1": "Nether Fortress", "Nether Structure 2": "Bastion Remnant", "The End Structure": "End City"},
                 "advancement_goal": 50, "egg_shards_required": 0, "egg_shards_available": 0, "required_bosses": "ender_dragon", "server": "localhost", "port": 1}
    else:
        about = world()
    fits = [v for v in versions["release"] if v["version"] == about["client_version"]] if old else [v for v in versions if v["data"] == about["client_version"] and v["channel"] == "release"]
    chosen = own / "minecraft.json"  # a world stays with what made it, and in its folder
    if chosen.is_file():
        ways = [json.loads(chosen.read_text())]
    else:
        ways = [(found, how) for found in fits for how in ("newest", *(() if old else ("author's",)))]
    failures = []
    for found, how in ways:
        failed = serve_with(found, how, about, old, chosen)
        if not failed:
            return
        print(failed, flush=True)
        failures.append(failed)
    sys.exit(failures[0])


def serve_with(found, how, about, old, chosen):
    """Opens the world. Answers with what went wrong if it doesn't start."""
    mod = fetch(found["url"])
    if old:
        minecraft, loader = found["forge"].split("-")[0], found["forge"]
        folder, args = shared / f"forge-{loader}", f"libraries/net/minecraftforge/forge/{loader}"
        installer, how = f"https://maven.minecraftforge.net/net/minecraftforge/forge/{loader}/forge-{loader}-installer.jar", "--installServer"
    else:
        minecraft = found["minecraft"]
        loader, listed = newest_neoforge(minecraft)
        if how == "author's":
            with zipfile.ZipFile(io.BytesIO(mod)) as inside:
                wanted = re.search(r'modId\s*=\s*"neoforge"[^\[]*?versionRange\s*=\s*"\[([^",)\]]+)', inside.read("META-INF/neoforge.mods.toml").decode())
            if not wanted or wanted[1] not in listed or wanted[1] == loader:
                return "Minecraft's world didn't start. Its mod may have to be updated first."
            loader = wanted[1]
        elif how != "newest":
            loader = how
        folder, args = shared / f"neoforge-{loader}", f"libraries/net/neoforged/neoforge/{loader}"
        installer, how = NEOFORGE.format(loader), "--install-server"
    print("trying", minecraft, loader, found["url"], flush=True)
    run = java(found["java"])
    args = f"{args}/{'win' if WINDOWS else 'unix'}_args.txt"
    if not (folder / args).is_file():
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "installer.jar").write_bytes(fetch(installer))
        subprocess.run([run, "-jar", "installer.jar", how, "."], cwd=folder, check=True, stdin=subprocess.DEVNULL)
    mods, data = folder / "mods", folder / "APData"
    shutil.rmtree(mods, ignore_errors=True)
    mods.mkdir()
    (mods / os.path.basename(urllib.parse.unquote(found["url"]))).write_bytes(mod)
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir()
    (data / "save.apmc").write_bytes(base64.b64encode(json.dumps(about).encode()))
    rules = {"level-name": f"world-{code}", "server-ip": "127.0.0.1", "white-list": "false", "motd": "Frapelago", "spawn-protection": "0"}
    if about.get("set_seed", True) and about.get("world_seed") is not None:
        rules["level-seed"] = about["world_seed"]
    if about.get("world_difficulty"):
        rules["difficulty"] = about["world_difficulty"]
    (folder / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in rules.items()))
    (folder / "eula.txt").write_text("eula=true\n")  # the player was told so before they pressed Play
    shutil.rmtree(folder / "crash-reports", ignore_errors=True)
    server = subprocess.Popen([run, "-Xmx2G", f"@{args}", "nogui"], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    said = []

    def why():
        """What it says about itself when it falls over, or else its last words."""
        reports = sorted((folder / "crash-reports").glob("*.txt"), key=os.path.getmtime)
        return "\n" + (reports[-1].read_text(encoding="utf-8", errors="replace")[:1800] if reports else "".join(said[-15:]))

    def saying():
        for line in server.stdout:
            print(line, end="", flush=True)
            said.append(line)
            yield line
    try:
        for line in saying():
            if re.search(r": Done \(", line):
                break
        else:
            if not chosen.is_file():
                shutil.rmtree(folder / f"world-{code}", ignore_errors=True)  # it never was a world
            return "Minecraft's world didn't start. Press Play again." + why()
        import threading
        threading.Thread(target=lambda: [None for _ in saying()], daemon=True).start()
        minecraft_home = home()
        own_folder = minecraft_home / "frapelago" / code
        own_folder.mkdir(parents=True, exist_ok=True)
        (own_folder / "servers.dat").write_bytes(server_list())
        add_entry(minecraft_home, own_folder, minecraft)
        own.mkdir(parents=True, exist_ok=True)
        chosen.write_text(json.dumps([found, loader]))
        print("ready", minecraft, loader, flush=True)
        if CHECK:
            time.sleep(10)
            if server.poll() is not None:
                return "Minecraft's world closed right after it started." + why()
        else:
            open_launcher()
            wait_for_player(server, str(own_folder))
    finally:
        if server.poll() is None:
            try:
                server.stdin.write("stop\n")
                server.stdin.flush()
            except OSError:
                pass  # it's closing already
            try:
                server.wait(60)
            except subprocess.TimeoutExpired:
                server.kill()


def wait_for_player(server, folder):
    """The world stays open while they play, and closes a while after they closed Minecraft."""
    import psutil
    began, seen = time.time(), None
    while server.poll() is None:
        time.sleep(5)
        for process in psutil.process_iter(["cmdline"]):
            if folder in " ".join(process.info["cmdline"] or []):
                seen = time.time()
        if seen and time.time() - seen > 120 or not seen and time.time() - began > 3600:
            return


if __name__ == "__main__":
    {"fabric": fabric, "neoforge_mods": neoforge_mods}.get(kind, serve)()
