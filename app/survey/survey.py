"""Finds out, for every game on the community's list, what its author publishes and whether it works with our Archipelago.

  survey.py fetch WORK 0/12       needs GH_TOKEN: downloads add-ons, lists published files, reads guides
  survey.py look WORK AP PYTHON   no secrets from here on: loads each add-on, and creates a game with it
  survey.py show WORK             prints the results in a form that survives a log
"""
import base64
import collections
import concurrent.futures
import difflib
import glob
import gzip
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = ("BepInEx", "MelonLoader", "UE4SS", "Harmony", "tModLoader", "SMAPI", "Forge", "NeoForge", "Fabric", "Thunderstore", "r2modman",
         "Steam Workshop", "Workshop", "BizHawk", "SNI", "Dolphin", "PCSX2", "DuckStation", "RetroArch", "mGBA", "melonDS", "Citra", "Azahar",
         "Ryujinx", "Cemu", "RPCS3", "PPSSPP", "Xenia", "Proton", "Wine", "Linux", "GameMaker", "UndertaleModTool", "xdelta", "Universal Tracker",
         "Text Client", "Godot", "Everest", "Reloaded", "Cheat Engine", "Nexus", "Mod Engine", "Lumafly", "Scarab", "OWML", "Balatro", "Lovely")


def get(url, api=False):
    headers = {"User-Agent": "frapelago-survey"}
    if api:
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    for wait in (2, 10, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as error:
            if error.code in (404, 451) or wait is None:
                raise
        except OSError:
            if wait is None:
                raise
        time.sleep(wait)


def repo(url):
    m = re.match(r"https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+)", url or "")
    return f"{m[1]}/{m[2].removesuffix('.git')}" if m else None


def itch(page):
    """The files on an itch.io page that anyone may have for free, the way the page's own Download button gives them out."""
    http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    http.addheaders = [("User-Agent", "frapelago-survey")]
    first = http.open(page, timeout=60)
    page, text = first.url.rstrip("/"), first.read().decode()
    token = html.unescape(re.search(r'name="csrf_token" value="([^"]+)"', text)[1])

    def ask(url):
        told = json.loads(http.open(url, urllib.parse.urlencode({"csrf_token": token}).encode(), timeout=60).read())
        if "url" not in told:
            raise RuntimeError(told)
        return told["url"]
    source = "view_game"
    if "data-upload_id" not in text:  # it asks for a tip first
        listed = ask(f"{page}/download_url")
        text = http.open(listed, timeout=60).read().decode()
        key = listed.split("/download/", 1)[1]
        found = re.search(r'name="csrf_token" value="([^"]+)"', text)
        print("ITCH KEY", re.sub(r"[A-Za-z]", "a", re.sub(r"[0-9]", "0", key)), found and html.unescape(found[1]) == token, re.findall(r"I\.\w+\([^)]{0,300}", text), flush=True)
        for source, token in ((s, t) for t in dict.fromkeys((html.unescape(found[1]) if found else token, token)) for s in (
                "game_download&key=" + key, "game_download&key=" + urllib.parse.quote(urllib.parse.unquote(key), safe=""), "game_download", "view_game&key=" + key, "view_game")):
            try:
                ask(f"{page}/file/{re.search('data-upload_id=.([0-9]+)', text)[1]}?source={source}&as_props=1&after_download_lightbox=true")
                print("ITCH WORKS", re.sub(r"=.*", "", source), flush=True)
                break
            except RuntimeError as e:
                print("ITCH SAYS", source.split("=")[0], e, flush=True)
    files = []
    for part in text.split('data-upload_id="')[1:]:
        name = re.search(r'title="([^"]+)" class="name"|class="name" title="([^"]+)"', part)
        name = html.unescape(name[1] or name[2]) if name else ""
        print("ITCH", page, part[:part.index('"')], name, flush=True)
        name += ".apworld" * ("apworld" in name.lower() and not name.endswith(".apworld"))
        if name.endswith((".apworld", ".zip")):
            files.append({"name": name, "size": 0, "browser_download_url": ask(f"{page}/file/{part[:part.index(chr(34))]}?source={source}&as_props=1&after_download_lightbox=true")})
    return [{"tag_name": "", "prerelease": False, "published_at": "", "assets": files}]


def releases_of(url):
    """A project's releases, in GitHub's words, wherever it is hosted."""
    if ".itch.io/" in url:
        return url, itch(url)
    if repo(url):
        found = []
        for page in range(1, 9):  # some authors keep many games in one place
            found += json.loads(get(f"https://api.github.com/repos/{repo(url)}/releases?per_page=50&page={page}", api=True))
            if len(found) < 50 * page:
                break
        return repo(url), found
    m = re.match(r"https://gitlab\.com/([^/]+/[^/]+)", url)
    if m:
        found = json.loads(get(f"https://gitlab.com/api/v4/projects/{urllib.parse.quote(m[1], safe='')}/releases"))
        return url, [{"tag_name": r["tag_name"], "prerelease": False, "published_at": r["released_at"], "assets": [
            {"name": a["name"], "size": 0, "browser_download_url": a["direct_asset_url"]} for a in r["assets"]["links"]]} for r in found]
    m = re.match(r"(https://[^/]+(?:/git)?)/([\w.-]+/[\w.-]+)/releases", url)  # Codeberg and the like
    base = f"{m[1]}/api/v1/repos/{m[2]}"
    return base, json.loads(get(f"{base}/releases?limit=30"))


def guide(url):
    """The text of a guide on GitHub."""
    m = re.match(r"https?://(?:www\.)?github\.com/([^/]+/[^/]+)/(?:blob|tree)/([^?#]+)", url or "")
    if m and re.search(r"\.(md|txt)$", m[2]):
        return get(f"https://raw.githubusercontent.com/{m[1]}/{m[2]}").decode(errors="replace")
    if repo(url):
        return get(f"https://raw.githubusercontent.com/{repo(url)}/HEAD/README.md").decode(errors="replace")
    return ""


def plain(name):
    """A file's name without its version."""
    return re.sub(r"[-_. ]*v?\d+(?:[._-]\d+)+[\w.-]*$|[-_ ]v\d+$", "", name.removesuffix(".apworld")).lower()


def fits(name, title):
    """How well a file's name fits a game's title. Many are initials: mmx3 is Mega Man X3."""
    name, words = re.sub(r"[^a-z0-9]", "", plain(name)), re.findall(r"[a-z]+|\d+", title.lower())
    initials = "".join(w if w.isdigit() else w[0] for w in words)
    return max(difflib.SequenceMatcher(None, name, other).ratio() for other in ("".join(words), initials, initials[:len(name)]))


def tidy(addon):
    """The add-on's inner folder. Zips made on some Windows tools have backslashes in them, which Python can't load."""
    with zipfile.ZipFile(addon) as archive:
        names = archive.namelist()
        if any("\\" in n for n in names):
            with zipfile.ZipFile(addon + ".new", "w", zipfile.ZIP_DEFLATED) as new:
                for name in names:
                    if not name.endswith(("\\", "/")):
                        new.writestr(name.replace("\\", "/"), archive.read(name))
            os.replace(addon + ".new", addon)
            return tidy(addon)
        inner = [n for n in names if n.endswith(".apworld")]
        if inner and not any(n.endswith("/__init__.py") for n in names):  # packed once more
            inside = archive.read(inner[0])
            open(addon, "wb").write(inside)
            return tidy(addon)
    try:
        return min((n for n in names if n.endswith("/__init__.py")), key=len).split("/")[0]
    except ValueError:
        raise RuntimeError(f"no add-on in it, but {names[:20]}")


def contents(name, bytes):
    """What's in an archive, to know what to do with it."""
    with tempfile.TemporaryDirectory() as there:
        open(f"{there}/file", "wb").write(bytes)
        listed = subprocess.run(["7z", "l", "-ba", "-slt", f"{there}/file"], capture_output=True, text=True, errors="replace").stdout
    names = [n.replace("\\", "/") for n in re.findall(r"^Path = (.*)$", listed, re.M)]
    return list(dict.fromkeys("/".join(n.split("/")[:3]) + ("/..." if n.count("/") > 2 else "") for n in sorted(names, key=lambda n: (n.count("/"), n))))


def ask(other):
    """Print what a project publishes, and with a # the texts in it by such a name. For working out a recipe by hand."""
    other, _, show = other.partition("#")
    found = releases_of(f"https://github.com/{other}")[1]
    print("ALSO", other, json.dumps([[r["tag_name"], [a["name"] for a in r["assets"]][:12]] for r in found[3:40]]), flush=True)
    for release in found[:3]:
        for asset in release["assets"]:
            packed = asset["name"].lower().endswith((".zip", ".7z", ".rar", ".exe")) and asset["size"] < 150e6 and release["tag_name"]
            bytes = get(asset["browser_download_url"]) if packed else b""
            names = contents(asset["name"], bytes) if packed else []
            if other == "newman55/unity-mod-manager":
                with zipfile.ZipFile(io.BytesIO(bytes)) as archive:
                    known = next(archive.read(n).decode(errors="replace") for n in archive.namelist() if n.endswith("UnityModManagerConfig.xml"))
                print("KNOWN", re.findall(r"(?s)<GameInfo Name=.Derail.*?</GameInfo>", known), flush=True)
            for text in names if show and asset["name"].endswith(".zip") else []:
                if re.fullmatch(show, text):
                    with zipfile.ZipFile(io.BytesIO(bytes)) as archive:
                        print("SAYS", other, release["tag_name"], text, json.dumps(archive.read(text).decode(errors="replace")[:12000]), flush=True)
            print("ASKED", other, release["tag_name"], asset["name"], asset["size"], len(names), json.dumps(names[:250]), flush=True)


def fetch(work, part):
    import mods  # only this step needs it
    part, parts = map(int, part.split("/"))
    # What we found out since about where a game is. Only these are looked at again, because the rest takes hours.
    links = json.load(open(f"{HERE}/links.json"))
    games = [{**g, **links[g["game"]], "game": g["game"]} for g in json.load(open(f"{HERE}/games.json")) if g["game"] in links or not links][part::parts]
    releases = {}
    for other in json.load(open(f"{HERE}/ask.json"))[part::parts]:
        try:
            ask(other)
        except Exception as error:
            print("ASKED", other, repr(error), flush=True)
    for number, game in enumerate(games):
        folder = f"{work}/{number:03}"
        os.makedirs(folder)
        told = {**game, "repos": {}, "addons": {}, "fetch_errors": []}
        def add(link, name, tag, bytes, inside=None):
            key = plain(name)
            if key not in told["addons"]:
                path = f"{folder}/{len(told['addons'])}"
                os.makedirs(path)
                open(f"{path}/addon", "wb").write(bytes)
                told["addons"][key] = {"repo": link, "file": name, "tag": tag, "path": path, **({"inside": inside} if inside else {})}

        def look_inside(link, release, asset):
            bytes = get(asset["browser_download_url"])
            with zipfile.ZipFile(io.BytesIO(bytes)) as archive:
                for name in archive.namelist():
                    if name.endswith(".apworld"):
                        add(link, os.path.basename(name), release["tag_name"], archive.read(name), inside=asset["name"])

        if game.get("source", "").startswith("vintagestory:"):
            try:
                releases_there = json.loads(get("https://mods.vintagestory.at/api/mod/" + game["source"].partition(":")[2]))["mod"]["releases"]
                file = next(r["mainfile"] for r in releases_there if not r.get("retracted"))
                with zipfile.ZipFile(io.BytesIO(get(file))) as archive:
                    print("VINTAGE STORY", file, archive.namelist(), archive.read("modinfo.json").decode()[:600], flush=True)
                    add(game["source"], game["inside"], "", archive.read(game["inside"]), inside=file.rpartition("/")[2])
            except Exception as error:
                told["fetch_errors"].append(f"{game['source']}: {error!r}")
        elif game.get("source"):
            link = f"https://github.com/{game['source']}/archive/{'refs/heads/' + game['branch'] if game.get('branch') else 'HEAD'}.zip"
            link = game["source"][1:] if game["source"].startswith("=") else link
            try:
                name, path = game["inside"].split("=")
                packed, bytes = io.BytesIO(), get(link)
                if link.endswith(".7z"):
                    with tempfile.TemporaryDirectory() as there:
                        open(f"{there}/all.7z", "wb").write(bytes)
                        subprocess.run(["7z", "x", f"-o{there}/all", f"{there}/all.7z"], check=True, stdout=subprocess.DEVNULL)
                        bytes = open(shutil.make_archive(f"{there}/made", "zip", f"{there}/all"), "rb").read()
                with zipfile.ZipFile(io.BytesIO(bytes)) as archive, zipfile.ZipFile(packed, "w") as made:
                    for file in archive.namelist():
                        inner = file.partition("/")[2]
                        if inner.lower().startswith(path.lower()) and len(inner) > len(path):
                            made.writestr(f"{name}/{inner[len(path):]}", archive.read(file))
                add("=" + link, f"{name}.apworld", "", packed.getvalue(), inside=game["inside"])
            except Exception as error:
                told["fetch_errors"].append(f"{link}: {error}")
        direct = game.get("download", "")
        if direct.endswith(".apworld"):
            try:
                add(direct, os.path.basename(direct), "", get(direct.replace("/blob/", "/raw/")))
            except Exception as error:
                told["fetch_errors"].append(f"{direct}: {error}")
        for link in dict.fromkeys(u for u in (game.get("download"), game.get("guide")) if u and (repo(u) or "/releases" in u or "gitlab" in u or ".itch.io/" in u)):
            if game.get("core") or (repo(link) or "").lower() == "archipelagomw/archipelago" or repo(link) in told["repos"]:
                continue
            try:
                at = repo(link) or link
                if at not in releases:
                    releases[at] = releases_of(link)
                name, found = releases[at]
            except Exception as error:
                told["fetch_errors"].append(f"{link}: {error}")
                continue
            told["repos"][name] = [{"tag": r["tag_name"], "pre": r["prerelease"], "date": (r["published_at"] or "")[:10],
                                    "files": [[a["name"], a["size"]] for a in r["assets"]][:40]} for r in found[:6]]
            ordered = sorted(found, key=lambda r: r["prerelease"])
            newest = {}
            for release in ordered:
                for asset in release["assets"]:
                    if asset["name"].endswith(".apworld") and asset["size"] < 150e6:
                        newest.setdefault(plain(asset["name"]), (release, asset))
            for release, asset in sorted(newest.values(), key=lambda r: -fits(r[1]["name"], game["game"]))[:6]:
                try:
                    add(name, asset["name"], release["tag_name"], get(asset["browser_download_url"]))
                except Exception as error:
                    told["fetch_errors"].append(f"{asset['name']}: {error}")
            for release in ordered[:3] if not told["addons"] else []:  # some put it in a zip with everything else
                for asset in release["assets"]:
                    if asset["name"].endswith(".zip") and asset["size"] < 300e6:
                        try:
                            look_inside(name, release, asset)
                        except Exception as error:
                            told["fetch_errors"].append(f"{asset['name']}: {error}")
                if told["addons"]:
                    break
        try:
            search = re.sub(r"\(.*?\)|\[.*?\]", "", game["game"]).strip()
            shop = json.loads(get("https://store.steampowered.com/api/storesearch/?cc=us&l=english&term=" + urllib.parse.quote(search)))
            letters = lambda name: re.sub(r"[^a-z0-9]", "", name.lower())
            told["shop"] = [[i["id"], i["name"]] for i in shop.get("items", []) if i.get("type") == "app"][:6]
            told["steam_id"] = next((i for i, name in told["shop"] if letters(name) == letters(search)), None)
        except Exception as error:
            told["fetch_errors"].append(f"steam: {error!r}")
        try:
            text = guide(game.get("guide")) or guide(game.get("download"))
            told["words"] = {w: n for w in WORDS if (n := len(re.findall(rf"\b{re.escape(w)}\b", text, re.I)))}
            told["steam"] = list(dict.fromkeys(re.findall(r"store\.steampowered\.com/app/(\d+)", text)))[:5]
            told["mentioned"] = list(dict.fromkeys(repo(u) for u in re.findall(r"https?://github\.com/[\w.-]+/[\w.-]+", text)))[:12]
            told["length"] = len(text)
            told["mods"] = []
            for owner, name in list(dict.fromkeys(re.findall(r"thunderstore\.io/(?:c/[\w-]+/p|package)/([\w-]+)/([\w-]+)", text + " " + str(game.get("download")))))[:6]:
                try:
                    package = json.loads(get(f"https://thunderstore.io/api/experimental/package/{owner}/{name}/"))
                    mod = mods.inspect(f"{name}.zip", get(package["latest"]["download_url"])) or {"file": f"{name}.zip", "nothing": True}
                    told["mods"].append({"thunderstore": f"{owner}/{name}", "tag": package["latest"]["version_number"], "needs": package["latest"]["dependencies"], **mod})
                except Exception as error:
                    told["fetch_errors"].append(f"{owner}/{name}: {error!r}")
            sources = [found for name, found in releases.values() if name in told["repos"]]
            if told["words"].get("BepInEx") or told["words"].get("MelonLoader"):
                # The mod is often a project of its own, which the guide links to.
                for other in told["mentioned"]:
                    if other not in told["repos"] and not re.search(r"(?i)^(bepinex|lavagang|archipelagomw|black-sliver)/|tracker|/(MelonLoader|BepInEx)", other) and len(sources) < 5:
                        try:
                            if other not in releases:
                                releases[other] = releases_of(f"https://github.com/{other}")
                            sources.append(releases[other][1])
                        except Exception as error:
                            told["fetch_errors"].append(f"{other}: {error}")
            for found in sources:
                own = [(r, [a for a in r["assets"] if a["name"].lower().endswith((".zip", ".dll")) and a["size"] < 200e6
                            and not re.search(r"(?i)tracker|^archipelago[_.]\d|^setup|linux|source", a["name"])]) for r in sorted(found, key=lambda r: r["prerelease"])]
                for release, assets in [(r, a) for r, a in own if a][:1 if len(found) < 60 else 0]:
                    for asset in assets[:8]:
                        try:
                            mod = mods.inspect(asset["name"], get(asset["browser_download_url"]))
                            if mod:
                                told["mods"].append({"repo": next(k for k, v in releases.items() if v[1] is found), "tag": release["tag_name"], **mod})
                        except Exception as error:
                            told["fetch_errors"].append(f"{asset['name']}: {error!r}")
        except Exception as error:
            told["fetch_errors"].append(f"guide: {error}")
        for link in game.get("also", []):  # add-ons it builds on
            open(f"{folder}/{os.path.basename(link)}", "wb").write(get(link))
        json.dump(told, open(f"{folder}/told.json", "w"))
        print(game["game"], list(told["addons"]), told["fetch_errors"], flush=True)


def run(command, folder, seconds):
    env = {"PATH": os.environ["PATH"], "HOME": folder, "SKIP_REQUIREMENTS_UPDATE": "1", "PYTHONUTF8": "1", "QT_QPA_PLATFORM": "offscreen", "PYTHONOPTIMIZE": "1"}
    try:
        done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=seconds)
        return done.returncode, done.stdout[-3000:] + done.stderr
    except subprocess.TimeoutExpired:
        return -1, "took too long"


