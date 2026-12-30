"""Turns the survey's results into the launcher's game list: list.py RESULTS.json. Prints what a person should look at."""
import collections
import difflib
import json
import os
import re
import sys
import unicodedata

from recipes import RECIPES

HERE = os.path.dirname(os.path.abspath(__file__))
OWN = {json.load(open(f"{HERE}/../games/{f}"))["game"] for f in os.listdir(f"{HERE}/../games") if f != "list.json"}


def plain(name):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


ROMAN = {"ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12, "xiii": 13, "xiv": 14, "xv": 15, "xvi": 16}


def number(name):
    """Which part of a series this is. Mega Man X2 is not Mega Man X."""
    words = re.findall(r"[a-z]+|\d+", re.sub(r"\(.*?\)", "", name.replace("_", " ").lower()))
    found = {int(w) if w.isdigit() else ROMAN[w] for w in words if w.isdigit() and len(w) < 4 or w in ROMAN} - {1, 10, 64}
    return found


def alike(a, b):
    other = number(a) != number(b)
    a, b = plain(a), plain(b)
    if a == b:
        return 2
    return -.5 * other + difflib.SequenceMatcher(None, a, b).ratio() + (.3 if len(min(a, b, key=len)) > 4 and (a in b or b in a) else 0)


def pattern(name):
    """Matches this file in later releases too, where only its version differs."""
    stem = re.sub(r"[-_. ]*v?\d+(?:[._-]\d+)+[\w.-]*$|[-_ ]v\d+$", "", name.removesuffix(".apworld")) or name.removesuffix(".apworld")
    return f"(?i){re.escape(stem)}(?:[-_. ]?v?\\d[\\w.-]*)?\\.apworld".replace("\\-", "-").replace("\\ ", " ")


def any_version(name):
    """Matches this download in later releases too."""
    stem, dot, end = name.rpartition(".")
    platform = r"mac|win|linux|melon|bepin|il2cpp|mono|x64|x86"
    parts = re.split(r"((?:[vV]\d+(?:[._-]\d+)*|\d+(?:[._-]\d+)+)(?:[a-z]\d*)?(?![A-Za-z]))", stem)
    told = re.escape(parts[0])
    for i in range(1, len(parts), 2):
        told += r"[\w.+-]*"
        rest = "".join(parts[i + 1:])
        if not re.search(platform, rest, re.I):  # only words such as "hotfix" or "beta" are left
            break
        told += re.escape(parts[i + 1])
    return f"(?i){told}\\.{end}".replace("\\-", "-").replace("\\ ", " ")


# Not mods for the player's own game, or known to need more than unpacking: ClusterTruck needs .NET 10 installed, and
# Exocolonist's mod can overwrite what the player has unlocked, so they have to make a copy first.
NOT_AUTOMATIC = {"V Rising", "ClusterTruck", "I Was A Teenage Exocolonist"}


# Mods and parts that other mods build on. What else is missing from a mod belongs to its game.
OTHER_MODS = {"Archipelago.MultiClient.Net", "Jotunn", "RiftOfTheNecroManager", "NineSolsAPI", "MenuLib", "REPOLib", "ModCore", "EasyDeliveryAPI", "NeonLite",
              "LethalLevelLoader", "MelonPrefManager.IL2CPP", "BloonsTD6 Mod Helper", "ItemChanger", "ModLocalizer", "NebulaAPI"}


def loader(mod):
    """Which loader a mod is made for, or None if it's one we can't bring."""
    made_for = {m.split()[0]: m.split()[1] for m in mod["loader"]}
    if "BepInEx.IL2CPP" in made_for or "UnhollowerBaseLib" in mod["missing"] or "Hacknet" in mod["missing"]:
        return None  # an old BepInEx or MelonLoader, or a game that isn't made with Unity
    if "BepInEx.Unity.IL2CPP" in made_for:
        return "bepinex6il2cpp"
    if made_for.get("BepInEx", "").startswith("5"):
        return "bepinex5"
    if "BepInEx.Unity.Mono" in made_for:
        return "bepinex6mono"
    return "melonloader" if "MelonLoader" in made_for and len(made_for) == 1 else None


def steam(game, addon, client):
    """The mod for a Steam game, if everything it takes is known."""
    app = game.get("steam_id") or next(iter(game.get("steam") or []), None)
    if not app or client or game["game"] in NOT_AUTOMATIC:
        return None
    found = [m for m in game.get("mods") or [] if m.get("loader") and loader(m) and not re.search(r"(?i)mac(os)?\b|linux", m["file"])]

    def score(mod):
        speaks = any(re.search(r"(?i)MultiClient\.Net\.dll|BundledApClient|wspp|websocket-sharp", n) for n in mod["names"])
        named = any(re.search(r"(?i)archipelago|pelago|(^|[^a-z])ap([^a-z]|$)|rando", os.path.basename(n)) or re.search(r"AP|Rando", os.path.basename(n)) for n in [mod["file"], *mod["mods"]])
        needs = any(not re.search(r"(?i)bepinex|melonloader", n) for n in mod.get("needs") or [])
        return speaks * 2 + named * 2 + bool(addon and mod.get("repo") == addon["repo"]) + needs * 3 * bool(speaks or named) + (loader(mod) == "bepinex5") * .5
    if not found or score(max(found, key=score)) < 2:
        return None
    best = max(found, key=score)
    chosen = [best]
    if not best.get("thunderstore"):  # Thunderstore says what a mod needs. Elsewhere, see if another mod in the guide is what's missing.
        for mod in chosen:
            for other in found:
                gives = {os.path.basename(m)[:-4] for m in other["mods"]}
                if other not in chosen and gives & set(mod["missing"]) and loader(other) == loader(best) and not any(gives & {os.path.basename(m)[:-4] for m in c["mods"]} for c in chosen):
                    chosen.append(other)
        if {n for m in chosen for n in m["missing"]} & OTHER_MODS - {os.path.basename(n)[:-4] for m in chosen for n in m["mods"]}:
            return None
    mods = [{"repo": f"https://thunderstore.io/api/experimental/package/{m['thunderstore']}/", "file": "mod\\.zip"} if m.get("thunderstore") else
            {"repo": m["repo"], "file": any_version(m["file"])} for m in chosen]
    return {"app": int(app), "loader": loader(best), "mods": mods, **({"guide": g} if (g := https(game.get("guide"))) else {})}


def https(url):
    return url if url and url.startswith("https://") else None


# Games that come with Archipelago but whose program isn't part of the game's own code.
OWN_CLIENTS = {"Ocarina of Time": ("OoT Client", "connector_oot.lua"), "The Legend of Zelda": ("Zelda 1 Client", "connector_tloz.lua"),
               "MegaMan Battle Network 3": ("MMBN3 Client", "connector_mmbn3.lua"), "Links Awakening DX": ("Links Awakening DX Client", "connector_ladx_bizhawk.lua"),
               "Adventure": ("Adventure Client", "connector_adventure.lua")}
CLIENTS = {"Zillion": "Zillion Client", "ChecksFinder": "ChecksFinder Client", "Undertale": "Undertale Client", "Secret of Evermore": "SNI Client"}


# GameCube and Wii games that need nothing by hand: the version that works, and the setting that says where the player's
# file is. Without one, the game is played as it is. Read from each add-on's own code and guide.
DOLPHIN = {
    "Luigi's Mansion": ("USA, as an .iso", "iso_file"), "Super Mario Sunshine": ("USA, as an .iso", "iso_file"),
    "Lost Kingdoms II": ("USA, as an .iso", "iso_file"), "Metroid Prime": ("GameCube version, as an .iso", "rom_file"), "Battle for Bikini Bottom": ("USA, as an .iso", "rom_file"),
    "Paper Mario: The Thousand-Year Door": ("as an .iso", "rom_file"), "Pikmin 2": ("USA, as an .iso", "rom_file"), "Mario Sports Mix": ("not the Japanese version", "msm_iso_path"),
    "TimeSplitters 2": ("USA, as an .iso", "game_path"), "TimeSplitters Future Perfect": ("USA, as an .iso", "game_path"), "Pokemon XD Gale of Darkness": ("USA, as an .iso", "rom_file"),
    "Custom Robo": ("USA, as an .iso", "iso_file"), "Mega Man X Command Mission": ("Europe, as an .iso", "iso_file"), "Pokémon Battle Revolution": ("USA, as an .iso", "rom_file"),
    "Mario Kart Double Dash": ("USA", None), "One Piece Unlimited Cruise 1": ("Europe", None), "Naruto Clash of Ninja 2": ("USA", None), "Hello Kitty: Roller Rescue": ("USA", None),
    "Carnival Games MiniGolf": ("Europe", None), "Create": ("Europe or USA", None), "Marbles! Balance Challenge": ("Europe", None), "Sonic Riders": ("USA", None),
    "Shadow The Hedgehog": ("USA", None),
}
DOLPHIN_SETTINGS = {"Pikmin 2": ["Dolphin.Core.RAMOverrideEnable=True", "Dolphin.Core.MEM1Size=67108864"], "Paper Mario: The Thousand-Year Door": ["Dolphin.Core.MMU=True"],
                    "Pokémon Battle Revolution": ["Graphics.Hacks.EFBToTextureEnable=False"]}
MAKES = {"Custom Robo", "Mega Man X Command Mission"}  # these leave opening the game to the player
SAVE_SLOT_3 = {"Create", "Marbles! Balance Challenge"}


USED = set()


def recipe(game, told, client):
    """What we wrote down for this game, completed with what the survey found."""
    written = dict(RECIPES[game["game"]])
    app = game.get("steam_id") or next(iter(game.get("steam") or []), None)
    if app and not {"program", "emulator"} & set(written) and ("steam" in str(written.get("open")) + str(written.get("then")) or "{game}" in json.dumps(written)):
        written.setdefault("steam", int(app))
    if client:
        written.setdefault("client", client)
    if link := https(game.get("guide")):
        written.setdefault("guide", link)
    written["files"] = [{**f, "setting": f["setting"] + told["id"] if f["setting"] == "frapelago." else f["setting"]} for f in written.get("files", [])]
    return {k: v for k, v in written.items() if v}


def describe(game, addon, report, world):
    name = world["game"]
    files = [f for f in world.get("files") or [] if f["kind"].endswith(("FilePath", "RomPath")) and not f["kind"].startswith("Optional") and not f["exe"]
             and re.search(r"rom|iso|disc|cart|black|white|dump", f["name"]) and not re.search(r"tracker|ut_|pack|start|export", f["name"])]
    emulated = [b for b in report.get("bizhawk") or [] if b["game"] == name]
    snes = not emulated and files and any(s["game"] == name for s in report.get("sni") or [])
    patched = any(not f.endswith((".archipelago", "Spoiler.txt")) for f in world.get("output", []))
    about = (game.get("notes") or "").split("\n")[0].strip()
    told = {"id": re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("_"),
            "game": name, "title": game["game"], "about": about if len(about) <= 130 else "", "stable": game["stability"] == "Stable"}
    if game.get("adult"):
        told["adult"] = True
    if addon:
        told["addon"] = {"repo": addon["repo"].replace("/blob/", "/raw/"), "file": pattern(addon["file"])}
        if addon.get("inside"):
            told["addon"] = {"repo": addon["repo"], "file": "(?i)" + re.sub(r"(?:\d+[._-])+\d+", r"[\\w.-]+", re.escape(addon["inside"]).replace("\\-", "-").replace("\\.", ".").replace(".", "\x00")).replace("\x00", "\\."), "inside": addon["file"]}
    wanted = [{"setting": f"{world['settings_key']}.{f['name']}", "title": f["about"] or game["game"], "md5s": f["md5s"]} for f in files]
    for file in wanted:
        file["title"] = re.sub(r"(?i)\s*\b(rom|iso)?\s*file\b\.?", "", file["title"]).strip() or game["game"]
        file["md5s"] = [m for m in file["md5s"] if re.fullmatch(r"(?i)[0-9a-f]{32}", m)]
        if not file["md5s"]:
            del file["md5s"]
    if not world.get("made"):
        # It got as far as asking for the game's own file, which we don't have to try it with.
        asked = re.search(r"does not exist, but \w+Settings\.(\w+) is required", " ".join(world.get("why") or []))
        told["create"] = [f for f in wanted if asked and f["setting"].endswith("." + asked[1])]
        if not told["create"]:
            del told["create"]
            told["broken"] = True
    if not addon and name == "SMZ3":  # made from two games
        snes, wanted = True, [{"setting": "sm_options.rom_file", "title": "Super Metroid (JU)", "md5s": ["21f3e98df4780ee1c667b84e57d88675"]},
                              {"setting": "lttp_options.rom_file", "title": "ALTTP v1.0 J", "md5s": ["03a63945398191337e896e5771f77173"]}]
    if not addon and name in OWN_CLIENTS:
        told["play"] = {"console": {"files": [f for f in wanted if f["setting"].endswith(".rom_file")], "own": dict(zip(("client", "script"), OWN_CLIENTS[name]))}}
        if name == "Ocarina of Time":
            told["about"] = "Nintendo 64 games may not run on Linux."
        return told
    if snes or emulated and (files or not patched):
        told["play"] = {"console": {"files": wanted or [{"setting": f"frapelago.{told['id']}", "title": game["game"]}]}}
        if snes:
            told["play"]["console"]["snes"] = True
        elif "N64" in emulated[0]["systems"]:
            told["about"] = (told["about"] + " Nintendo 64 games may not run on Linux.").strip()
        return told
    clients = [c for c in report.get("components") or [] if ("CLIENT" in c["type"] or "lient" in c["name"]) and not re.search(r"(?i)tracker|manager|adjuster|install|revert|discord|^text client", c["name"])
               and (not c["game"] or c["game"] in (name, f"{name} Client"))]
    client = max(clients, key=lambda c: alike(c["name"].replace("Client", ""), name))["name"] if clients else None
    if not client:
        client = "SNI Client" if any(s["game"] == name for s in report.get("sni") or []) else "BizHawk Client" if emulated else None
    if not addon and name in CLIENTS:
        client = CLIENTS[name]
    if game["game"] in RECIPES:
        USED.add(game["game"])
        if "loader" in RECIPES[game["game"]]:
            told["play"] = {"steam": {**RECIPES[game["game"]], **({"guide": g} if (g := https(game.get("guide"))) else {})}}
            return told
        told["play"] = {"recipe": recipe(game, told, client)}
        for setting in [*told["play"]["recipe"].get("settings", {}), *(f["setting"] for f in told["play"]["recipe"].get("files", []))]:
            if setting.rpartition(".")[0] not in (world["settings_key"], "frapelago"):
                notes.append(("WRONG SETTING", game["game"], f"{setting} but it has {world['settings_key']}"))
        if not told["play"]["recipe"].keys() & {"client", "type_in", "write"} and "{address}" not in str(told["play"]):
            notes.append(("NOT CONNECTED", game["game"], "no program, no file and nothing to type in"))
        return told
    if client and name in DOLPHIN:
        version, setting = DOLPHIN[name]
        file = {"setting": f"{world['settings_key']}.{setting}" if setting else f"frapelago.{told['id']}", "title": f"{game['game'].split(' (')[0]} ({version})"}
        if md5s := next((f["md5s"] for f in world.get("files") or [] if f["name"] == setting and f["md5s"]), None):
            file["md5s"] = md5s
        dolphin = {"client": client, **({"makes" if name in MAKES else "opens": True} if setting else {}), **({"settings": DOLPHIN_SETTINGS[name]} if name in DOLPHIN_SETTINGS else {})}
        told["play"] = {"console": {"files": [file], "dolphin": dolphin}}
        if name in SAVE_SLOT_3:
            told["about"] = "Always play on save slot 3."
        elif re.search("setup guide|opening the client", told["about"]):  # we do those steps
            told["about"] = ""
        return told
    if modded := steam(game, addon, client):
        told["play"] = {"steam": modded}
        return told
    guided = {"guide": https(game.get("guide")), "files": https(game.get("download")), "client": client}
    told["play"] = {"guided": {k: v for k, v in guided.items() if v}}
    return told


def choose(game):
    found = [(None, game["core_report"], w) for w in game["core_report"]["worlds"]] if game.get("core_report", {}).get("worlds") else []
    found += [(a, a["report"], w) for a in game["addons"].values() for w in a.get("report", {}).get("worlds", [])]
    if not found:
        return None
    return max(found, key=lambda f: (alike(f[2]["game"], game["game"]) + (.2 if f[2].get("made") else 0) - (.5 if f[2]["game"].startswith("Manual_") else 0)))


games = json.load(open(sys.argv[1]))
listed, notes = {}, []
for game in games:
    if game["game"] in OWN or any(alike(game["game"], o) == 2 for o in OWN):
        continue
    best = choose(game)
    several = len([1 for a in game["addons"].values() for w in a.get("report", {}).get("worlds", [])])
    score = alike(best[2]["game"], game["game"]) if best else 0
    if not best or score < .6 and (several > 1 or number(best[2]["game"]) - number(game["game"])):  # its author made other games' add-ons too
        reason = "; ".join(game["fetch_errors"])[:90] or ("add-on doesn't load" if game["addons"] else "no add-on found")
        notes.append(("LEFT OUT", game["game"], reason))
        link = https(game.get("guide")) or https(game.get("download"))
        listed[game["game"]] = {"id": "x_" + re.sub(r"\W+", "_", plain(game["game"])), "game": game["game"], "title": game["game"], "about": "", "stable": False,
                                **({"adult": True} if game.get("adult") else {}), "broken": True,
                                "play": {"guided": {"files": link} if link else {}}}
        continue
    if score < .6:
        notes.append(("CHECK", game["game"], f"took {best[2]['game']} ({score:.2f}, {several} to pick from)"))
    told = describe(game, *best)
    if told["game"] in listed:
        notes.append(("TWICE", game["game"], f"also {listed[told['game']]['title']} as {told['game']}"))
        if alike(listed[told["game"]]["title"], told["game"]) >= score and not ("steam" in told["play"] and "steam" not in listed[told["game"]]["play"]):
            continue
    listed[told["game"]] = told
ids = collections.Counter(g["id"] for g in listed.values())
for told in listed.values():
    if ids[told["id"]] > 1 or not told["id"]:
        told["id"] += "_" + format(sum(map(ord, told["game"])), "x")
with open(f"{HERE}/../games/list.json", "w") as out:
    out.write("[\n" + ",\n".join(json.dumps(g, ensure_ascii=False) for g in sorted(listed.values(), key=lambda g: g["title"].lower())) + "\n]\n")
notes += [("NO SUCH GAME", name, "in recipes.py") for name in RECIPES.keys() - USED]
for note in sorted(notes):
    print(*note, sep=" | ")
print(collections.Counter("broken" if g.get("broken") else next(iter(g["play"])) for g in listed.values()), len(listed))
