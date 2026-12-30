"""Loads one add-on (or one of Archipelago's own games) and reports what the launcher would need to run it.
Usage, inside an Archipelago folder: look.py out.json [game]. Without a game it looks at whatever is in custom_worlds."""
import json
import re
import sys
import unicodedata

out, only = sys.argv[1], (sys.argv[2:] or [None])[0]
sys.argv = sys.argv[:1]
sys.path.insert(0, ".")
report = {"worlds": [], "errors": []}


def attempt(where, work):
    try:
        return work()
    except BaseException as error:
        report["errors"].append(f"{where}: {type(error).__name__}: {error}"[:400])


import frapelago_mend  # noqa: E402
import worlds  # noqa: E402
frapelago_mend.settle()
from worlds import AutoWorld, Files, LauncherComponents  # noqa: E402

own = lambda module: "custom_worlds" in (getattr(sys.modules.get(module), "__file__", "") or "")  # noqa: E731
top = lambda module: ".".join(module.split(".")[:2])  # noqa: E731
report["failed"] = [str(f) for f in getattr(worlds, "failed_world_loads", [])]


def plain(name):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())


found = {n: w for n, w in AutoWorld.AutoWorldRegister.world_types.items() if (plain(n) == plain(only) if only else own(w.__module__))}
modules = {top(w.__module__) for w in found.values()}


def fields(group):  # never reads the values themselves, because that opens a window asking for the file
    import settings
    listed = []
    for name, kind in type(group).__annotations__.items():
        default = getattr(type(group), name, None)
        kind = type(default) if default is not None else kind
        if isinstance(kind, type) and issubclass(kind, settings.Path):
            listed.append({"name": name, "kind": next((b.__name__ for b in kind.__mro__ if b.__module__ == "settings"), ""),
                           "about": getattr(kind, "description", None), "copy_to": getattr(kind, "copy_to", None),
                           "exe": bool(getattr(kind, "is_exe", False)), "md5s": [str(m) for m in getattr(kind, "md5s", [])],
                           "default": str(default)})
    return listed


for name, world in found.items():
    told = {"game": name, "module": world.__module__, "hidden": world.hidden, "options": len(world.options_dataclass.type_hints),
            "tutorials": attempt("tutorials", lambda: [t.link for t in world.web.tutorials])}
    told["settings_key"] = getattr(world, "settings_key", None)
    told["files"] = attempt("settings", lambda: fields(world.settings) if world.settings is not None else [])
    report["worlds"].append(told)


def patches():
    return [{"game": g, "ending": p.patch_file_ending, "result": getattr(p, "result_file_ending", None),
             "bases": [b.__name__ for b in p.__mro__[1:4]]}
            for g, p in Files.AutoPatchRegister.patch_types.items() if top(p.__module__) in modules]


def bizhawk():
    from worlds._bizhawk.client import AutoBizHawkClientRegister as register
    return [{"systems": s, "game": c.game, "suffix": getattr(c, "patch_suffix", None)} for s, h in register.game_handlers.items()
            for c in h.values() if top(type(c).__module__) in modules]


def sni():
    from worlds.AutoSNIClient import AutoSNIClientRegister as register
    return [{"game": g, "suffix": getattr(c, "patch_suffix", None)} for g, c in register.game_handlers.items() if top(type(c).__module__) in modules]


def components():
    listed = []
    for c in LauncherComponents.components:
        module = getattr(c.func, "__module__", "") or ""
        if c.game_name in found or top(module) in modules:
            listed.append({"name": c.display_name, "type": str(c.type), "script": c.script_name, "uri": c.supports_uri,
                           "game": c.game_name, "func": f"{module}.{getattr(c.func, '__name__', '')}",
                           "suffixes": getattr(c.file_identifier, "suffixes", None)})
    return listed


report["patches"] = attempt("patches", patches)
report["bizhawk"] = attempt("bizhawk", bizhawk)
report["sni"] = attempt("sni", sni)
report["components"] = attempt("components", components)
json.dump(report, open(out, "w"), default=str)
