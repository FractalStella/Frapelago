"""Small repairs for add-ons that were made for an older or newer Archipelago than ours.

Import this before the add-ons load, and call settle() after."""
import dataclasses
import enum

import BaseClasses
import Options
import rule_builder
import settings
import Utils

# What a game gets where its own settings can't make a game. All of these are choices its author offers.
BETTER = {
    "Sonic 3 & Knuckles": {"big_rings_goal": "doomsday", "big_rings_to_check": 40},
    "A Bug's Life": {"enable_enemy_25": 1, "enable_enemy_50": 1, "enable_enemy_75": 1, "enable_enemy_100": 1, "enable_grain_all": 1, "enable_flik_all": 1, "enable_flik_individual": 1},
    "Peaks of Yore": {"enable_fundamentals": 1, "enable_intermediate": 1},
    "One Step From Eden": {"total_heroes": 6},
    "Zelda's Adventure GDX": {"enemysanity": 1},
}


def older_options(self, name):
    """Settings used to be found by name in the shared game itself, listed by player."""
    found = {p: getattr(o, name) for p, w in self.__dict__.get("worlds", {}).items() if (o := getattr(w, "options", None)) and hasattr(o, name)}
    if name.startswith("__") or not found:
        raise AttributeError(f"'MultiWorld' object has no attribute '{name}'")
    return found


def not_in_ours(name):
    """Some add-ons bring this along for when it is missing. Ours has the same name, but not all they need."""
    raise AttributeError(name) if name.startswith("__") else ModuleNotFoundError(f"No module named 'rule_builder.{name}'")


def any_version(version, exactly=Utils.tuplize_version):
    """Versions such as 2.2, which should be 2.2.0. One of them stops all add-ons from loading."""
    return exactly(".".join([*version.split("."), "0", "0"][:3]))


Utils.tuplize_version = any_version
BaseClasses.MultiWorld.__getattr__ = older_options
BaseClasses.CollectionState.item_count = BaseClasses.CollectionState.count
rule_builder.__getattr__ = not_in_ours


def with_a_puzzle(world, begin):
    """Without a puzzle of the player's own, take one of ours."""
    def generate_early(self):
        o = self.options
        if not any(getattr(getattr(o, name, None), "value", "") for name in ("puz_file_path", "puz_file_contents", "puzzle_library_glob")):
            import frapelago_crosswords
            o.puz_file_contents.value = self.random.choice(frapelago_crosswords.PUZZLES)
        begin(self)
    world.generate_early = generate_early


def with_plain_minecraft(world, begin):
    """Without a list from the player's own mods, take what Minecraft has by itself."""
    def generate_early(self):
        if not self.options.checks.value:
            import frapelago_advancements
            self.options.checks.value = frapelago_advancements.checks()
        begin(self)
    world.generate_early = generate_early


def with_the_game(world):
    """This one looks for the game in Archipelago's own folder. The player's copy is where they told us."""
    import sys
    package = sys.modules[world.__module__]
    package.MPADVClient.patch_suffix = ".apmpadv"
    world.__annotations__ = {**world.__dict__.get("__annotations__", {}), "settings": package.MPADVSettings}

    def theirs(name, *how, **more):
        if name == "Mario Party Advance (USA).gba":
            try:
                name = Utils.user_path(str(settings.get_settings()["mpadv_options"]["rom_file"]))
                return open(name, *how, **more)
            except FileNotFoundError:
                raise FileNotFoundError(f"{name} does not exist, but MPADVSettings.rom_file is required")
        return open(name, *how, **more)
    sys.modules[package.Rom.__module__].open = theirs
    package.MPADVSettings.MPADVRomFile.md5s = [package.Rom.hash]
    settings._world_settings_name_cache_updated = False


def settle():
    """Once the add-ons are loaded: give every setting a default that it allows itself."""
    settings._world_settings_name_cache_updated = False  # an add-on that looks at its settings while it loads would leave out the ones after it
    from worlds.AutoWorld import AutoWorldRegister
    for world in AutoWorldRegister.world_types.values():  # before anything looks at any settings, because one that can't be read hides them all
        if isinstance(kind := world.__dict__.get("__annotations__", {}).get("settings"), str) and "type[" in kind:
            world.__annotations__["settings"] = kind.rpartition("type[")[2].rstrip("]")
    for game, world in AutoWorldRegister.world_types.items():
        if getattr(world, "option_definitions", None) and world.options_dataclass is Options.PerGameCommonOptions:  # how settings were listed before
            world.options_dataclass = dataclasses.make_dataclass("TheirOptions", world.option_definitions.items(), bases=(Options.PerGameCommonOptions,))
        if game == "Crossword":
            with_a_puzzle(world, world.generate_early)
        if game == "Modded Minecraft":
            with_plain_minecraft(world, world.generate_early)
        if game == "Mario Party Advance":
            with_the_game(world)
        for name, option in world.options_dataclass.type_hints.items():
            if isinstance(getattr(option, "default", None), enum.IntEnum):  # written down, those look like other words
                option.default = int(option.default)
            better = BETTER.get(game, {}).get(name)
            if better is not None:
                option.default = option.from_any(better).value
            elif isinstance(option, type) and issubclass(option, Options.Range) and isinstance(option.default, int):
                low, high = (option.range_start, option.range_end)
                named = getattr(option, "special_range_names", {}).values()
                if not low <= option.default <= high and option.default not in named:
                    option.default = min(max(option.default, low), high)
            elif isinstance(option, type) and issubclass(option, Options.Choice) and isinstance(option.default, int):
                try:
                    if option.name_lookup and option.default not in option.name_lookup:
                        option.default = min(option.name_lookup)
                except AttributeError:  # some work out their choices from their own settings, which can't be read yet
                    pass