def inspect(ap, python, addon=None, game=None):
    """Load it in its own copy of Archipelago, then create a one-player game with the default settings."""
    with tempfile.TemporaryDirectory() as home:
        home += "/ap"
        shutil.copytree(ap, home, copy_function=os.link)
        os.makedirs(f"{home}/custom_worlds", exist_ok=True)
        os.makedirs(f"{home}/logs", exist_ok=True)
        os.makedirs(f"{home}/output", exist_ok=True)
        for hook in ("mend", "crosswords", "advancements", "create", "open", "client"):  # as the launcher does
            shutil.copy(f"{HERE}/../hooks/{hook}.py", f"{home}/frapelago_{hook}.py")
        if addon:
            # Archipelago only loads an add-on whose file is named after the folder inside it.
            addon["folder"] = tidy(f"{addon['path']}/addon")
            shutil.copy(f"{addon['path']}/addon", f"{home}/custom_worlds/{addon['folder']}.apworld")
            for other in glob.glob(f"{os.path.dirname(addon['path'])}/*.apworld"):
                shutil.copy(other, f"{home}/custom_worlds")
        code, said = run([python, f"{HERE}/look.py", f"{home}/look.json"] + ([game] if game else []), home, 240)
        if not os.path.exists(f"{home}/look.json"):
            return {"broken": said[-900:]}
        report = json.load(open(f"{home}/look.json"))
        if report.get("failed") or not report["worlds"]:
            errors = [line for line in said.splitlines() if re.match(r"\w*(Error|Exception|Warning)\b", line)]
            report["why"] = errors[-4:] or said[-500:]
        for world in report["worlds"]:
            os.makedirs(f"{home}/in", exist_ok=True)
            shutil.rmtree(f"{home}/out", ignore_errors=True)
            os.makedirs(f"{home}/out")
            json.dump({"name": "Player", "game": world["game"], world["game"]: {}}, open(f"{home}/in/a.yaml", "w"))
            start, said = time.time(), ""
            for world["tries"] in range(1, 5):  # items are placed at random, and now and then they don't fit
                if world["tries"] == 4 or "non-" in said:  # some can only share what they have with others
                    json.dump({"name": "Friend", "game": "Subnautica", "Subnautica": {}}, open(f"{home}/in/b.yaml", "w"))
                    world["needs_others"] = True
                code, said = run([python, "frapelago_create.py", "{}", "--player_files_path", f"{home}/in", "--outputpath", f"{home}/out"], home, 400)
                if "FillError" not in said and ("non-" not in said or world.get("needs_others")):
                    break
            made = glob.glob(f"{home}/out/*.zip")
            world["seconds"] = round(time.time() - start)
            world["made"] = bool(made) and code == 0
            if made:
                world["output"] = [re.sub(r"AP_\d+", "AP", n) for n in zipfile.ZipFile(made[0]).namelist()][:8]
                zipfile.ZipFile(made[0]).extractall(f"{home}/out")
                clients = [c["name"] for c in report.get("components") or [] if ("CLIENT" in c["type"] or "lient" in c["name"]) and (not c["game"] or c["game"] == world["game"])]
                world["helpers"] = [helper(home, python, c, world["game"], glob.glob(f"{home}/out/*")) for c in clients[:2]]
            if os.path.exists(f"{home}/in/b.yaml"):
                os.remove(f"{home}/in/b.yaml")
            if not world["made"]:
                lines = [line for line in said.splitlines() if line.strip() and "Press enter" not in line and "EOFError" not in line and "atexit" not in line and "EOF when" not in line]
                world["why"] = [line[:300] for line in lines if re.match(r"\s*[\w.]*(Error|Exception|Fail\w*)\b", line)][-3:] or lines[-3:]
        return report


