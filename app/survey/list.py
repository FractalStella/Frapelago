"""Turns the survey's results into the launcher's game list: list.py RESULTS.json. Prints what a person should look at."""
import collections
import difflib
import json
import os
import re
import sys
import unicodedata

from boxes import BOXES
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


LINKS = json.load(open(f"{HERE}/links.json"))


def alike(a, b):
    if LINKS.get(b, {}).get("game") == a:
        return 2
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
# Console games whose add-on doesn't say so itself: which systems, and what the player has to bring.
BIOS = {"setting": "frapelago.ps1_bios", "title": "your PlayStation's BIOS"}
IN_BIZHAWK = {"Spyro the Dragon": ("USA, as a .cue", [BIOS]), "Spirit Tracks": ("Europe or USA", []), "The Legend of Zelda - Phantom Hourglass": ("Europe or USA", []),
              "Paper Mario": ("USA", []), "Pokemon Snap": ("USA", []), "Crystalis": ("USA", []), "The Guardian Legend": ("USA", []), "New Super Mario Bros. DS": ("USA", []), "Sonic Advance 2": ("USA", []),
              "Pokemon Ranger (Quest)": ("any language", []), "Voltorb Flip": ("Pokémon HeartGold or SoulSilver", []),
              "Alundra": ("USA version 1.1, as a .bin", [BIOS]), "Etrian Odyssey": ("USA", []), "Spelunker": ("USA", [])}
MADE = {"Alundra": "alundra.patcher._patch", "Etrian Odyssey": "changer etrian"}  # with a program of the add-on's own
# These play the player's own game as it is, with an Archipelago program and script of their own.
PLAIN = {
    "Kingdom Hearts Chain of Memories": ("USA", [], {"client": "KHCOM Client", "script": "connector_khcom.lua", "from": "gaithernOrg/ArchipelagoKHCOM"}, {}),
    "Tomba!": ("USA, as a .cue", [BIOS], {"client": "Tomba! Client", "script": "connector_bizhawk_generic.lua"}, {"PSX": "Octoshock"}),
}
PAGES = {"Secret of Evermore": "http://evermizer.com/apclient/#server={address}", "Secret of Mana": "http://evermizer.com/somclient/#server={address}",
         "Final Fantasy Mystic Quest": "patch https://ap.ffmqrando.net/Archipelago .sfc"}
