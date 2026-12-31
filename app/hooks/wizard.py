"""Answers the settings wizard: which settings a game has, and how many checks a choice of settings gives.

Reads one JSON question per line and prints one JSON answer per line, so Archipelago only has to load once."""
import inspect
import json
import os
import random
import re
import sys
from argparse import Namespace

# Add-ons print all sorts of things, and so do the programs they run. Only answers may go where the launcher reads.
answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
os.dup2(2, 1)
sys.stdout = sys.stderr

import settings  # noqa: E402
settings.no_gui = True  # some add-ons ask for a file as soon as they load
import frapelago_mend  # noqa: E402
import Utils  # noqa: E402
from BaseClasses import CollectionState, MultiWorld  # noqa: E402
from Options import Choice, NamedRange, Range, Removed, Toggle, Visibility, get_option_groups  # noqa: E402
from worlds import AutoWorld  # noqa: E402
frapelago_mend.settle()

world_type = AutoWorld.AutoWorldRegister.world_types[sys.argv[1]]
types = world_type.options_dataclass.type_hints
LAST = ("progression_balancing", "accessibility")  # every game has these, and few people need them


def words(text):
    """An add-on's explanation as plain sentences."""
    text = re.sub(r"``|\*\*|\\(?=\W)", "", inspect.cleandoc(text or ""))
    return re.sub(r"(?<!\n)\n(?![\n\-*])", " ", text).strip()


def label(name):
    return name.replace("_", " ").title() if name.islower() or "_" in name else name


def describe(name, option):
    """What the wizard needs to ask about one setting, or None for the ones that need a text editor."""
    told = {"name": name, "title": getattr(option, "display_name", label(name)), "about": words(option.__doc__)}
    if issubclass(option, Toggle):
        return {**told, "kind": "toggle", "default": bool(option.default)}
    if issubclass(option, Choice):
        choices = [{"value": option.name_lookup[i], "title": option.get_option_name(i)} for i in sorted(option.name_lookup)]
        default = option.name_lookup.get(option.default, option.default)
        if default == "random":
            choices.append({"value": "random", "title": "Random"})
        return {**told, "kind": "choice", "default": default, "choices": choices} if len(choices) > 1 else None
    if issubclass(option, Range):
        named = [{"value": v, "title": label(k)} for k, v in option.special_range_names.items()] if issubclass(option, NamedRange) else []
        default = option.default if isinstance(option.default, int) else option.range_start
        return {**told, "kind": "range", "default": default, "min": option.range_start, "max": option.range_end, "named": named}
    return None


def questions():
    pages, last = [], []
    for title, group in get_option_groups(world_type, Visibility.simple_ui).items():
        if title == "Item & Location Options":
            continue
        asked = [q for q in (describe(n, o) for n, o in group.items() if not issubclass(o, Removed)) if q]
        last += [q for q in asked if q["name"] in LAST]
        asked = [q for q in asked if q["name"] not in LAST]
        if asked:
            pages.append({"title": title, "questions": asked})
    if last:
        pages.append({"title": "Fine tuning", "questions": last})
    return {"pages": pages, "presets": presets({q["name"]: q for page in pages for q in page["questions"]})}


def presets(asked):
    found = []
    for title, chosen in world_type.web.options_presets.items():
        options = {}
        for name, value in chosen.items():
            if name not in types:
                continue
            if value != "random":
                value = types[name].from_any(value)
                value = plain(value)
            options[name] = value
        found.append({"title": label(title), "options": options})
    return found


def plain(option):
    if isinstance(option, Toggle):
        return bool(option.value)
    if isinstance(option, Choice):
        return option.current_key
    return sorted(option.value) if isinstance(option.value, (set, frozenset)) else option.value


def checks(options):
    """Lay the game out as Archipelago would, without hiding any items, and count the places to check."""
    multiworld = MultiWorld(1)
    multiworld.game[1] = world_type.game
    multiworld.player_name = {1: "Player"}
    multiworld.set_seed(1)
    random.seed(1)
    multiworld.set_options(Namespace(**{name: {1: option.from_any(options.get(name, option.default))} for name, option in types.items()}))
    multiworld.state = CollectionState(multiworld)
    for step in ("generate_early", "create_regions", "create_items", "set_rules", "connect_entrances", "generate_basic"):
        AutoWorld.call_all(multiworld, step)
    return sum(place.address is not None for place in multiworld.get_locations(1))


def answer(question):
    if question["ask"] == "questions":
        return questions()
    if question["ask"] == "file":
        told = Utils.parse_yaml(question["text"])
        return {"name": str(told["name"]), "options": told[world_type.game]}
    return {"checks": checks(question["options"])}


print("{}", file=answers, flush=True)  # loaded
for line in sys.stdin:
    try:
        reply = answer(json.loads(line))
    except Exception as error:  # an add-on can fail in any way it likes
        print(repr(error), file=sys.stderr, flush=True)
        reply = {"error": True}
    print(json.dumps(reply), file=answers, flush=True)
