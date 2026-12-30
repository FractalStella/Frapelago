"""Turns the survey's results into the launcher's game list: list.py RESULTS.json. Prints what a person should look at."""
import collections
import difflib
import json
import os
import re
import sys
import unicodedata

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


def https(url):
    return url if url and url.startswith("https://") else None


# Games that come with Archipelago but whose program isn't part of the game's own code.
OWN_CLIENTS = {"Ocarina of Time": ("OoT Client", "connector_oot.lua"), "The Legend of Zelda": ("Zelda 1 Client", "connector_tloz.lua"),
               "MegaMan Battle Network 3": ("MMBN3 Client", "connector_mmbn3.lua"), "Links Awakening DX": ("Links Awakening DX Client", "connector_ladx_bizhawk.lua"),
               "Adventure": ("Adventure Client", "connector_adventure.lua")}
CLIENTS = {"Zillion": "Zillion Client", "ChecksFinder": "ChecksFinder Client", "Undertale": "Undertale Client", "Secret of Evermore": "SNI Client"}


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
    clients = [c for c in report.get("components") or [] if ("CLIENT" in c["type"] or "lient" in c["name"]) and not re.search(r"(?i)tracker|manager|adjuster|install", c["name"])
               and (not c["game"] or c["game"] == name)]
    client = max(clients, key=lambda c: alike(c["name"].replace("Client", ""), name))["name"] if clients else None
    if not client:
        client = "SNI Client" if any(s["game"] == name for s in report.get("sni") or []) else "BizHawk Client" if emulated else None
    if not addon and name in CLIENTS:
        client = CLIENTS[name]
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
        if alike(listed[told["game"]]["title"], told["game"]) >= score:
            continue
    listed[told["game"]] = told
ids = collections.Counter(g["id"] for g in listed.values())
for told in listed.values():
    if ids[told["id"]] > 1 or not told["id"]:
        told["id"] += "_" + format(sum(map(ord, told["game"])), "x")
with open(f"{HERE}/../games/list.json", "w") as out:
    out.write("[\n" + ",\n".join(json.dumps(g, ensure_ascii=False) for g in sorted(listed.values(), key=lambda g: g["title"].lower())) + "\n]\n")
for note in sorted(notes):
    print(*note, sep=" | ")
print(collections.Counter("broken" if g.get("broken") else next(iter(g["play"])) for g in listed.values()), len(listed))