N64 = {  # each changes the player's game with a program of its own
    "Glover": ("Glover Client", "connector_glover_bizhawk.lua", None, "glover_options.rom_path"), "Banjo-Tooie": ("Banjo-Tooie Client", "connector_banjo_tooie_bizhawk.lua", None, "banjo_tooie_options.rom_path"),
    "Star Fox 64": ("Star Fox 64 Client", "connector_sf64_bizhawk.lua", None, "sf64_options.rom_path"), "Shadowgate 64": ("Shadowgate 64 Client", "", None, "frapelago.shadowgate_64"),
    "Diddy Kong Racing": ("Diddy Kong Racing Client", "connector_diddy_kong_racing.lua", "zakwiz/DiddyKongRacingAP", "frapelago.diddy_kong_racing"),
}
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
    "Shadow The Hedgehog": ("USA", None), "Super Mario Galaxy": ("USA, as an .iso", "iso_file"), "Sonic Colours (Wii)": ("Europe or USA, as an .iso", "iso_file"),
    "Kirby Air Ride": ("USA", None), "Super Smash Bros. Melee": ("USA, version 1.02, as an .iso", None), "Donkey Kong Country Returns": ("USA version 1.01, or Europe", None),
}
OVER_THE_DISC = {"Kirby Air Ride": {"over": {"repo": "DeDeDeK/karchipelago-mod", "file": r"Riivolution\.zip"}}, "Super Smash Bros. Melee": {"own_over": True},
                 "Donkey Kong Country Returns": {"codes": {
                     "SF8E01": """C22E5CD8 00000005
5763E8FE 736E0007
3DE0817F 61EFC020
7C6F1A14 88630000
69CE0007 7C637430
70630001 00000000
0410A23C 4800001C
0410A388 48000014
C2316B0C 00000003
3CC0817F 60C6C02C
90060000 90040000
60000000 00000000
C22E69AC 00000009
2C0A0000 41820038
2C0A0004 40820034
54CEE13E 71CE000F
55C3E8FE 71CE0007
3DE0817F 61EFC02A
7C6F18AE 69CE0007
7C637430 70640001
48000008 38800001
60000000 00000000
042E69A8 60000000""",
                     "SF8P01": """C22E54D8 00000005
5763E8FE 736E0007
3DE0817F 61EFC020
7C6F1A14 88630000
69CE0007 7C637430
70630001 00000000
0410A18C 4800001C
0410A2D8 48000014
C231611C 00000003
3CC0817F 60C6C02C
90060000 90040000
60000000 00000000
C22E61AC 00000009
2C0A0000 41820038
2C0A0004 40820034
54CEE13E 71CE000F
55C3E8FE 71CE0007
3DE0817F 61EFC02A
7C6F18AE 69CE0007
7C637430 70640001
48000008 38800001
60000000 00000000
042E61A8 60000000"""}}}
DOLPHIN_SETTINGS = {"Donkey Kong Country Returns": ["Dolphin.Core.EnableCheats=True"], "Pikmin 2": ["Dolphin.Core.RAMOverrideEnable=True", "Dolphin.Core.MEM1Size=67108864"], "Paper Mario: The Thousand-Year Door": ["Dolphin.Core.MMU=True"],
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
    files, blank = written.get("files", []), 0
    written["files"] = []
    for file in files:  # each of them needs a name of its own
        if file["setting"] == "frapelago.":
            blank += 1
            file = {**file, "setting": "frapelago." + told["id"] + (f"_{blank}" if blank > 1 else "")}
        written["files"].append(file)
    return {k: v for k, v in written.items() if v or k == "program"}  # any folder will do for a program without a name


# Games made on a page of their author's, which gives the player their settings and their game.
MADE_ON = {
    "Final Fantasy": ("https://finalfantasyrandomizer.com/", False,
                      ["Pick how you want to play. If it's your first time, choose the Beginner preset.", "On the Goal tab, turn on Archipelago and type {name} as your player name.",
                       "Show the page your own copy of Final Fantasy (USA).", "Press New next to Seed, then Generate ROM."]),
    "Chrono Trigger Jets of Time": ("https://multiworld.ctjot.com/options/", True,
                                    ["Pick how you want to play. If it's your first time, press New Player.", "At the bottom, type {name} as your player name and press Generate Game.",
                                     "Show the page your own copy of Chrono Trigger (USA).", "Download both the game and its yaml file."]),
}


SHORT = {"CV64": "Castlevania 64", "CVLoD": "Castlevania: Legacy of Darkness", "Castlevania AoS": "Castlevania: Aria of Sorrow", "Castlevania CotM": "Castlevania: Circle of the Moon",
         "Castlevania HoD": "Castlevania: Harmony of Dissonance", "FE8": "Fire Emblem: The Sacred Stones", "FFII SNES": "Final Fantasy II for the Super Nintendo", "MLSS": "Mario & Luigi: Superstar Saga",
         "MMBN3": "Mega Man Battle Network 3", "MMBN6": "Mega Man Battle Network 6", "ALTTP": "The Legend of Zelda: A Link to the Past", "LADX": "The Legend of Zelda: Link's Awakening DX",
         "OoS": "The Legend of Zelda: Oracle of Seasons", "OoA": "The Legend of Zelda: Oracle of Ages", "EARTH BOUND": "EarthBound Beginnings", "Sonic 1": "Sonic the Hedgehog"}


def called(title, game):
    """A file as its owner would call it, not as authors do: "Super Metroid (JU) ROM" is Super Metroid (Japan or USA)."""
    title = next((title.replace(short, whole, 1) for short, whole in SHORT.items() if re.match(re.escape(short) + r"\b", title)), title)
    for bad, good in ((r"\s*(ROM path|ROM|BIN|PS1 disc image|\(\.z64\)|\(En,Ja\)\.sfc)$", ""), (r"\.(sfc|smc|gba|nes)$", ""), (r" \.cue$", " (as a .cue)"), (r" USA$| US$| \(US\)| \(U\)", " (USA)"), (r" US \(", " (USA, "),
                      (r"\(US ", "(USA, version "), (r"\(US, ", "(USA, version "), (r"\(EU\)", "(Europe)"), (r"\(EU/USA\)|\(UE\)", "(USA or Europe)"), (r"\(JU\)", "(Japan or USA)"), (r"\(USA, Europe\)", "(USA or Europe)"),
                      (r" v?1\.0 J$| Japanese 1\.0$", " (Japan)"), (r" 1\.([01])$", r" (version 1.\1)"), (r"\((SLU067|SCUS-94608)\)", "(USA)"), (r" REV02$", " (version 1.2)"), (r" Version$", ""), (r"\bPokemon\b", "Pokémon"), (r"\) GBC$", ")")):
        title = re.sub(bad, good, title.strip())
    return title or game


def describe(game, addon, report, world):
    name = world["game"]
    files = [f for f in world.get("files") or [] if f["kind"].endswith(("FilePath", "RomPath")) and not f["kind"].startswith("Optional") and not f["exe"]
             and re.search(r"rom|iso|disc|cart|black|white|dump", f["name"]) and not re.search(r"tracker|ut_|pack|start|export", f["name"])]
    emulated = [b for b in report.get("bizhawk") or [] if b["game"] == name]
    snes = not emulated and files and any(s["game"] == name for s in report.get("sni") or [])
    patched = any(not f.endswith((".archipelago", "Spoiler.txt")) for f in world.get("output", []))
    told = {"id": re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("_"),
            "game": name, "title": game["game"], "about": "", "stable": game["stability"] == "Stable"}
    if game.get("adult"):
        told["adult"] = True
    if addon:
        told["addon"] = {"repo": addon["repo"].replace("/blob/", "/raw/"), "file": pattern(addon["file"])}
        if "=" in addon.get("inside", ""):
            told["addon"] = {"repo": addon["repo"], "file": ".*", "inside": addon["inside"]}
        elif addon.get("inside"):
            told["addon"] = {"repo": addon["repo"], "file": "(?i)" + re.sub(r"(?:\d+[._-])+\d+", r"[\\w.-]+", re.escape(addon["inside"]).replace("\\-", "-").replace("\\.", ".").replace(".", "\x00")).replace("\x00", "\\."), "inside": addon["file"]}
    if also := LINKS.get(game["game"], {}).get("also"):
        told["also"] = [{"repo": link, "file": ".*"} for link in also]
    wanted = [{"setting": f"{world['settings_key']}.{f['name']}", "title": f["about"] or game["game"], "md5s": f["md5s"]} for f in files]
    for file in wanted:
        file["title"] = re.sub(r"(?i)\s*\b(rom|iso)?\s*file\b\.?", "", file["title"]).strip() or game["game"]
        file["title"] = called(file["title"], game["game"])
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
    if name in MADE_ON:
        page, snes, steps = MADE_ON[name]
        told.pop("broken", None)
        told["made_on"] = {"page": page, "steps": steps}
        told["play"] = {"console": {"files": [{"setting": f"frapelago.{told['id']}", "title": "the game that the page made"}], **({"snes": True} if snes else {})}}
        return told
    if name == "Ocarina of Time but it's just Master Quest Water Temple":  # the game that comes with Archipelago, with other rules
        wanted = told["create"] = [{"setting": "oot_options.rom_file", "title": "Ocarina of Time", "md5s": ["5bd1fe107bf8106b2ab6650abecd54d6", "6697768a7a7df2dd27a692a2638ea90b", "05f0f3ebacbc8df9243b6148ffe4792f"]}]
        told["play"] = {"console": {"files": wanted, "own": dict(zip(("client", "script"), OWN_CLIENTS["Ocarina of Time"]))}}
        told.pop("broken", None)
        told["about"] = "Nintendo 64 games may not run on Linux."
        return told
    if name == "Super Junkoid":
        snes, wanted = True, [{"setting": "sm_options.rom_file", "title": "Super Metroid (JU)", "md5s": ["21f3e98df4780ee1c667b84e57d88675"]}]
    if not addon and name == "SMZ3":  # made from two games
        snes, wanted = True, [{"setting": "sm_options.rom_file", "title": "Super Metroid (JU)", "md5s": ["21f3e98df4780ee1c667b84e57d88675"]},
                              {"setting": "lttp_options.rom_file", "title": "ALTTP v1.0 J", "md5s": ["03a63945398191337e896e5771f77173"]}]
    if not addon and name in OWN_CLIENTS:
        told["play"] = {"console": {"files": [f for f in wanted if f["setting"].endswith(".rom_file")], "own": dict(zip(("client", "script"), OWN_CLIENTS[name]))}}
        if name == "Ocarina of Time":
            told["about"] = "Nintendo 64 games may not run on Linux."
        return told
    if name in N64:
        program, script, source, setting = N64[name]
        told["play"] = {"console": {"files": [{"setting": setting, "title": f"{game['game'].split(' (')[0]} (USA)"}], "own": {"client": program, "script": script, **({"from": source} if source else {})}}}
        told["about"] = "Nintendo 64 games may not run on Linux."
        return told
    if name in PLAIN:
        version, more, own, cores = PLAIN[name]
        told["play"] = {"console": {"files": [{"setting": f"frapelago.{told['id']}", "title": f"{game['game'].split(' (')[0]} ({version})"}, *more], "own": {**own, "plain": True}, **({"cores": cores} if cores else {})}}
        return told
    if name in PAGES:
        told["play"] = {"console": {"files": told.get("create") or [{"setting": f"frapelago.{told['id']}", "title": f"{name} (USA)"}], "snes": True, "page": PAGES[name]}}
        if PAGES[name].startswith("patch "):
            told["about"] = "The first time, a page opens. Show it your own copy of the game and the file called Frapelago in your downloads, and press Generate. The game opens when the page is done."
        return told
    if name in IN_BIZHAWK and (addon or name != "Crystalis"):
        version, more = IN_BIZHAWK[name]
        told["play"] = {"console": {"files": [*(wanted or [{"setting": f"frapelago.{told['id']}", "title": f"{game['game'].split(' (')[0]} ({version})"}]), *more]}}
        if name in ("Paper Mario", "Pokemon Snap"):
            told["about"] = "Nintendo 64 games may not run on Linux."
        if name in MADE:
            told["play"]["console"]["make"] = MADE[name]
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
            group = re.sub("^(?:windows|linux) ", "", setting).rpartition(".")[0]
            if group not in (world["settings_key"], "frapelago") and not group.startswith(world["settings_key"] + "."):
                notes.append(("WRONG SETTING", game["game"], f"{setting} but it has {world['settings_key']}"))
        if not told["play"]["recipe"].keys() & {"client", "type_in", "write"} and "{address}" not in str(told["play"]):
            notes.append(("NOT CONNECTED", game["game"], "no program, no file and nothing to type in"))
        return told
    if client and name in DOLPHIN:
        version, setting = DOLPHIN[name]
        file = {"setting": f"{world['settings_key']}.{setting}" if setting else f"frapelago.{told['id']}", "title": f"{game['game'].split(' (')[0]} ({version})"}
        if md5s := next((f["md5s"] for f in world.get("files") or [] if f["name"] == setting and f["md5s"]), None):
            file["md5s"] = md5s
        dolphin = {"client": client, **({"makes" if name in MAKES else "opens": True} if setting else {}), **({"settings": DOLPHIN_SETTINGS[name]} if name in DOLPHIN_SETTINGS else {}), **OVER_THE_DISC.get(name, {})}
        told["play"] = {"console": {"files": [file], "dolphin": dolphin}}
        if name in SAVE_SLOT_3:
            told["about"] = "Always play on save slot 3."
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
    if game["game"] == "The Legend Zelda: Ocarina of Time (Updated, not Ship)":  # another add-on for a game we already have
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
titles = {g["title"]: g for g in listed.values()}
for line in open(f"{HERE}/where.txt"):
    if line.strip() and not line.startswith("#"):
        title, at, *whole = line.strip().split(" :: ")
        if title in titles:
            if at == "=":
                at = titles[title]["play"]["recipe"].pop("once")
            titles[title]["ask"] = {"at": at, **({"line": whole[0]} if whole else {}), **({"itself": True} if "onnects by itself" in at else {})}
        else:
            notes.append(("NO SUCH GAME", title, "in where.txt"))
for told in listed.values():
    for file in [*told.get("create", []), *told["play"].get("console", {}).get("files", [])]:
        file["title"] = called(file["title"], told["title"])
for line in open(f"{HERE}/words.txt"):
    if line.strip() and not line.startswith("#"):
        title, kind, text = re.split(r" (::|==) ", line.strip(), maxsplit=1)
        if title in titles:
            titles[title].update({"own": text} if kind == "==" else {"about": f"{text} {titles[title]['about']}".strip()})
        else:
            notes.append(("NO SUCH GAME", title, "in words.txt"))
for title, boxes in BOXES.items():
    if "steam" in titles.get(title, {"play": {}})["play"]:
        titles[title]["play"]["steam"]["boxes"] = boxes
    else:
        notes.append(("NO SUCH GAME", title, "in boxes.py"))
for game in filter(None, map(str.strip, open(f"{HERE}/leads.txt"))):  # as the Connect workflow found out
    if game in listed:
        listed[game].setdefault("ask", {})["leads"] = True
    elif not game.startswith("#"):
        notes.append(("NO SUCH GAME", game, "in leads.txt"))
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
