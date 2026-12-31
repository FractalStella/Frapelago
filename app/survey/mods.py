"""Looks inside a game's mod to see which mod loader it's made for and what else it needs, without having the game."""
import io
import os
import re
import zipfile

import dnfile

LOADERS = {"bepinex", "bepinex.core", "bepinex.unity.mono", "bepinex.unity.il2cpp", "bepinex.il2cpp", "bepinex.unity", "melonloader"}
# What a loader, the game or .NET itself brings. Anything else has to come with the mod.
GIVEN = re.compile(r"(?i)^(bepinex.*|melonloader.*|0?harmony.*|mono(mod)?(\..*)?|mscorlib|netstandard|system(\..*)?|microsoft\.(csharp|win32.*|bcl.*)|unity.*|assembly-csharp.*|"
                   r"il2cpp.*|windowsbase|presentation.*|semver.*|tomlet|assetripper.*|accessibility)$")


def references(data):
    try:
        file = dnfile.dnPE(data=data)
        tables = file.net.mdtables
        return str(tables.Assembly.rows[0].Name), {str(r.Name): f"{r.MajorVersion}.{r.MinorVersion}" for r in tables.AssemblyRef.rows}
    except Exception:
        return None  # not .NET


def inspect(name, data):
    """What's in one download, or None if there's no mod for a loader in it."""
    if name.lower().endswith(".dll"):
        files = {name: data}
        names = [name]
    else:
        archive = zipfile.ZipFile(io.BytesIO(data))
        names = [n.replace("\\", "/") for n in archive.namelist()]
        files = {n.replace("\\", "/"): archive.read(n) for n in archive.namelist() if n.lower().endswith(".dll")}
    known = {n: r for n, d in files.items() if (r := references(d))}
    mods = {n: refs for n, (own, refs) in known.items() if any(r.lower() in LOADERS for r in refs)
            and own.lower() not in LOADERS and not re.search(r"(?i)(^|/)(BepInEx/core|MelonLoader)/", n)}
    if not mods:
        return None
    have = {own.lower() for own, _ in known.values()} | {os.path.basename(n)[:-4].lower() for n in files}
    needed = {r for n, (_, refs) in known.items() if not re.search(r"(?i)(^|/)(BepInEx/core|MelonLoader)/", n) for r in refs}
    return {
        "file": name,
        "loader": sorted({f"{r} {v}" for refs in mods.values() for r, v in refs.items() if r.lower() in LOADERS}),
        "game": sorted({r for refs in mods.values() for r in refs if re.match(r"(?i)assembly-csharp|il2cpp", r)})[:6],
        "net": sorted({f"{r} {v}" for refs in mods.values() for r, v in refs.items() if r in ("mscorlib", "netstandard", "System.Runtime")}),
        "mods": sorted(mods)[:12],
        "missing": sorted(r for r in needed if r.lower() not in have and not GIVEN.match(r))[:12],
        "brings_loader": any(re.search(r"(?i)(^|/)(winhttp|version|doorstop.*)\.(dll|ini)$", n) for n in names),
        "names": [n for n in names if not n.endswith("/")][:60],
    }
