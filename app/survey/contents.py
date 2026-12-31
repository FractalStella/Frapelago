"""Lists what is inside the downloads of games the launcher doesn't set up yet: contents.py 0/8. Needs GH_TOKEN and bsdtar."""
import base64
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile

import survey

NOT_NEEDED = re.compile(r"(?i)tracker|poptrack|^(setup\.)?archipelago[_.]\d|\.(apk|dmg|appimage|flatpak|deb|rpm|ipa|blockmap|debug|pdb|png|ya?ml)$|mac(os)?\b|osx|^source")
NOT_THEIRS = re.compile(r"(?i)^(archipelagomw|bepinex|lavagang|black-sliver|thunderstore-io|tasemulators|dolphin-emu|pcsx2|farisawan-2000|bepinex|gocha|cyb3rgr|ebkr|dotnet)/|tracker|poptrack")


def read(archive, name):
    return subprocess.run(["bsdtar", "-xOf", archive, name], capture_output=True, timeout=60).stdout


def inside(asset, data):
    told = {"name": asset["name"], "size": len(data)}
    with tempfile.NamedTemporaryFile(suffix=".zip") as file:
        file.write(data)
        file.flush()
        listed = subprocess.run(["bsdtar", "-tf", file.name], capture_output=True, text=True, errors="replace", timeout=60)
        if listed.returncode and not listed.stdout or re.search(r"(?i)\.(jar|exe|dll)$", asset["name"]):
            return told
        names = listed.stdout.splitlines()
        addon = asset["name"].endswith(".apworld")
        told["count"] = len(names)
        if not addon:
            told["names"] = sorted(names, key=lambda n: (n.count("/"), n))[:140]
        told["texts"] = {}
        for name in names:
            small = re.search(r"(?i)(readme|install|setup|connect|archipelago|config|settings|slot|ap[_-]?\w*)[^/]*\.(txt|md|json|ini|cfg|toml|yaml|bat|sh|xml)$", name)
            code = addon and re.search(r"(?i)(client|launch|connect|context|proxy|install|patch|setup|__init__|settings|memory|interface)[^/]*\.(py|md)$", name) and not re.search(r"(?i)/(test|lib|vendor)", name)
            if (small and not addon or code) and len(told["texts"]) < (24 if addon else 8):
                text = read(file.name, name).decode(errors="replace")
                told["texts"][name] = text[:70000 if addon else 3000]
        return told


def main():
    part, parts = map(int, sys.argv[1].split("/"))
    for game in json.load(open(f"{survey.HERE}/wanted.json"))[part::parts]:
        told = {"game": game["game"], "sources": [], "errors": []}
        seen = set()
        for url in game["urls"]:
            if url in seen or NOT_THEIRS.search(survey.repo(url) or ""):
                continue
            seen.add(url)
            try:
                name, releases = survey.releases_of(url)
                releases = [r for r in releases if r["assets"]]
                if len(releases) > 60:  # many games in one place: only those whose file sounds like this one
                    releases = [r for r in releases if max([survey.fits(a["name"].rsplit(".", 1)[0], game["game"]) for a in r["assets"]]) > .7]
                for release in sorted(releases, key=lambda r: r["prerelease"])[:1]:
                    found = []
                    for asset in release["assets"][:16]:
                        if NOT_NEEDED.search(asset["name"]) or asset["size"] > 150e6:
                            found.append({"name": asset["name"], "size": asset["size"]})
                            continue
                        found.append(inside(asset, survey.get(asset["browser_download_url"])))
                    told["sources"].append({"repo": name, "tag": release["tag_name"], "assets": found})
            except Exception as error:
                told["errors"].append(f"{url}: {error!r}"[:200])
        data = base64.b64encode(gzip.compress(json.dumps(told).encode())).decode()
        for at in range(0, len(data), 4000):
            print("DATA", game["game"].replace(" ", "_"), data[at:at + 4000])
        print("DATA", game["game"].replace(" ", "_"), "END", flush=True)


main()