def helper(home, python, component, game, made):
    """Open a game's own Archipelago program the way the launcher does, and see how far it gets without the game."""
    port = 20000 + int(home.split("/")[-2].encode().hex(), 16) % 40000
    log = {"env": {"PATH": os.environ["PATH"], "HOME": home, "SKIP_REQUIREMENTS_UPDATE": "1", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
                   "PYTHONOPTIMIZE": "1", "DISPLAY": os.environ.get("DISPLAY", ""), "XAUTHORITY": os.environ.get("XAUTHORITY", ""), "LIBGL_ALWAYS_SOFTWARE": "1", "SDL_AUDIODRIVER": "dummy", "BROWSER": "true"},
           "cwd": home, "stdin": subprocess.DEVNULL, "stderr": subprocess.STDOUT, "start_new_session": True}
    patch = next((n for n in made if not n.endswith((".archipelago", ".txt")) and not re.fullmatch(r"AP_\d+\.zip", os.path.basename(n))), "")
    with open(f"{home}/server.log", "w") as server_log, open(f"{home}/client.log", "w") as client_log:
        server = subprocess.Popen([python, "MultiServer.py", next(n for n in made if n.endswith(".archipelago")), "--port", str(port)], stdout=server_log, **log)
        time.sleep(8)
        client = subprocess.Popen([python, "frapelago_client.py", component, f"Player:None@localhost:{port}", patch], stdout=client_log, **log)
        for _ in range(50):
            time.sleep(1)
            if "has joined" in open(f"{home}/server.log", errors="replace").read() or client.poll() is not None:
                break
    said = open(f"{home}/client.log", errors="replace").read()
    result = ("joined" if "has joined" in open(f"{home}/server.log", errors="replace").read() else "reached the server" if "Room Information" in said
              else "open" if client.poll() is None else "closed")
    for process in (client, server):
        try:
            os.killpg(process.pid, 9)
        except ProcessLookupError:
            pass
        process.wait()
    lines = [line[:250] for line in said.splitlines() if line.strip()]
    return {"name": component, "result": result, "said": lines[-5:] if result != "joined" else []}


