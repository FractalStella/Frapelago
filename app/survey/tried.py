"""Which games were set up from start to end on a real Windows or Linux machine, and have not changed since.

tried.py left windows|linux        the titles that need no new try, one per line
tried.py add COMMIT windows|linux  note the ones that went well, from a log of the Recipes workflow (on standard input)

Empty tried.json to have everything tried again: authors publish new versions all the time."""
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = f"{HERE}/tried.json"


def marks(games):
    return {g["title"]: hashlib.md5(json.dumps(g["play"]["recipe"], sort_keys=True).encode()).hexdigest()[:10] for g in games if "recipe" in g["play"]}


tried = json.load(open(FILE)) if os.path.exists(FILE) else {}
if sys.argv[1] == "left":
    now = marks(json.load(open(f"{HERE}/../games/list.json")))
    print("\n".join(title for title, mark in now.items() if tried.get(sys.argv[2], {}).get(title) == mark))
else:
    then = marks(json.loads(subprocess.run(["git", "show", f"{sys.argv[2]}:app/games/list.json"], cwd=HERE, capture_output=True, check=True).stdout))
    known = tried.setdefault(sys.argv[3], {})
    log = sys.stdin.read()
    for title, mark in then.items():
        if re.search(rf"^\S+ RECIPE GOOD {re.escape(title)}: ", log, re.M):
            known[title] = mark
    json.dump({system: dict(sorted(games.items())) for system, games in sorted(tried.items())}, open(FILE, "w"), indent=0, ensure_ascii=False)
