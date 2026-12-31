"""Compares each game's number in Steam with the name it has there, because some were typed in by hand."""
import json
import re
import sys
import time
import urllib.parse
import urllib.request


def ask(url):
    for wait in (2, 20, 60):
        try:
            with urllib.request.urlopen(url, timeout=30) as answer:
                return json.load(answer)
        except Exception as error:
            print("again:", error, flush=True)
            time.sleep(wait)


def words(name):
    return {w for w in re.findall(r"[a-z0-9]+", name.lower().replace("&", "and")) if w not in ("the", "of", "and", "a")}


wrong = 0
for game in json.load(open(sys.argv[1], encoding="utf-8")):
    play = game["play"]
    app = play.get("recipe", {}).get("steam") or play.get("steam", {}).get("app")
    if not app or game.get("broken"):
        continue
    told = (ask(f"https://store.steampowered.com/api/appdetails?appids={app}&filters=basic&l=english") or {}).get(str(app), {})
    name = told.get("data", {}).get("name", "nothing in the store")
    if len(words(name) & words(game["title"])) * 2 < min(len(words(name)), len(words(game["title"]))):
        wrong += 1
        found = ask("https://store.steampowered.com/api/storesearch/?cc=us&l=en&term=" + urllib.parse.quote(re.sub(r"\(.*", "", game["title"]))) or {}
        print(f"STEAM ID {game['title']}: {app} is {name}. Found: {[(f['id'], f['name']) for f in found.get('items', [])[:3]]}", flush=True)
    time.sleep(1.5)
print(wrong, "to look at")