def look(work, ap, python):
    def one(path):
        told = json.load(open(path))
        try:
            if told.get("core"):
                told["core_report"] = inspect(ap, python, game=told.get("ap", told["game"]))
            for addon in told["addons"].values():
                try:
                    addon["report"] = inspect(ap, python, addon)
                except Exception as error:
                    addon["error"] = repr(error)
                addon.pop("path")
        except Exception as error:
            told["look_error"] = repr(error)
        json.dump(told, open(path.replace("told", "done"), "w"))
        print(told["game"], [[w["game"], w["made"]] for a in told["addons"].values() for w in a.get("report", {}).get("worlds", [])], flush=True)
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(one, sorted(glob.glob(f"{work}/*/told.json"))))


def show(work):
    done = [json.load(open(p)) for p in sorted(glob.glob(f"{work}/*/done.json"))]
    print(collections.Counter(any(w["made"] for a in d["addons"].values() for w in a.get("report", {}).get("worlds", [])) for d in done))
    text = base64.b64encode(gzip.compress(json.dumps(done).encode())).decode()
    for i in range(0, len(text), 4000):
        print("DATA", text[i:i + 4000])


if __name__ == "__main__":
    {"fetch": fetch, "look": look, "show": show}[sys.argv[1]](*sys.argv[2:])
