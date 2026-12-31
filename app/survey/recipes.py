"""What it takes to set up each game that needs more than its add-on: read from every author's guide and code, one by one.

A recipe starts from what the survey found (the game's number in Steam, its Archipelago program, its guide) and adds the
rest. `core/src/games.rs` explains the parts."""

import os
import re

RECIPES = {}
ONLY_WINDOWS = dict(windows_only=True)


def add(name, **recipe):
    assert name not in RECIPES, name
    RECIPES[name] = recipe


def get(repo, file, to, **more):
    return {"repo": repo, "file": file, "to": to, **more}


# Some mods may only be handed out by their own site. The launcher opens it, and the player shows it the download.
def theirs(title, page, has):
    return {"setting": "frapelago.", "title": title, "page": page, "has": has}


def steam(*names, **more):
    """The game is opened from Steam, and its Archipelago program does the rest."""
    for name in names:
        add(name, **{"open": [["steam"]], **more})


def console(kind, bios, name, version, setting=None, md5=None, settings=(), **more):
    """A game for an emulator that its Archipelago program finds by itself."""
    files = [{"setting": setting or "frapelago.", "title": f"{name.split(' (')[0]} ({version})", **({"md5s": [md5]} if md5 else {})}]
    if bios:
        files.append({"setting": f"frapelago.{bios}_bios", "title": {"ps2": "your PlayStation 2's BIOS", "ps1": "your PlayStation's BIOS"}[bios]})
    add(name, **{"files": files, "emulator": {"kind": kind, **({"settings": list(settings)} if settings else {})}, "open": [["emulator", "{file}"]], **more})


def ps2(name, version, **more):
    console("pcsx2", "ps2", name, version, **more)


def ps1(name, version, **more):
    console("duckstation", "ps1", name, version, windows_only=True, client=None, type_in=True, **more)


# PlayStation 2
for name, version in {
    "Dragon Ball Z: Budokai 3": "USA", "Dragon Ball Z: Budokai Tenkaichi 2": "USA", "Sly Cooper and the Thievius Raccoonus": "USA", "Sly 2: Band of Thieves": "USA",
    "Sly 3: Honor Among Thieves": "USA", "The Legend of Spyro: Dawn of The Dragons": "USA", "Ratchet & Clank 3: Up Your Arsenal": "USA, Europe or Japan",
    "Mortal Kombat: Shaolin Monks": "USA", "Mercenaries: Playground of Destruction": "USA", "Armored Core 3": "USA", "Scooby-Doo! Unmasked": "USA, version 1.01",
    "Ape Escape 2": "USA or Europe", "Ape Escape 3": "USA",
}.items():
    ps2(name, version)
ps2("Road Trip Adventure", "USA", setting="roadtrip_options.iso_file", md5="e1598a1a2b1a296dbeae90927172d52a")
ps2("Burnout 3: Takedown", "USA", get=[get("Metasura/Burnout3Archipelago", r"(?i).*BEBF8793\.pnach", "{emulator}/patches"), get("Metasura/Burnout3Archipelago", r"(?i).*BEBF8793\.pnach", "{emulator}/cheats")],
    settings=["EmuCore.EnableCheats=true"])
# These make the player's own version of the game first, and open it themselves.
ps2("Ratchet & Clank 2: Going Commando", "USA", setting="rac2_options.iso_file", open=[], **{"write": []}, )
RECIPES["Ratchet & Clank 2: Going Commando"]["settings"] = {"rac2_options.iso_start": "{program}"}
ps2("Taz: Wanted", "USA, as a .bin", setting="tazwanted_options.vanilla_bin", open=[])
RECIPES["Taz: Wanted"]["settings"] = {"tazwanted_options.pcsx2_path": "{program}"}
ps2("Tony Hawk's American Wasteland", "USA, Collector's Edition", get=[get("TheLivingShadow97/THAWAPClient", r"THAWAPClient\.[vV][\w.-]*\.zip", "{own}")],
    open=[["{own}/THAWAPClient.Desktop.exe"], ["emulator", "{file}"]], client=None, windows_only=True, type_in=True)
ps2("Dark Cloud 1", "USA", get=[get("Lizardman175/DC1AP", r"DC1AP_[\w.-]*\.exe", "{own}=DC1AP.exe"), get("Lizardman175/DC1AP", r"SCUS-97111_A5C05C78\.pnach", "{emulator}/cheats")],
    settings=["EmuCore.EnableCheats=true"], write=[{"to": "{own}/dc1_settings.json", "text": '{"Host": "{address}", "Slot": "{name}"}'}],
    open=[["{own}/DC1AP.exe"], ["emulator", "{file}"]], client=None, windows_only=True, type_in=True)

# PlayStation. Their programs look into the emulator, which only works on Windows.
CONNECTION = [{"to": "{own}/connection.json", "text": '{"slot": "{name}", "host": "{address}"}'}]
ps1("MediEvil 2", "USA", get=[get("riezahughes/Medievil2APClient", r"(?i)Medievil2Archipelago_[\w.-]*x64\.exe", "{own}=Client.exe")], open=[["emulator", "{file}"], ["{own}/Client.exe"]])
ps1("MediEvil (1998)", "Europe", get=[get("riezahughes/MedievilArchipelagoClient", r"(?i)MedievilArchipelago_[\w.-]*x64\.exe", "{own}=Client.exe")], open=[["emulator", "{file}"], ["{own}/Client.exe"]])
ps1("Mega Man Legends", "USA", get=[get("functorial/MMLAP", r"(?i)mmlap[\w.-]*\.zip", "{own}")], write=CONNECTION, open=[["emulator", "{file}"], ["{own}/MMLAP.Desktop.exe"]])
ps1("Puzzle Bobble 4", "USA", get=[get("HishLeo/PuzzleBobble4forArchipelago", r"PuzzleBobble4ArchipelagoClient\.exe", "{own}")], open=[["emulator", "{file}"], ["{own}/PuzzleBobble4ArchipelagoClient.exe"]])
SLOWER = ["CPU.ExecutionMode=Interpreter", "Main.RunaheadFrameCount=0"]
ps1("Crash Bandicoot 2: Cortex Strikes Back", "Europe", settings=SLOWER, get=[get("Sim10XXX/C2AP", r"C2AP\.Desktop\.exe", "{own}")], open=[["emulator", "{file}"], ["{own}/C2AP.Desktop.exe"]])
ps1("Spyro 3: Year of the Dragon", "USA", settings=SLOWER, get=[get("Uroogla/S3AP", r"(?i)s3ap[\w.-]*\.zip", "{own}", only="[^/]*/")], write=CONNECTION, open=[["emulator", "{file}"], ["{own}/S3AP.Desktop.exe"]])
ps1("Crash Bandicoot 3: Warped", "USA or Europe", settings=SLOWER, dotnet="9.0", get=[get("LimeDreaming/C3AP", r"(?i)C3AP-Client[\w.-]*\.zip", "{own}", only="[^/]*/")],
    open=[["emulator", "{file}"], ["{own}/C3AP Client.exe"]])

# PlayStation Portable
console("ppsspp", None, "K-On! After School Live!!", "Japan, or with the English translation")
console("ppsspp", None, "Monster Hunter Freedom Unite", "USA or Europe, or Monster Hunter Portable 2nd")
RECIPES["Monster Hunter Freedom Unite"]["settings"] = {"mhfu_options.auto_start": "false"}
console("ppsspp", None, "Final Fantasy 1 (PSP)", "20th Anniversary Edition, USA", open=[], write=[{"to": "{ap}/ff1psp/launcher.json", "text": '{"ppsspp": "{program}", "iso": "{file}"}'}])

# Steam games that stay as they are. The Archipelago program looks into the open game, which most only do on Windows.
steam("Pinball FX", "Super Hexagon", "Grandia HD Remaster", "Lego Star Wars: The Complete Saga", "Riven", "Peggle Nights", "Peggle Deluxe", "Mirror's Edge", "POOLS",
      "Recettear: An Item Shop's Tale", "Severed Steel", "Zuma Deluxe", **ONLY_WINDOWS)
CLOUD = "In Steam, right-click the game, press Properties, and turn off keeping saves in the Steam Cloud."
steam("Black Market of Bulletphilia ~ 100th Black Market (Touhou 18.5)", "Yu-Gi-Oh! Legacy of the Duelist: Link Evolution", once=CLOUD, **ONLY_WINDOWS)

# The program needs to know where the game is, and changes it while we keep the original.
steam("Wargroove", settings={"wargroove_options.root_directory": "{game}", "wargroove_options.save_directory": "{roaming}"}, keep=["{game}/mods/ArchipelagoMod"])
steam("Wargroove 2", settings={"wargroove2_options.root_directory": "{game}", "wargroove2_options.save_directory": "{roaming}"})
steam("Rabi-Ribi", settings={"rabi_ribi.world_options.game_installation_path": "{game}"}, **ONLY_WINDOWS)
steam("Grim Dawn", settings={"grim_dawn_options.grimDawnInstallPath": "{game}"}, say=["/patch"], **ONLY_WINDOWS)
steam("Age of Empires IV", **{"steam": 1466860})
steam("Deadlock")
add("UFO 50", settings={"ufo_50_settings.exe_path": "{game}/ufo50.exe"}, open=[], **ONLY_WINDOWS)
add("The Messenger", settings={"messenger_settings.game_path": "{game}/TheMessenger.exe"}, keep=["{game}/TheMessenger_Data/Managed", "{game}/Mods"], open=[])
add("Dicey Dungeons", settings={"diceydungeons_options.install_folder": "{game}"}, say=["/patch", "/dicey"], open=[], **ONLY_WINDOWS)
add("Viscera Cleanup Detail", settings={"viscera_cleanup_detail_options.install_folder": "{game}"}, open=[], **ONLY_WINDOWS)
steam("Sven Co-op", settings={"half_life_sven_settings.game_folder": "{game}"}, say=["/install"], keep=["{game}/svencoop/default_plugins.txt"], open=[], then=[["steam"]],
      once="In Sven Co-op, start a server with one of the Half-Life maps.")
# These make a changed copy of the game and leave the player's own alone.
add("DELTARUNE", get=[get("Tenebrosful/DeltaruneAP-mod", r"archipelago-[\w.-]*_bsdiff\.zip", "{ap}/DELTARUNE_PATCH")], say=["/auto_patch {game}"], open=[], then=[["{ap}/DELTARUNE/DELTARUNE.exe"]], type_in=True)
add("Undertale", say=["first:/savepath {local}/UNDERTALE", "/auto_patch {game}"], open=[], then=[["{ap}/Undertale/UNDERTALE.exe"]])
add("Isles of Sea and Sky", say=["first:/savepath {local}/IslesOfSeaAndSky", "/auto_patch {game}"], open=[], settings={"isles_of_sea_and_sky_options.data_file": "{game}/data.win"},
    then=[["{ap}/IslesOfSeaAndSky/IslesOfSeaAndSky.exe", "-game", "{ap}/IslesOfSeaAndSky/data.win"]])
add("Freddy Fazbear's Pizzeria Simulator", get=[get("", "{game}/Pizzeria Simulator.exe", "{ap}/FFPS Game")], say=["first:/savepath {roaming}/MMFApplications", "/patch"], open=[], then=[["{ap}/FFPS Game/FFPS Mod.exe"]])
add("Ultimate Custom Night", get=[get("", "{game}/Ultimate Custom Night.exe", "{ap}/UCN")], say=["/patch"], open=[], then=[["{ap}/UCN/UCN Archipelago.exe"]], **ONLY_WINDOWS)
add("SteamWorld Dig 2", say=["/auto_patch {game}", "/launch"], open=[], **ONLY_WINDOWS)
add("Gato Roboto", say=["/auto_patch {game}"], keep=["{game}/data.win"], open=[], then=[["steam"]], windows_only=False)
# Mods with a program of their own.
SKYTRAILS = [get("Aureole-Suite/LB-ARK", r"d3dxof\.dll", "{game}"), get("Aureole-Suite/Factoria", r"factoria\.exe", "{game}"), get("akatatsu27/FalcomToolsCollection", r"T_MAGIC_Converter\.7z", "{game}"),
             get("tdkollins/FalcomToolsCollection", r"(?i)AS_Converter.*\.(7z|zip)", "{game}")]
add("The Legend of Heroes: Trails in the Sky the 3rd", settings={"tits_the_3rd_options.game_installation_path": "{game}"}, get=SKYTRAILS, open=[], then=[["{game}/ed6_win3_DX9.exe"]], **ONLY_WINDOWS)
BEPINEX5 = {bits: get("BepInEx/BepInEx", rf"BepInEx_(win_)?{bits}_5\..*\.zip", "{game}") for bits in ("x64", "x86")}
steam("Return of the Obra Dinn", get=[BEPINEX5["x86"], get("https://gitlab.com/obra-dinn-archipelago/mod", r"(?i).*\.zip", "{game}/BepInEx/plugins")])
add("Devil May Cry 3", steam=631510, get=[get("ashindigo/DMCHDLoader", r"DMCHDLoader-[\w.-]*\.zip", "{game}"), get("AshIndigo/DMC3ArchipelagoClient", r"DMC3-Archipelago-[\w.-]*\.zip", "{game}")],
    open=[["{game}/dmc3.exe"]])
steam("Civilization V", steam=8930, settings={"civv_settings.mods_folder_path": "{documents}/My Games/Sid Meier's Civilization 5/MODS"},
      change=[{"to": "{documents}/My Games/Sid Meier's Civilization 5/config.ini", "find": "EnableTuner = 0", "with": "EnableTuner = 1"}], once="In the game, open Mods, turn on CivVAPMod, then press Single Player.", **ONLY_WINDOWS)
steam("Civilization VI", steam=289070, get=[get("hesto2/civilization_archipelago_mod", r".*\.zip", "{documents}/My Games/Sid Meier's Civilization VI/Mods")],
      patch=get("", "", "{documents}/My Games/Sid Meier's Civilization VI/Mods/civilization_archipelago_mod"),
      change=[{"to": "{local}/Firaxis Games/Sid Meier's Civilization VI/AppOptions.txt", "find": "EnableTuner 0", "with": "EnableTuner 1"}],
      once="In the game, open Additional Content, then Mods, and turn on the Archipelago mod. Start a single player game with the Gathering Storm rules.", **ONLY_WINDOWS)
steam("Pinball FX3", steam=442120, **ONLY_WINDOWS)
steam("PGA TOUR 2K23", steam=1588010, **ONLY_WINDOWS)
steam("Tony Hawk's Pro Skater 1 + 2", steam=2395210, **ONLY_WINDOWS)
steam("Touhou Fuujinroku ~ Mountain of Faith", steam=1100140, **ONLY_WINDOWS)
add("Feeding Frenzy 2", steam=3390, settings={"feeding_frenzy_2_options.game_directory": "{game}"}, say=["call:feeding_frenzy_2.Client.launch_game"], open=[], **ONLY_WINDOWS)

# Games from elsewhere. The player shows us the folder once.
add("Touhou Youyoumu ~ Perfect Cherry Blossom", program="th07.exe", open=[["{game}/th07.exe"]], **ONLY_WINDOWS)
add("Touhou Eiyashou ~ Imperishable Night", program="th08.exe", open=[["{game}/th08.exe"]], **ONLY_WINDOWS)
add("FNAF World", program="fnaf-world.exe", get=[get("", "{game}/fnaf-world.exe", "{ap}/FNaFW Game")], say=["first:/savepath {roaming}/MMFApplications", "/patch"], open=[], then=[["{ap}/FNaFW Game/FNaFW Modded.exe"]], **ONLY_WINDOWS)
add("Saving Princess", program="Saving Princess v0_8.exe", settings={"saving_princess_settings.exe_path": "{game}/Saving Princess v0_8.exe"}, open=[], **ONLY_WINDOWS)
# The game is the program, or it only watches what the player does elsewhere.
for name in ("2048.0", "Codeforces"):
    add(name, open=[])
add("Heroes of the Storm", open=[], once="Start Heroes of the Storm the way you always do. The helper that opens here watches your matches.", **ONLY_WINDOWS)
add("Fall Guys", open=[], once="Start Fall Guys the way you always do. The helper that opens here watches your rounds.", **ONLY_WINDOWS)
add("Starcraft 2", open=[], say=["/download_data"], once="You need StarCraft II, which is free on Battle.net. Pick a mission in the window that opens here, and it starts the game for you.", **ONLY_WINDOWS)
# Free games: we bring all of it.
add("ChecksFinder", get=[get("jonloveslegos/ChecksFinder", r"ChecksFinder_win\.zip", "{own}", linux=r"ChecksFinder_linux\.zip", only="[^/]*/")], open=[["{own}/ChecksFinder.exe"]], open_on_linux=[["{own}/ChecksFinder.x86_64"]],
    client=None, type_in=True)
add("Scorpion Swamp", get=[get("LegendofFantasy/Scorpion-Swamp-Companion", r"ScorpionSwamp-[\w.-]*-win\.zip", "{own}", only="[^/]*/")], open=[["{own}/ScorpionSwamp.exe"]], once="You play this one next to the book Scorpion Swamp.")
# In the browser.
add("Suikapelago", open=[["https://starwort.github.io/suikapelago/"]], client=None, type_in=True)
add("Poképelago", open=[["https://pokepelago.ap-pie.com/"]], client=None, type_in=True)

ps2("Ratchet & Clank: Size Matters", "USA, Europe or Japan", get=[get("Panguu/Archipelago-RaCSM", rf"{n}\.pnach", f"{{emulator}}/{folder}") for n in ("SCUS-97615_8661F7BA", "SCES-55019_FCB981D5", "SCPS-15120_9ADCF7AF") for folder in ("cheats", "patches")],
    settings=["EmuCore.EnableCheats=true"])
ps2(".hack//INFECTION", "USA")

# Steam games with a mod and a program
WILLOW = get("bl-sdk/willow2-mod-manager", r"willow2-sdk\.zip", "{game}")
for name in ("Borderlands 2", "Borderlands The Pre-Sequel"):
    steam(name, get=[WILLOW, get("EdricY/Bouncy-Loot-God", r"BouncyLootGod\.sdkmod", "{game}/sdk_mods"), get("=https://raw.githubusercontent.com/juso40/bl2sdk-mods/main/coroutines/coroutines.sdkmod", ".*", "{game}/sdk_mods")],
          write=[{"to": f"{{game}}/sdk_mods/settings/{n}.json", "text": '{"enabled": true}'} for n in ("BouncyLootGod", "coroutines")], once="If your items don't show up, open Mods in the game's menu and turn on Bouncy Loot God.")
steam("Dungeon Defenders", get=[get("Haywire32/DD1-AP", r"TotalConversions-[\w.-]*\.zip", "{game}/TotalConversions", only="(?:TotalConversions/)?")], once="In the game, choose the Archipelago version when it asks, then Play Local.", **ONLY_WINDOWS)
steam("Bugsnax", get=[get("robofett28/bugsnax_ap_world", r"SnaxMod\.zip", "{game}", packed=True)], once="Play on save slot 2, and start a new game there.", **ONLY_WINDOWS)
steam("ANIMAL WELL", **ONLY_WINDOWS)
add("7 Days to Die", get=[get("OrcThrowman/7-Days-to-Die-AP", r"Archipelago\.rar", "{game}/Mods")], open=[["{game}/7DaysToDie.exe"]])
steam("Baldur's Gate 3", settings={"bg3.world_options.root_directory": "{local}/Larian Studios/Baldur's Gate 3"},
      get=[get("Norbyte/bg3se", r"BG3SE-Updater-\d+\.zip", "{game}/bin"), get("zane31415/ArchipelagoBG3", r"Archipelago_[\w-]*\.pak", "{local}/Larian Studios/Baldur's Gate 3/Mods")],
      once="The first time, turn on Archipelago in the game's Mod Manager, start a new game, cast the sync scroll once, save and close the game. Then press Play again.")
for name, exe in (("Burger Shop", "BurgerShop.exe"), ("Burger Shop 2", "BurgerShop2.exe")):
    steam(name, get=[get("zsiegel701/Burger-Shop-Archipelago", name.replace(" ", "_") + r"_Archipelago\.zip", "{game}")], settings={name.lower().replace(" ", "_") + "_settings.game_install_path": "{game}"},
          once="In the game, choose the player called Archipelago.", **ONLY_WINDOWS)
steam("The Elder Scrolls Online", get=[get("spencer2585/APESO", r"APESO\.zip", "{documents}/Elder Scrolls Online/live/AddOns/APESO")], settings={"eso_options.mods_folder": "{documents}/Elder Scrolls Online"})
steam("Red Dead Redemption", get=[get("DoctorSpechemen/RDR-AP", r"RDR-AP[\w.-]*\.zip", "{game}", only="[^/]*/1 - Game folder/"), get("K3rhos/RedHookSDK", r"RedHook\.v[\w.-]*\.zip", "{game}")], say=["first:/gamedir {game}"],
      open=[], then=[["steam"]], **ONLY_WINDOWS)
steam("You Have to Win the Game", get=[get("blitzashspear/ap-yhtwtg", r"game[_-]mods\.zip", "{documents}/My Games/You Have to Win the Game", only="game mods/")], once="In the game, choose the Archipelago campaign and start a new game.", **ONLY_WINDOWS)
add("Sternly Worded Adventures", get=[get("ChaoskillerSR/Sternly-Worded-Peninsula", r"Archipelago\.zip", "{roaming}/SternlyWordedAdventures/mods")], open=[["steam"]], client=None,
    write=[{"to": "{roaming}/SternlyWordedAdventures/mods/Archipelago/mount/ap/apconfig.lua", "text": 'return { server = "{address}", slot = "{name}", password = "", overrideDeathlink = false }\n'}],
    change=[], once="In the game, open the Almanac, press Mods, and turn on Archipelago. If you played it with other friends before, take the files persistentSaveData and archipelago_transfer out of the folder SternlyWordedAdventures first, or it starts with what you had there.")


def mod(name, *gets, **more):
    """A mod that goes in the game and connects by itself. The player types in where to."""
    add(name, **{"open": [["steam"]], "get": list(gets), "client": None, "type_in": "write" not in more, **more})


def alone(name, *gets, program, **more):
    """A changed version of the game that lives in a folder of ours."""
    add(name, **{"open": [["{own}/" + program]], "get": list(gets), "client": None, "type_in": "write" not in more, **more})


def godot(name, program, loader, *gets, **more):
    """Godot's mod loader changes the game the first time it opens with it, and then asks to start again."""
    stem = program.removesuffix(".exe")
    mod(name, loader, *gets, open=[["{game}/" + program, "--script", "addons/mod_loader/mod_loader_setup.gd"]],
        keep=[f"{{game}}/{stem}{end}" for end in (".exe", ".pck", "-vanilla.exe", "-vanilla.pck")] + ["{game}/" + program.rpartition("/")[0] + "/override.cfg"],
        once="If the game says that it was set up and has to start again, press OK.", **more)


GML = get("GodotModding/godot-mod-loader", r"ModLoader-Self-Setup_[\w.-]*WIN\.zip", "{game}")

# Steam games with a mod that comes as a download
mod("Lunacid", get("Witchybun/LunacidAPClient", r"(?i)Lunacid[\d.]*\.zip", "{game}"))
mod("Yellow Taxi Goes Vroom", get("soopercool101/YellowTaxiAP", r"YTGVAP[\w.-]*\.zip", "{game}"))
mod("Our Ascent", BEPINEX5["x64"], get("AzuriCaelum/OurAscentAPWorld", r"OurAscentRandomizer\.rar", "{game}/BepInEx/plugins/OurAscentRandomizer"))
mod("Phoenotopia: Awakening", BEPINEX5["x86"], get("Amphyros/Phoenotopia-Awakening-AP-client", r"PhoA-AP-client\.zip", "{game}/BepInEx/plugins/PhoA-AP-client"))
mod("Pseudoregalia", get("pseudoregalia-modding/pseudoregalia-archipelago", r"pseudoregalia-archipelago\.zip", "{game}"))
mod("Monster Hunter Rise", get("praydog/REFramework", r"MHRISE\.zip", "{game}"), get("LittleLudroth/MHRise-APWorld", r"mhrise-client\.zip", "{game}"))
mod("Crash Bandicoot N. Sane Trilogy", get("randomcodegen/CrashNST-AP", r"CrashNST-AP-Client-x64\.zip", "{game}"), once="The game connects by itself. If it doesn't, press F1 and type /connect.")
mod("Ender Magnolia: Bloom In The Mist", get("Trexounay/EnderMagnolia.Randomizer", r"EnderMagnolia\.Randomizer\.zip", "{game}/EnderMagnolia/Binaries/Win64"))
mod("Luftrausers", get("Lindenk/luftrapelago", r"version\.dll", "{game}/bin"))
mod("Ys Origin", get("4rtefakt/ys-origin-archipelago", r"dinput8\.dll", "{game}"))
mod("Halo The Master Chief Collection", get("spencer2585/MCC-AP", r"HaloAP\.zip", "{game}/MCC/Binaries/Win64"), open=[["{game}/MCC/Binaries/Win64/HaloAP_launcher.exe"]], **ONLY_WINDOWS)
mod("Dragon Quest III HD-2D Remake", get("ZigzagAwaka/DQ3AP", r"dq3ap_v[\w.-]*\.zip", "{game}", only="[^/]*/"))
mod("MIO: Memories in Orbit", get("MIO-Modding/mod-loader", r"MioModLoader-v[\w.-]*\.zip", "{game}"), get("MIO-Modding/mio-modding-api", r"MioModdingApi\.zip", "{game}/mods/MioModdingApi"),
    get("ShackledMars261/mio-archipelago", r"MioAP-v[\w.-]*\.zip", "{game}/mods"), once="In the game, press F1 to connect, then make a new save.")
mod("Cyberpunk 2077", get("wopss/RED4ext", r"red4ext-\d[\w.-]*\.zip", "{game}"), get("jac3km4/redscript", r"(?i)redscript-(mod-)?v?\d[\w.-]*\.zip", "{game}"), get("psiberx/cp2077-tweak-xl", r"(?i)TweakXL-\d[\w.-]*\.zip", "{game}"),
    get("psiberx/cp2077-archive-xl", r"(?i)ArchiveXL-\d[\w.-]*\.zip", "{game}"), get("psiberx/cp2077-codeware", r"(?i)Codeware-\d[\w.-]*\.zip", "{game}"), get("maximegmd/CyberEngineTweaks", r"(?i)cet_\d[\w.-]*\.zip", "{game}"),
    get("247Tossing/cyberpunk_archipelago", r"CyberpunkArchipelagoMod_[\w.-]*\.zip", "{game}"), once="The first time, Cyber Engine Tweaks asks which key should open its window. That's where you connect.")
mod("Kerbal Space Program", get("nickdavies/KSP1-Archipelago-client", r"KSPArchipelago\.zip", "{game}/GameData"))
mod("Pronoun Palace", get("AWildWooloo/ArchipelagoPalace", r"ArchipelagoPalace\.zip", "{game}/mods"), once="In the game, press Play, then Archipelago.")
mod("Stacklands", get("JammyGeeza/Stacklands-Randomizer", r"StacklandsRandomizer_v[\w.-]*\.zip", "{user}/AppData/LocalLow/sokpop/Stacklands/Mods"))
mod("Portal 2", get("GlassToadstool/Portal2ArchipelagoMod", r"Portal2Archipelago\.zip", "{game}/../../sourcemods"), open=[["{game}/portal2.exe", "-game", "{game}/../../sourcemods/Portal2Archipelago", "-steam"]], client="Portal 2 Client", type_in=False)
mod("Gravity Circuit (MuratDev's Implementation)", get("MuratDev41/gravity-circuit-ap", r"GravityCircuit-Archipelago-[\w.-]*\.zip", "{roaming}/Gravity Circuit", only="[^/]*/mod/"), once="In the game, press F9 to connect, then start a new game.")
mod("Balatro", get("ethangreen-dev/lovely-injector", r"lovely-x86_64-pc-windows-msvc\.zip", "{game}", only=r"(?:.*/)?\w+\.dll$"), get("=https://github.com/Steamodded/smods/archive/refs/heads/main.zip", ".*", "{roaming}/Balatro/Mods/smods", only="[^/]*/"),
    get("BurndiL/BalatroAP", r"BalatroAP\.zip", "{roaming}/Balatro/Mods/BalatroAP", only="[^/]*/"), once="In the game, choose the profile called Archipelago, at the bottom left.")
mod("La-Mulana", *[get(f"=https://github.com/jcbantuelle/la-mulana-multiworld/raw/main/bin/{n}", ".*", "{game}") for n in ("LaMulanaMW.dll", "la-mulana-multiworld-launch.exe")], open=[["{game}/la-mulana-multiworld-launch.exe"]], **ONLY_WINDOWS)
mod("Axiom Verge", get("mail-liam/Archipelago", r"AxiomVergeAP\.zip", "{game}", only=r".*\.dll$"), get("mail-liam/Archipelago", r"AxiomVergeAP\.zip", "{game}=AxiomVerge.exe", only=r"APVerge\.patch", changes=True),
    get("mail-liam/Archipelago", r"AxiomVergeAP\.zip", "{game}=Newtonsoft.Json.dll", only=r"Newtonsoft\.patch", changes=True), open=[["{game}/AxiomVerge.exe"]])
ARZETTE = ("nicolasberube/Arzette_Randomizer", r"Arzette\.AP\.Client\.Patch[\w.-]*\.zip")
mod("Arzette: The Jewel of Faramore", get("", "{game}/audiogroup1.dat", "{game}=audiogroup_sfx.dat"), get("", "{game}/audiogroup2.dat", "{game}=audiogroup_vo.dat"),
    *[get(*ARZETTE, f"{{game}}={to}", only=f"[^/]*/{patch}\\.xdelta", changes=True) for patch, to in
      [("arzette_exe", "Arzette.exe"), ("data_win", "data.win"), ("audiogroup_1", "audiogroup_sfx.dat"), ("audiogroup_2", "audiogroup_vo.dat")] +
      [(f"texture_{n}", f"textures/txg_{n}_0.yytex") for n in "anju badonc boanjale chillinax cogwyn creece daimur denny durridin faramore findula lichen norin prologue ryha sprigum".split()] +
      [(f"texture_preload_{n}", f"textures/txg_preload_{n}.yytex") for n in range(3)]])
mod("Void Stranger", get("CriminalPancake/void-stranger-ap", r"gm-apclientpp\.dll", "{game}"), get("CriminalPancake/void-stranger-ap", r"ap_room_names\.csv", "{game}"),
    get("CriminalPancake/void-stranger-ap", r"vsap\.xdelta", "{game}=data.win", changes=True), once="In Steam, right-click the game, press Properties, then Betas, and choose old_version_1.1.1.")
mod("Equilinox", get("AAces17/EquilinoxAPClient", r"EquilinoxAP\.zip", "{game}"), open=[["{game}/EquilinoxAP/Run Equilinox AP.bat"]], **ONLY_WINDOWS)
mod("Vertical Drop Heroes HD", get("zane31415/APVerticalDropHeroesHD", r"vdh-ap-patcher\.zip", "{game}"), keep=["{game}/data.win"], first=[["{python}", "{game}/build/build.py"]], **ONLY_WINDOWS)
godot("Bat to the Heavens", "battoheaven.exe", GML, get("NathanW001/BTTHArchipelago", r"Wonton-BTTHArchipelago-[\w.-]*\.zip", "{game}/mods", packed=True))
godot("Nodebuster", "Nodebuster.exe", GML, get("josephwhite/Emerlads-Nodebuster_AP_Mod", r"NodebusterAP\.zip", "{game}/mods", packed=True))
godot("Buckshot Roulette", "Buckshot Roulette_windows/Buckshot Roulette.exe", get("asdfwyay/APBuckshot-Client", r"gml-[\w.-]*custom\.zip", "{game}/Buckshot Roulette_windows"),
      get("asdfwyay/APBuckshot", r"asdfwyay-APBuckshot-[\w.-]*\.zip", "{game}/Buckshot Roulette_windows/mods", packed=True))
mod("Horse Magnifier: The Full Horse", get("GDPatch/GDPatch", r"gdpatch_loader\.dll", "{game}=winmm.dll"), get("DannySchultzDev/Archipelago-Horse-Magnifier-Client", r"\w*Archipelago_Horse_Magnifier_Client\.zip", "{game}/GDPatch/mods"))
mod("CrossCode", get("=https://github.com/CCDirectLink/CCLoader/archive/HEAD.zip", ".*", "{game}", only="[^/]*/"), get("CodeTriangle/CCMultiworldRandomizer", r"CCMultiworldRandomizer-[\w.-]*\.ccmod", "{game}/assets/mods"),
    get("CCDirectLink/CCItemRandomizer", r"item-randomizer\.ccmod", "{game}/assets/mods"))
mod("Alabaster Dawn", get("Satisha10/AlabasterDawnAPClient", r"client\+modloader\.zip", "{game}"))
mod("Parkitect", workshop=[3628076737], once="In the game, turn on the Archipelago mod in the list of mods.")
mod("Spelunky 2", get("spelunky-fyi/Playlunky", r"(?i)playlunky[\w.-]*\.zip", "{game}"), get("DDR-Khat/Spelunky2-Archipelago", r"Spelunky2-Archipelago\.zip", "{game}/Mods/Packs/Spelunky2-Archipelago"),
    write=[{"to": "{game}/Mods/Packs/load_order.txt", "text": "Spelunky2-Archipelago\n"}], type_in=True, open=[["{game}/playlunky_launcher.exe"]], once="In the game's main menu, open the mod's window and turn on Spelunky 2 Archipelago. It asks to run in unsafe mode, which it needs to connect.", **ONLY_WINDOWS)
mod("Dark Souls Remastered", get("tathxo/DSAP", r"dsr-Windows-x64\.zip", "{own}", only="[^/]*/"), open=[["steam"], ["{own}/DSAP.Desktop.exe"]], **ONLY_WINDOWS)
mod("Refunct", get("spinerak/refunct-tas-archipelago", r"archipelago-windows\.zip", "{own}", only="[^/]*/"), open=[["steam"], ["{own}/refunct-archipelago.exe"]], once="If nothing changes in the game, wait until you see its menu and press Play here once more.", **ONLY_WINDOWS)
mod("Super Meat Boy", get("PixelShake92/Super-Meat-Boy-AP", r"SMB_Archipelago_Client\.exe", "{own}"), keep=["{game}/UserData/savegame.dat"], open=[["steam"], ["{own}/SMB_Archipelago_Client.exe"]], **ONLY_WINDOWS)
mod("Starship Titanic", get("rescheer/Starship-Titanic-AP", r"starship_titanic_client\.zip", "{own}"), dotnet="8.0", open=[["steam"], ["{own}/StarshipTitanicAp.exe"]], once="In the window next to the game, press Attach if you can, then Connect to AP.", **ONLY_WINDOWS)
mod("YS VIII: Lacrimosa of Dana", get("junglechief87/Ys-8-Rando-Client", r"Ys8\.Seiren\.Shuffle\.AP\.Client\.exe", "{own}=Client.exe"), open=[["steam"], ["{own}/Client.exe"]], patch=get("", "", "{own}"), **ONLY_WINDOWS)
mod("Elden Ring", get("thefifthmatt/SoulsRandomizers", r"EldenRingArchipelagoRandomizer_v[\w.-]*\.zip", "{own}", only="[^/]*/"), open=[["{own}/EldenRingArchipelagoRandomizer.exe"]],
    once="In the window that opens, connect, press Randomize, and then start the game from there.", **ONLY_WINDOWS)
AC6 = [{"to": "{own}/config_armoredcore6.toml", "find": r"external_dlls = \[\s*\]", "with": 'external_dlls = [ "mod/ac6ap.dll" ]'}]
mod("Armored Core VI: Fires of Rubicon", get("soulsmods/ModEngine2", r"ModEngine-[\w.-]*win64\.zip", "{own}", only="[^/]*/"), get("DeltaSilver/Armored-Core-6-Archipelago", r"AC6AP\.zip", "{own}/mod"), change=AC6,
    write=[{"to": "{own}/mod/ac6ap.cfg", "text": "host={host}\r\nport={port}\r\nslot={name}\r\npassword=\r\n"}], open=[["{own}/modengine2_launcher.exe", "-t", "ac6", "-c", "{own}/config_armoredcore6.toml"]], **ONLY_WINDOWS)
mod("Outer Wilds", get("ow-mods/owml", r"OWML[\w.-]*\.zip", "{own}"), get("Ixrec/OuterWildsArchipelagoRandomizer", r"Ixrec\.ArchipelagoRandomizer\.zip", "{own}/Mods"), keep=["{game}/OuterWilds_Data/Managed"],
    write=[{"to": "{own}/OWML.Config.json", "text": '{"gamePath": "{game}", "debugMode": false, "forceExe": true, "incrementalGC": true, "owmlPath": "{own}/", "socketPort": 0}'}], type_in=True, open=[["{own}/OWML.Launcher.exe"]], **ONLY_WINDOWS)
mod("Cobalt Core", get("Shockah/Nickel", r"(?i)Nickel-\d[\w.-]*Win[\w.-]*\.zip", "{own}", only=r"Nickel[^/]*/"), get("Isaac-SOL/CobaltCoreArchipelagoMod", r"CobaltCoreArchipelago-[\w.-]*\.zip", "{own}/ModLibrary"),
    get("TheJazMaster/MoreDifficulties", r"MoreDifficulties-[\w.-]*\.zip", "{own}/ModLibrary"), open=[["{own}/NickelLauncher.exe"]], **ONLY_WINDOWS)

# Changed versions of a game that take the player's own files
alone("Sonic Mania", get("GraymonDgt/SonicManiaAP", r"Release\.zip", "{own}", only="Release/"), get("", "{game}/Data.rsdk", "{own}"), program="RSDKv5U.exe", write=[{"to": "{own}/connectioninfo.txt", "text": "{address}\r\n{name}\r\n"}])
alone("Quake", get("randomcodegen/ironwail_ap", r"ironwail_ap\.zip", "{own}", only="[^/]*/"), get("", "{game}/Id1/PAK0.PAK", "{own}/id1=pak0.pak"), get("", "{game}/Id1/PAK1.PAK", "{own}/id1=pak1.pak"), program="ironwail.exe",
      write=[{"to": "{own}/ap_connect_info.json", "text": '{"ip": "{host}", "port": {port}, "player": "{name}", "password": ""}'}])
alone("Insaniquarium Deluxe", get("benyoung32/Archipelago", r"winfish-source-v[\w.-]*\.zip", "{own}", only="WinFish/"), *[get("", f"{{game}}/{n}", "{own}") for n in ("data", "fishsongs", "images", "music", "properties", "sounds", "bass.dll")],
      program="AP Insaniquarium.exe", once="In the game, open the list of players and press New Connection.")
alone("Cut the Rope", get("soopercool101/Archipelago", r"(?i).*(ctr|cut.?the.?rope).*win.*\.zip", "{own}", linux=r"(?i).*(ctr|cut.?the.?rope).*linux.*\.zip"), get("", "{game}/content", "{own}"), program="CutTheRopeArchipelago.exe", open_on_linux=[["{own}/CutTheRope.sh"]])
alone("DOOM Eternal", get("snowzzrra/DoomEternal-AP-Mod", r"DoomEternalArchipelago-v[\w.-]*-windows-x86_64\.zip", "{own}", only="[^/]*/"), program="DoomEternalArchipelagoLauncher.exe", steam=782330, **ONLY_WINDOWS)
# These bring the whole game.
alone("High Roller", get("ElireFeltores/High-Roller", r"High\.Roller\.zip", "{own}", only="[^/]*/"), program="High Roller.exe")
alone("HyperRogue", get("RealMelwei/hyperrogue_archipelago", r"hyperrogue_archipelago_windows\.zip", "{own}", only="[^/]*/"), program="hyperrogue.exe",
      write=[{"to": "{own}/apsettings.json", "text": '{"ip": "{address}", "slotname": "{name}", "password": ""}'}])
alone("Loonyland: Halloween Hill", get("AutomaticFrenzy/HamSandwich", r"loonyland_ap[\w.-]*\.zip", "{own}"), program="loonyland.exe")
alone("Duck Game", get("Marsavue/DuckGameArchipelago", r"DuckGameArchipelago\.zip", "{own}"), program="DuckGame.exe", once="In the game, open Pause, Options, Archipelago, then walk into the Arcade.")
add("Sentinels of the Multiverse", open=[["https://totox00.github.io/ap-sotm-client/index.html"]], client=None, type_in=True)
alone("YARG (Guitar Hero/Rockband)", get("energymaster22/YARGAPClient", r"YARGAPClient_[\w.-]*_Windows\.zip", "{own}", linux=r"YARGAPClient_[\w.-]*_Linux\.zip", only="[^/]*/"), program="YARG.exe",
      open_on_linux=[["{own}/YARGAPClient_*Linux.x86_64"]], once="YARG needs songs of your own. In its settings, show it the folder they are in.")

# Unreal games. UE4SS wakes up their mods.
mod("Lies of P", get("Xtruh/LiesOfAP", r"SteamVersion\.zip", "{game}", only="[^/]*/"), once="In the game's console, type /connect, the address and your name.")
mod("Librarian: Tidy Up the Arcane Library", get("Str8UpWHITE64/Librarian-AP", r"Librarian-AP_v[\w.-]*\.zip", "{game}"), write=[{"to": "{game}/Librarian/Binaries/Win64/Mods/Librarian-AP/Scripts/ap_config.json", "text": '{"server": "{address}", "slot": "{name}", "password": ""}'}])
mod("Clair Obscur Expedition 33", get("Demorck/ClairObscurArchipelagoRandomizer", r"COE33_Client_Steam\.zip", "{game}"))
mod("Hi-Fi Rush", get("TRPG0/HbkArchipelago", r"HbkArchipelago_Steam_EGS[\w.-]*\.zip", "{game}/Hibiki/Binaries/Win64"))
UE4SS = r"UE4SS_v[\d.]+\.zip"
mod("The Talos Principle Reawakened", get("UE4SS-RE/RE-UE4SS", UE4SS, "{game}/Talos1/Binaries/Win64"), get("johnso48/TalosPrincipleArchipelagoClient", r"ArchipelagoMod\.zip", "{game}/Talos1/Binaries/Win64/ue4ss/Mods"),
    change=[{"to": "{game}/Talos1/Binaries/Win64/ue4ss/UE4SS-settings.ini", "find": rf"(?m)^{n}\s*=\s*1", "with": f"{n} = 0"} for n in
            ("HookProcessInternal", "HookProcessLocalScriptFunction", "HookInitGameState", "HookLoadMap", "HookBeginPlay", "HookEndPlay")])
mod("Crab Champions", get("Str8UpWHITE64/CrabChampionsAP", r"CrabChampionsAP_v[\w.-]*\.zip", "{game}", only="CrabChampions/"))
RECIPES["Crab Champions"]["get"][0]["to"] = "{game}/CrabChampions"
mod("Three Goblin Wobblin'", get("melenehh/Three-Goblin-Archipelago", r"WobblinGame\.zip", "{game}"), once="It needs a save where every level is open. If you don't have one, the guide has a finished one to use.")
mod("Cash Cleaner Simulator", get("UE4SS-RE/RE-UE4SS", UE4SS, "{game}/CashCleanerSimulator/Binaries/Win64"), get("aymeric-duchein/Archipelago-ccs", r"Randomizer\.zip", "{game}/CashCleanerSimulator/Binaries/Win64/ue4ss/Mods"))
steam("The Elder Scrolls IV: Oblivion Remastered", get=[get("POD-io/Oblivion-ArchipelagoMod", r"Automated-Installer\.zip", "{game}", only="[^/]*/Oblivion Remastered/")],
      open=[["{game}/OblivionRemastered/Binaries/Win64/obse64_loader.exe"]], **ONLY_WINDOWS)
steam("Final Fantasy Resonance", get=[get("UE4SS-RE/RE-UE4SS", UE4SS, "{game}/FFRS/Binaries/Win64"), get("wrjones104/ffresonance-archipelago", r"FFRArchipelago\.zip", "{game}/FFRS/Binaries/Win64/ue4ss/Mods")],
      settings={"ff_resonance_options.mod_folder": "{game}/FFRS/Binaries/Win64/ue4ss/Mods/FFRArchipelago"})
steam("Kingdom Hearts III", steam=2552450, say=["/launch"], open=[], once="The first time, the window next to the game downloads what it needs. Wait until it's done, then start a new game.", **ONLY_WINDOWS)


def reloaded(name, exe, mod_id, *gets, loader=(), **more):
    """Reloaded-II wakes up mods in games made without a known engine. It lives in a folder of ours."""
    more.setdefault("write", []).extend([
        {"to": "{own}/portable.txt", "text": ""},
        {"to": "{roaming}/Reloaded-Mod-Loader-II/ReloadedII.json", "text": '{"LoaderPath32": "{own}/Loader/X86/Reloaded.Mod.Loader.dll", "LoaderPath64": "{own}/Loader/X64/Reloaded.Mod.Loader.dll", "LauncherPath": "{own}/Reloaded-II.exe", '
         '"Bootstrapper32Path": "{own}/Loader/X86/Bootstrapper/Reloaded.Mod.Loader.Bootstrapper.dll", "Bootstrapper64Path": "{own}/Loader/X64/Bootstrapper/Reloaded.Mod.Loader.Bootstrapper.dll", '
         '"ApplicationConfigDirectory": "{own}/Apps", "ModConfigDirectory": "{own}/Mods", "ModUserConfigDirectory": "{own}/User/Mods", "FirstLaunch": false, "SkipWineLaunchWarning": true}'},
        {"to": "{own}/Apps/" + exe.lower() + "/AppConfig.json", "text": '{"AppId": "' + exe.lower() + '", "AppName": "' + name + '", "AppLocation": "{game}/' + exe + '", "EnabledMods": ' +
         '["reloaded.sharedlib.hooks", ' + "".join(f'"{n}", ' for n in loader) + f'"{mod_id}"]' + ', "WorkingDirectory": "{game}"}'}])
    mod(name, get("Reloaded-Project/Reloaded-II", r"Release\.zip", "{own}"), get("Sewer56/Reloaded.SharedLib.Hooks.ReloadedII", r"reloaded\.sharedlib\.hooks[\w.-]*\.(zip|7z)", "{own}/Mods/reloaded.sharedlib.hooks"), *gets,
        open=[["{own}/Reloaded-II.exe", "--launch", "{game}/" + exe]], type_in=more.pop("type_in", True), dotnet="9.0 9.0-x86", **ONLY_WINDOWS, **more)


reloaded("Rabbit and Steel", "RabbitSteel.exe", "RnSArchipelago", get("=https://packages.sewer56.moe/v3/package/rnsreloaded/1.1.23/rnsreloaded.1.1.23.nupkg", ".*", "{own}/Mods/RNSReloaded", only="contentFiles/any/Sewer56.Update/"), get("tjwombo/RNSArchipelago", r"RnSArchipelago[\d.]*\.7z", "{own}/Mods/RnSArchipelago"), loader=["RNSReloaded"],
         once="In the game, make your lobby under the tab called Archipelago.")
reloaded("LEGO Batman: The Video Game", "LEGOBatman.exe", "LB1_AP_Mod", get("jradcode23/LB1_AP_Mod", r"LB1_AP_Mod[\d.]*\.7z", "{own}/Mods/LB1_AP_Mod"), steam=21000)
reloaded("LEGO Harry Potter 5-7", "harry2.exe", "legoharrypotter2.archipelago.mod", get("jradcode23/LHP2-Mod", r"LHP2\.Archi\.Mod[\d.]*\.7z", "{own}/Mods/legoharrypotter2.archipelago.mod"), steam=204120)
reloaded("Hyperdimension Neptunia Re;Birth3 V Generation", "NeptuniaReBirth3.exe", "NepArchipelagoClient", get("BlackSoulKnight/Neptunia_ReBirth_3_Archipelago_Client", r"NepArchipelagoClient[\d.]*\.7z", "{own}/Mods/NepArchipelagoClient"))
steam("Half-Life Trilogy", steam=70, settings={"half_life_settings.game_folder": "{game}"}, say=["/install"], open=[], then=[["{game}/hl.exe", "-game", "hlap"]])
mod("TUNIC", get("=https://github.com/BepInEx/BepInEx/releases/download/v6.0.0-pre.1/BepInEx_UnityIL2CPP_x64_6.0.0-pre.1.zip", ".*", "{game}"), get("silent-destroyer/tunic-randomizer", r"TunicRandomizer\.zip", "{game}/BepInEx/plugins"),
    once="The first time, the game takes a few minutes to open.")

# Mods in Steam's Workshop. The player presses Subscribe once.
SWITCH_ON = "In the game's list of mods, turn on Archipelago."
steam("Don't Starve Together", workshop=[3218471273], once="Host a game, make a new world, and turn on the Archipelago mod for it.")
mod("Rain World", workshop=[3323349183], once="In the game, open Remix, turn on the Randomizer mod, and connect in its settings.")
mod("Rimworld", get("=https://github.com/PhantomOfAres/RimworldArchipelagoClient/archive/refs/heads/main.zip", ".*", "{game}/Mods/RimworldArchipelago", only="[^/]*/"), workshop=[2009463077], once="In the game's list of mods, turn on Harmony and then Archipelago.")
steam("Shovel Knight Pocket Dungeon", workshop=[3619001702], settings={"pocket_dungeon_options.save_directory": "{roaming}/Yacht Club Games/Shovel Knight Pocket Dungeon", "pocket_dungeon_options.game_directory": "{game}",
      "pocket_dungeon_options.workshop_directory": "{game}/../../workshop/content/1184760/3619001702"}, say=["/setup_mod", "/launch_game"], open=[], once="In Steam, right-click the game, press Properties, then Betas, and choose the early preview.", **ONLY_WINDOWS)
alone("Mindustry", get("JohnMahglass/Mindustry-Archipelago-Randomizer", r"Windows_Mindustry_[\w.-]*\.zip", "{own}", linux=r"Linux_Mindustry_[\w.-]*\.zip"), get("JohnMahglass/Mindustry-Archipelago-Randomizer", r"Windows_Mindustry_[\w.-]*\.zip", "{own}=Mindustry.exe", only=r"(?:.*/)?Mindustry[^/]*\.exe$"), program="Mindustry.exe", open_on_linux=[["java", "-jar", "{own}/Mindustry.jar"]], **ONLY_WINDOWS)
mod("Slay the Spire", workshop=[1605060445, 1605833019, 3488453081], open=[["{game}/jre/bin/java.exe", "-jar", "{game}/../../workshop/content/646570/1605060445/ModTheSpire.jar", "--mods", "basemod,ArchipelagoMW"]], open_on_linux=[["{game}/jre/bin/java", "-jar", "{game}/../../workshop/content/646570/1605060445/ModTheSpire.jar", "--mods", "basemod,ArchipelagoMW"]])
mod("Plateup!", workshop=[3484431423])
mod("HASTE: Broken Worlds", steam=1796470, workshop=[3462307025], once="In the game's settings, choose a new save and connect under AP.")
mod("Shape of Dreams", workshop=[3809735647], once=SWITCH_ON)
steam("Divinity: Original Sin 2", steam=435150, workshop=[3741893354], get=[get("Norbyte/ositools", r"ScriptExtender-Updater-v[\w.-]*\.zip", "{game}/DefEd/bin")], settings={"dos2.world_options.root_directory": "{documents}/Larian Studios/Divinity Original Sin 2 Definitive Edition/Osiris Data"}, once=SWITCH_ON)
steam("Forager", get=[get("olixx12/Foragipelago", r"Foragipelago[\w.-]*\.zip", "{local}/Forager/mods")], once="In the game, press Modding, turn on Foragipelago, press Compile and then Play. Make a new classic world.")
mod("Slay the Spire 2", workshop=[3748826296, 3747602295], once=SWITCH_ON)
mod("Library of Ruina", workshop=[3430626765, 2603522001], once="In the game's list of mods, turn on BaseMod and Archipelago.")
steam("Total War: Warhammer III", get=[get("jordansds/Archipelago_TWW3_Alt", r"Archipelago\.pack", "{game}/data")], settings={"tww3.world_options.tww3_path": "{game}"}, once="In the game's launcher, turn on the mod called Archipelago, then press Play.", **ONLY_WINDOWS)
steam("The Binding of Isaac: Repentance", steam=250900, workshop=[3640861678], settings={"tboir_options.game_folder": "{game}"}, once="In the game's menu, open Mods and turn on Archipelago. The window next to the game asks which of your saves you play on.", **ONLY_WINDOWS)
steam("XCOM 2: War of the Chosen", steam=268500, workshop=[3281191663, 667104300], settings={"x2wotc_options.game_path": "{game}", "x2wotc_options.workshop_path": "{game}/../../workshop/content/268500"}, once="In the launcher that opens, choose War of the Chosen and turn on the Archipelago mod.", **ONLY_WINDOWS)
mod("Oxygen Not Included", get("ShadowKitty42/ONI-Archipelago", r"ArchipelagoNotIncluded[\w.-]*\.7z", "{documents}/Klei/OxygenNotIncluded/mods/Local"), once="In the game, open Mods, turn on ArchipelagoNotIncluded, and let the game restart.")
mod("Keep Talking and Nobody Explodes", get("GreenPower713/KTaNE-Archipelago-Expert-Manuals", r"KTANEExpertManualsClient_win\.exe", "{own}"), workshop=[801400247, 3247225189, 2037350348], open=[["steam"], ["{own}/KTANEExpertManualsClient_win.exe"]], once="Play the mission called The First Bomb first. After that the game can use mods.")
mod("Dead Cells", workshop=[3799334420], once="Steam asks to subscribe to Dead Cells Core Modding too. Say yes. When you start the game, choose to play it with mods.")
mod("Planet Zoo", get("tinkieZo/Planet-Zoo-AP", r"pz-ap-client-v[\w.-]*win64\.zip", "{own}", only="[^/]*/"), open=[["steam"], ["{own}/pz-ap-client.exe"]], once="Your zoo has to be open and paused before you connect in the window next to the game.", **ONLY_WINDOWS)
# Brotato only takes mods from the Workshop, so ours goes in the empty one its makers put there for that.
mod("Brotato", get("SpenserHaddad/Brotato-ArchipelagoClient", r"RampagingHippy-Archipelago\.zip", "{game}/../../workshop/content/1942280/3369699033", packed=True), workshop=[3369699033])

# Unity games. The launcher brings what wakes up their mods, and switches it off again afterwards.
THUNDER = "https://thunderstore.io/api/experimental/package/"


def unity(name, app, loader, *mods):
    """Each mod is a project and its file, or an author and name from Thunderstore, which says what else a mod needs."""
    add(name, app=app, loader=loader, mods=[{"repo": THUNDER + m + "/", "file": r"mod\.zip"} if isinstance(m, str) else {"repo": m[0], "file": m[1]} for m in mods])


def melon(version, bits="x64"):
    return get(f"=https://github.com/LavaGang/MelonLoader/releases/download/v{version}/MelonLoader.{bits}.zip", ".*", "{game}")


BEPINEX6 = {bits: get("https://builds.bepinex.dev/projects/bepinex_be", rf"BepInEx-Unity\.IL2CPP-win-{bits}-.*\.zip", "{game}") for bits in ("x64", "x86")}
BEPINEX6_OLD = get("=https://github.com/BepInEx/BepInEx/releases/download/v6.0.0-pre.1/BepInEx_UnityIL2CPP_x64_6.0.0-pre.1.zip", ".*", "{game}")
PLUGINS = "{game}/BepInEx/plugins"

unity("Risk of Rain 2", 632360, "bepinex5", "Sneaki/Archipelago")
unity("Hylics 2", 1286710, "bepinex5", ("TRPG0/ArchipelagoHylics2", r"(?i)ArchipelagoHylics2.*\.zip"))
unity("Bomb Rush Cyberfunk", 1353230, "bepinex5", "TRPG/BRC_Archipelago")
unity("Hot Lava", 382560, "bepinex5", "Bongo9911/HotLavaArchipelago")
unity("Moonlighter", 606150, "bepinex5", "FeluciaPS/MoonlighterAPMod")
unity("GTFO", 493520, "bepinex6il2cpp", "RoboRyGuy/BetaArchipelago")
unity("Muse Dash", 774171, "melonloader", ("DeamonHunter/ArchipelagoMuseDash", r"(?i)ArchipelagoMuseDash.*\.zip"))
unity("Nine Sols", 1809540, "bepinex5", "Ixrec/ArchipelagoRandomizer")
unity("ULTRAKILL", 1229490, "bepinex5", "TRPG/Archipelago")
unity("Content Warning", 2881650, "bepinex5", "Faust/ContentWarningArchipelago")
unity("Rift of the Necrodancer", 2073250, "bepinex5", ("studkid/RiftArchipelago", r"Riftipelago-[\w.-]*\.zip"))
unity("Laika: Aged Through Blood", 1796220, "bepinex5", *[("ItsSeras/Laika-Aged-Through-Blood-Archipelago", re.escape(n)) for n in ("LaikaMod.dll", "Archipelago.MultiClient.Net.dll", "Newtonsoft.Json.dll")])
mod("Subnautica", get("Berserker66/ArchipelagoSubnauticaModSrc", r"(?i).*\.zip", "{game}"))
mod("Yooka-Laylee", get("SunnyBat/YLRandomizer", r"Windows\.zip", "{game}"))
mod("Dungeon Clawler", get("agilbert1412/Clawrchipelago", r"Clawrchipelago[ .]Full.*\.zip", "{game}/Windows"),
    write=[{"to": "{game}/Windows/ArchipelagoConnectionInfo.json", "text": '{"HostUrl": "{host}", "Port": {port}, "SlotName": "{name}", "DeathLink": false, "Password": ""}'}])
mod("Hollow Knight: Silksong (Batsong)", BEPINEX5["x64"], get("Batatvideogames/silksong-archipelago-randomizer", r"Silksong\.Randomizer\.[\w.-]*\.rar", "{game}", only=".*PUT IN SILKSONG FOLDER/"))
mod("Astalon: Tears of the Earth", BEPINEX6["x86"], get("drtchops/Archipelago-Astalon", r"(?i).*Astalon.*\.zip", "{game}"))
mod("I Was A Teenage Exocolonist", get("Pandemonium14/ExoLoader", r"ExoLoader[\d.]*\.zip", "{game}"), get("pamymaf/Exocolonist-AP", r"Exopelago\.zip", PLUGINS, only=r"[^/]*\.dll$"),
    get("pamymaf/Exocolonist-AP", r"Exopelago\.zip", "{game}/CustomContent", only="CustomContent/"), keep=["{documents}/Exocolonist"])
steam("Muck", get=[BEPINEX5["x64"], get("PGMProductions/Muck-for-Archipelago", r"MUCK-Archipelago\.dll", PLUGINS)])
mod("Raccoin", get("SoaringWyvern/RaccoinArchipeligo", r"BepInEx-Unity\.IL2CPP-win-x64-.*\.zip", "{game}"), get("SoaringWyvern/RaccoinArchipeligo", r"RaccoinArchipelago[\w.-]*\.zip", PLUGINS, only="[^/]*/"), steam=3784030, once="In the game, press F3 to connect.")
steam("Time Rifters", get=[get("johnny1754/TimeRifters-Archipelago", r"TimeRifters_Archipelago_v[\w.-]*_complete_setup\.zip", "{game}", only=".*/game_files/")], once="Start a Campaign Episode, not an Experiment Arena, and press F8 on the title screen.")
steam("Witchspring R", get=[BEPINEX6["x64"], get("LeiAfkpuz/WitchSpring-R-Archipelago", r"WitchSpringRArchipelago\.dll", PLUGINS)])
mod("Momodora: Moonlit Farewell", melon("0.5.7"), get("alditoOt/Momodora-Moonlit-Farewell-Randomizer", r"APMomodoraMoonlitFarewell\.dll", "{game}/Mods"),
    get("alditoOt/Momodora-Moonlit-Farewell-Randomizer", r"extra-files\.zip", "{game}/Mods"), once="Play on a new save.")
mod("PowerWash Simulator", BEPINEX6_OLD, get("SWCreeperKing/PowerwashSimAP", r"SW_CreeperKing\.ArchipelagoMod\.zip", PLUGINS))
mod("Vacation Simulator", BEPINEX6_OLD, get("ret724/APVacationSimFixed", r"APVacationSim\.zip", PLUGINS + "/APVacationSim"),
    write=[{"to": PLUGINS + "/APVacationSim/APLogin.json", "text": '{"address:port": "{address}", "slot_name": "{name}", "password": ""}'}])
mod("Signalis", melon("0.5.7"), get("devoidlazarus/SIGNALISArchipelagoRandomizer", r"ArchipelagoSignalis\.zip", "{game}/Mods"), once="You connect in the game's settings. Then press Continue and Begin Anew.")
mod("Final Fantasy 1: Pixel Remaster", get("=https://github.com/BepInEx/BepInEx/releases/download/v6.0.0-pre.2/BepInEx-Unity.IL2CPP-win-x64-6.0.0-pre.2.zip", ".*", "{game}"),
    get("wildham0/FF1PRAP", r"FF1PRAP-[\w.-]*\.zip", PLUGINS), steam=1173770)
mod("Neon White", melon("0.6.1"), get("Faustas156/NeonLite", r"NeonLite\.dll", "{game}/Mods"), get("stxticOVFL/NWArchipelagoMod", r"NWArchipelago\.dll", "{game}/Mods"),
    get("stxticOVFL/NWArchipelagoMod", r"Archipelago\.MultiClient\.Net\.dll", "{game}/UserLibs"), get("=https://github.com/Bluscream/MelonPreferencesManager/releases/download/1.3.1/MelonPrefManager.Mono.dll", ".*", "{game}/Mods"),
    get("=https://github.com/sinai-dev/UniverseLib/releases/download/1.5.1/UniverseLib.Mono.zip", ".*", "{game}/Mods", only=r"(?:.*/)?UniverseLib\.Mono\.dll$"), once="In the game, press F5, then turn on the mod under Archipelago. That's where you connect.")
mod("WEBFISHING", get("NotNite/GDWeave", r"GDWeave\.zip", "{game}"), get("mwoiii/webfishing-ap", r"mwmw\.Archipelago\.zip", "{game}/GDWeave/mods"), once="Make a new save. Once you're in the game, press Escape, then Archipelago.")
mod("Reventure", BEPINEX5["x86"], get("Droppel/ReventureEndingRando", r"ReventureEndingRando\.dll", PLUGINS), get("Droppel/ReventureEndingRando", r"Archipelago\.MultiClient\.Net\.dll", "{game}/BepInEx/core"))
steam("Oh So Hero", get=[get("L-technology-mods/Archipelago-Oh-So-Heroe", r"OhSoHeroArchipelago-Client\.zip", "{game}")])
mod("GLYPHS", melon("0.7.0"), get("BuffYoda21/ap-glyphs", r"ApGlyphs\.dll", "{game}/Mods"), steam=3616230,
    write=[{"to": "{game}/UserData/ConnectionConfig.json", "text": '{"WebHostUrl": "{host}", "WebHostPort": {port}, "SlotName": "{name}", "password": ""}'}])
mod("Hacknet", get("Arkhist/Hacknet-Pathfinder", r"Pathfinder\.Release\.zip", "{game}"), get("AutumnRivers/HacknetAP", r"HacknetAPClient\.dll", PLUGINS), get("LDTchara/KernelFix", r"KernelFix\.dll", PLUGINS),
    first=[["{game}/PathfinderPatcher.exe"]], open=[["{game}/HacknetPathfinder.exe"]])
mod("We Love Katamari Reroll", BEPINEX6["x64"], get("sapphisylph/We-Love-Archipelago-Reroll", r"WeLoveArchipelago\.v[\w.-]*\.zip", PLUGINS), steam=1730700,
    write=[{"to": "{game}/BepInEx/config/com.Zachamari.WeLoveArchipelago.cfg", "text": "[Archipelago]\nport = {address}\nslotName = {name}\npassword = \n"}])
mod("The Forest's End", get("MarioManTAW/APTFE", r"APTFE-[\w.-]*\.zip", "{game}"), program="The Forest's End.exe", open=[["{game}/The Forest's End.exe"]])
mod("Marble It Up! Ultra", get("https://codeberg.org/api/v1/repos/thearst3rd/miuu-mod-loader", r"(?i).*\.zip", "{game}"), get("https://codeberg.org/api/v1/repos/thearst3rd/miuu-console-unlocker", r"(?i).*\.zip", "{game}/Mods"),
    get("KitLemonfoot/ArchipelagoMIUU", r"ArchipelagoMIUU_v[\w.-]*\.zip", "{game}/Mods"), once="In the game, press the key left of the 1 to connect.")
add("The Legend of Zelda: Majora's Mask", files=[{"setting": "frapelago.", "title": "The Legend of Zelda: Majora's Mask (USA, as a .z64)", "md5s": ["2a0a8acb61538235bc1094d297fb6556"]}],
    get=[get("Zelda64Recomp/Zelda64Recomp", r"Zelda64Recompiled-v[\w.-]*-Windows\.zip", "{own}"), get("RecompRando/MMRecompRando", r"MMRecompRando\.zip", "{own}/mods"), get("", "{file}", "{own}=mm.n64.us.1.0.z64")],
    write=[{"to": "{own}/portable.txt", "text": ""}], open=[["{own}/Zelda64Recompiled.exe"]], type_in=True, once="In the menu, open Mods and turn on the randomizer. Then press Start Game and Multiworld.")

# More Steam games, each with a mod that comes as a download
ALL_ZIPS = r"(?i).*\.zip"
mod("Mega Man 11", get("Silvris/MegaMan11Archipelago", r"MegaMan11Archipelago[\w.-]*\.zip", "{game}"))
mod("Timespinner", get("Jarno458/TsRandomizer", r"(?i).*win.*\.zip", "{game}", linux=r"(?i).*(linux|lin).*\.zip", only=r"(?:(?:Windows|Linux)/)?"), open=[["{game}/TsRandomizer.exe"]], open_on_linux=[["{game}/TsRandomizer.bin.x86_64"]],
    once="In the game, press New Game, then left on Select Seed until it says Archipelago.")
mod("Noita", get("DaftBrit/NoitaArchipelago", ALL_ZIPS, "{game}/mods/archipelago"), once="In the game, open Mods and turn on Archipelago. Allow unsafe mods there if it asks.")
mod("Commander Keen in Goodbye, Galaxy", get("kodbyte/omnispeak-ap", r"OmnispeakAP\.v[\w.-]*\.zip", "{own}"), *[get("", f"{{game}}/base{n}/{f}.CK{n}", "{own}") for n in (4, 5) for f in ("AUDIO", "EGAGRAPH", "GAMEMAPS")],
    steam=9180, write=[{"to": "{own}/connection.txt", "text": "server: {host}\nport: {port}\nslotname: {name}\npassword: \n"}], open=[["{own}/AP Keen Launcher.exe"]])
mod("Yoku's Island Express", get("https://git.makuluni.com/api/v1/repos/Archipelago/YokuArchipelagoMod", r"yam-[\w.-]*\.tgz", "{game}"), open=[["{game}/yam-launcher.exe"]])
SMAPI = "internal/windows/SMAPI.Installer.exe"
mod("Stardew Valley", get("Pathoschild/SMAPI", r"SMAPI-[\d.]*-installer\.zip", "{own}/smapi", only="[^/]*/"), get("agilbert1412/StardewArchipelago", r"StardewArchipelago\.[\w.-]*\.zip", "{game}/Mods"),
    first=[["{own}/smapi/" + SMAPI, "--install", "--game-path", "{game}", "--no-prompt"]], open=[["{game}/StardewModdingAPI.exe"]], once="Make a new farm and choose Archipelago there.")
mod("Silver Daze", get("udime123/Silver-Daze-APWorld", r"ArchipelagoSilverDaze\.json", "{game}/www"), once="In the game, press New Game, then Archipelago.")
mod("Lingo", workshop=[3092505110], once="In the game, press Level, then pick Archipelago Randomizer.")
mod("Aquaria", get("", "{game}", "{own}=Aquaria"), get("tioui/Aquaria_Randomizer", r"Aquaria_Randomizer-[\w.-]*-Windows\.zip", "{own}/Aquaria"), type_in=False, open=[["{own}/Aquaria/aquaria_randomizer.exe", "--name", "{name}", "--server", "{address}"]])
mod("Blasphemous 2", get("=https://github.com/BrandenEK/BlasII.ModdingTools/raw/main/win64.zip", ".*", "{game}"),
    *[get(f"BrandenEK/BlasII.{n}", ALL_ZIPS, "{game}/Modding") for n in ("ModdingAPI", "Framework.UI", "Framework.Menus", "QualityOfLife", "Randomizer", "Randomizer.Multiworld")], steam=2114740)
BLASPHEMOUS = ["ModdingAPI", "CheatConsole", "Framework.Levels", "Framework.Menus", "Framework.UI", "Randomizer", "Randomizer.Multiworld", "DoubleJump"]
mod("Blasphemous", get("=https://github.com/BrandenEK/Blasphemous.ModdingTools/raw/main/modding-tools-windows.zip", ".*", "{game}"), *[get(f"BrandenEK/Blasphemous.{n}", ALL_ZIPS, "{game}/Modding") for n in BLASPHEMOUS],
    get("BrandenEK/Blasphemous.BootsOfPleading", ALL_ZIPS, "{game}/Modding"), steam=774361)
mod("A Short Hike", get("=https://github.com/BrandenEK/AShortHike.ModdingTools/raw/main/modding-tools-windows.zip", ".*", "{game}"), *[get(f"BrandenEK/AShortHike.{n}", ALL_ZIPS, "{game}/Modding") for n in ("ModdingAPI", "Randomizer")])
mod("Mina the Hollower", get("Axertin/mth-apclient", r"(?i).*win.*\.zip", "{roaming}/Yacht Club Games/Mina the Hollower/mods"), once="In Steam, right-click the game, press Properties, then Betas, and choose experimental-modding.")
steam("DOTA 2", client="Dota 2 Client", once="In the window next to the game, type /set_player_id and your number from Dota 2's profile. After every match, type /parse_recent_match.")
mod("Terraria", steam=1281930, workshop=[2922217554], once="You need tModLoader, which is free in Steam once you have Terraria. In it, open Workshop, then Manage Mods, turn on Archipelago, and open its settings to connect.")
mod("Okami HD", get("Axertin/wolf", r"wolf-runtime[\w.-]*\.zip", "{game}"), get("Axertin/okami-apclient", ALL_ZIPS, "{game}/mods"), open=[["{game}/wolf-loader.exe"]], once="Connect before you start or load a save.")
mod("Anodyne", get("SephDB/AnodyneArchipelagoClient", r"AnodyneArchipelago\.zip", "{game}/Mods"), program="AnodyneSharp.exe", open=[["{game}/AnodyneSharp.exe"]], once="This needs the version of the game from itch.io, called Anodyne Sharp.")
mod("Funi Raccoon Game", get("Jeffdev-Archipelago-Implementations/FuniRaccoonAP", ALL_ZIPS, "{game}"), once="Choose a new raccoon on a new save.")
HK = [("ItemChanger", "ItemChanger"), ("MenuChanger", "MenuChanger"), ("Benchwarp", "Benchwarp"), ("QoL", "QoL"), ("Vasi", "Vasi"), ("Archipelago", "Archipelago")]
mod("Hollow Knight", get("modlinks:", "Windows", "{game}/hollow_knight_Data/Managed", linux="Linux"), *[get(f"modlinks:{n}", ".*", f"{{game}}/hollow_knight_Data/Managed/Mods/{to}") for n, to in HK])
mod("Void Sols", once="In Steam, right-click the game, press Properties, then Betas, and choose archipelago-stable.")
mod("The Witness", get("NewSoupVi/The-Witness-Randomizer-for-Archipelago", r"(?i).*\.exe", "{own}=Randomizer.exe"), open=[["steam"], ["{own}/Randomizer.exe"]], once="Start a new game in The Witness before you connect in the window next to it.", **ONLY_WINDOWS)
mod("DREDGE", get("DREDGE-Mods/Winch", r"(?i)Winch.*\.zip", "{game}", only=r"(?:Release/)?"), get("alextric234/ArchipelagoDredgeMod", ALL_ZIPS, "{game}/Mods"), once="Once your save is loaded, press F7 to connect.")
mod("Choo Choo Charles", get("lgbarrere/CCCharles-Random", r"CCCharles_Random\.zip", "{game}/Obscure", only="Obscure/"), once="In the game, press F10. Type /connect, the address and your name.")
steam("Rusted Moss", get=[get("Harlem512/rm-mod-manager", r"rmml_[\w.]*\.zip", "{game}/mods"), get("dgrossmann144/RustedMossArchipelagoClient", ALL_ZIPS, "{local}/Rusted_Moss/mods/rmml")], client=None, type_in=True,
      once="In the game, press the gear and turn on the Archipelago Client.")
OC2 = ("toasterparty/oc2-modding", r"(?i)oc2-modding.*\.zip")
mod("Overcooked! 2", get(*OC2, "{game}", only="(?:.*/)?BepInEx_x86_5[^/]*/"), get(*OC2, "{game}=doorstop_config.ini", only=r"(?:.*/)?steam_doorstop_config\.ini$"), get(*OC2, "{game}/curl", only="(?:[^/]*/)?curl/curl/"),
    get(*OC2, "{game}=leaderboard_scores.csv", only=r"(?:[^/]*/)?leaderboard_scores\.csv$"), get(*OC2, "{game}/BepInEx/plugins", only="(?:.*/)?c-wspp-websocket-[^/]*/win32/"),
    *[get(*OC2, f"{{game}}/BepInEx/plugins={n}.dll", only=rf"(?:[^/]*/)?{re.escape(n)}\.dll$") for n in ("com.github.toasterparty.oc2modding.steam", "Archipelago.MultiClient.Net", "Newtonsoft.Json")])
# These change a lot of the game, so they get a copy of it.
mod("Celeste (Open World)", get("", "{game}", "{own}=Celeste"), get("EverestAPI/Everest", r"main\.zip", "{own}/Celeste", only="main/"), get("PoryGoneDev/Celeste-Archipelago-Open-World", ALL_ZIPS, "{own}/Celeste/Mods", packed=True),
    first=[["{own}/Celeste/MiniInstaller-win64.exe", "headless"]], open=[["{own}/Celeste/Celeste.exe"]], **ONLY_WINDOWS)
DLCQ = ("agilbert1412/DLCQuestipelago", r"DLCQuestipelago\.v[\w.-]*Installer\.zip")
mod("DLCQuest", get("", "{game}", "{own}=DLC"), get(*DLCQ, "{own}/DLC", only="[^/]*/BepInEx ModLoader/"), get(*DLCQ, "{own}/DLC/BepInEx/plugins/DLCQuestipelago", only="[^/]*/DLCQuestipelago Plugin/"),
    open=[["{own}/DLC/BepInEx.NET.Framework.Launcher.exe"]], write=[{"to": "{own}/DLC/ArchipelagoConnectionInfo.json", "text": '{"HostUrl": "{host}", "Port": {port}, "SlotName": "{name}", "DeathLink": false, "Password": ""}'}], **ONLY_WINDOWS)
mod("Dark Souls III", get("nex3/Dark-Souls-III-Archipelago-client", r"DS3\.Archipelago\.[\w.-]*\.zip", "{own}", only="[^/]*/"), first=[["{own}/randomizer/DS3Randomizer.exe"]], open=[["{own}/launchmod_darksouls3.bat"]], dotnet="6.0",
    once="The first window makes your version of the game. Connect there, press Load, and close it when it's done. Next time, just close it.", **ONLY_WINDOWS)
alone("VVVVVV", get("N00byKing/VVVVVV", r"(?i).*win.*\.zip", "{own}"), get("", "{game}/data.zip", "{own}"), program="VVVVVV.exe", steam=70300)
RECIPES["VVVVVV"].update(open=[["{own}/VVVVVV.exe", "-v6ap_name", "{name}", "-v6ap_ip", "{address}"]], type_in=False, write=[{"to": "{own}/frapelago.txt", "text": "{address}"}])
YARIMONO = "=https://raw.githubusercontent.com/msent0/Yarimono-Archipelago/main/yarimono/data/"
PLUGINS_JS = {"find": r"(?s),?(\s*\]\s*;\s*)$"}
mod("Yarimono", get(YARIMONO + "YarimonoAP.js", ".*", "{game}/data/www/js/plugins"), get(YARIMONO + "archipelago.rpgmvp", ".*", "{game}/data/www/img/pictures/H_Scene/_DataBase/DouguIcon"),
    change=[{"to": "{game}/data/www/js/plugins.js", **PLUGINS_JS, "with": ',\n{"name":"YarimonoAP","status":true,"description":"Archipelago randomizer","parameters":{}}$1'}])
mod("Hatsune Miku: Project Diva Megamix+", get("blueskythlikesclouds/DivaModLoader", r"DivaModLoader\.7z", "{game}"), get("Cynichill/Diva-Archipelago-Mod", ALL_ZIPS, "{game}/mods"), steam=1761390, settings={"megamix_options.game_exe": "{game}/DivaMegaMix.exe"})
mod("Geometry Dash", get("geode-sdk/geode", r"geode-v[\w.-]*-win\.zip", "{game}"), get("matorblal-byte/ArchipelagoGD2", r"1257plays\.archipelagogd\.geode", "{game}/geode/mods", packed=True))
SATISFACTORY = '{"profiles": {"Archipelago": {"mods": {"Archipelago": {"version": ">=0.0.0", "enabled": true}}, "name": "Archipelago", "required_targets": null}}, "selected_profile": "Archipelago", "version": 0}'
mod("Satisfactory", get("satisfactorymodding/ficsit-cli", r"ficsit_windows_amd64\.exe", "{own}=ficsit.exe"), keep=["{game}/FactoryGame/Mods"], first=[["{own}/ficsit.exe", "apply", "--local-dir", "{own}/local", "--cache-dir", "{own}/cache"]],
    write=[{"to": "{own}/local/profiles.json", "text": SATISFACTORY}, {"to": "{own}/local/installations.json", "text": '{"installations": [{"path": "{game}", "profile": "Archipelago", "vanilla": false}], "selected_installation": "{game}", "version": 0}'}],
    once="In the game, make a new game with Archipelago's settings under Advanced. That's where you connect.")
RECIPES["Satisfactory"]["type_in"] = True

# Games that are a web page
PAGES = {"Spinball": "https://spineraks-pinball.netlify.app/", "Yacht Dice": "https://yacht-dice-ap.netlify.app/", "Autopelago": "https://autopelago.app/", "Paint": "https://mariomantaw.github.io/jspaint", "Layer8Problem": "https://ap-layer8problem.netlify.app",
                   "Arkham Horror The Card Game": "https://totox00.github.io/ap-ahlcg/index.html"}
PAGES |= {
    "Archipeladoku (Sudoku)": "https://galdiuz.github.io/archipeladoku/", "Chests 'n' Keys": "https://not-aoyama.github.io/ChestsNKeys-Web/", "Elementipelago": "https://elementipelago.peppidesu.dev/",
    "Blockupelago": "https://stefanducharme.github.io/blockupelago/", "Nonopelagram": "https://stefanducharme.github.io/nonogram-archipelago/", "Word Search": "https://apworlds.com/wordipelago",
    "Wordipelago": "https://apworlds.com/wordipelago", "Jigsaw Puzzle for Archipelago": "https://jigsaw-ap.netlify.app/", "Twisty Cube": "https://cube-ap.netlify.app", "Twiddly Gems": "https://gems.browsergam.ing/",
    "Wikipelago": "https://wikipelago.dreskn.fr/", "Bitty Buddies": "https://mr-dr-bean.itch.io/bitty-buddies", "Shellipelago": "https://shellipelago.pages.dev", "Yacht Dice Bliss": "https://yacht-dice-ap.netlify.app/",
}
for name, page in PAGES.items():
    add(name, open=[[page]], type_in=True)
add("Evolve Incremental", open=[["https://the1stburb.github.io/Evolve"]], type_in=True, once="In the box between the messages, type !login, your name and the address.")
add("Hungry Pumkin", open=[["https://hungrypumkin.com"]], type_in=True, once="Press the Archipelago logo in the top left corner.")
add("corru.observer", open=[["https://b.corru.observer/"]], type_in=True, once="Start a new save. Move your mouse to the top left corner, open the sys menu, then Mindspike Data Management and Advanced Operations. Under Modification URL List, enter https://adrthegamedev.github.io/ArchipelagoCorruObserver/archipelago.js")


def page(name, repo, file, where):
    """A web page that comes as a download."""
    folder, _, start = where.rpartition("/")
    alone(name, get(repo, file, "{own}", **({"only": folder + "/"} if folder else {})), program=start)


page("Isles of Trials", "NyanMC/ap-islesoftrials", r"client\.zip", "index.html")
page("Celeste Classic", "NyanMC/ap-celesteclassic", r"client\.zip", "index.html")
page("Build a Jetpack", "NyanMC/build-a-jetpack", r"client\.zip", "index.html")
page("Air Delivery", "qwint/ap-air-delivery", r"client\.zip", "client/index.html")
page("MetroCUBEvania", "AmaziaTheAmazing/ap-metrocubevania", r"Client\.zip", "Client/metrocubevania.html")
page("Watery Words", "spineraks-org/ArchipelagoWateryWords", r"Website\d*\.zip", "Website/index.html")

# Free games, or their engine. We bring all of it.
alone("Celeste 64", get("PoryGoneDev/Celeste64", r"Celeste64-Archipelago-v[\w.-]*-win-x64\.zip", "{own}"), program="Celeste64.exe")
alone("Dracomino", get("DragonWolfLeo/Dracomino", r"Dracomino\.Win\.V[\w.-]*\.zip", "{own}", linux=r"Dracomino\.Linux\.V[\w.-]*\.zip", only="[^/]*/"), program="Dracomino.exe", open_on_linux=[["{own}/Dracomino.x86_64"]])
alone("Meritous", get("FelicitusNeko/meritous-ap", r"meritous-ap-[\w.-]*-win64\.zip", "{own}", linux=r"meritous-ap-[\w.-]*-linux\.zip"), program="meritous-ap.exe", open_on_linux=[["{own}/meritous-ap"]],
      write=[{"to": "{own}/meritous-ap.json", "text": '{"ap-enable": true, "server": "{host}", "port": {port}, "password": null, "slotname": "{name}"}'}])
alone("PixelDraw", get("TheOmnipresence/PixelDraw", r"Windows\.zip", "{own}", linux=r"Linux\.zip"), program="Windows.exe", open_on_linux=[["{own}/Linux"]])
alone("Door to Door Door Salesman", get("TheOmnipresence/DoorSalesman", r"Windows\.zip", "{own}", linux=r"Linux\.zip"), program="Windows.exe", open_on_linux=[["{own}/Linux"]])
alone("Bumper Stickers", get("FelicitusNeko/FlixelBumpStik", r"bumpstik-ap-[\w.-]*-windows\.zip", "{own}", linux=r"bumpstik-ap-[\w.-]*-linux\.zip"), program="BumpStikAP.exe", open_on_linux=[["{own}/BumpStikAP"]])
alone("BK Simulator", get("BK-Simulator/BK-Simulator", r"BKSim_Win_x64_[\w.]*\.zip", "{own}", linux=r"BKSim_Linux_x64_[\w.]*\.zip"), program="BKSim_Win_x64.exe", open_on_linux=[["{own}/BKSim_Linux_x64"]])
alone("Cowtastic Cafe", get("zane31415/APCowtasticCafe", r"CowtasticCafe-Windows-v[\w.-]*\.zip", "{own}", linux=r"CowtasticCafe-Linux-v[\w.-]*\.zip", only="[^/]*/"), program="Cowtastic Cafe.exe", open_on_linux=[["{own}/Cowtastic_Cafe.x86_64"]])
alone("Yet Another Rhythm Game (YARG)", get("energymaster22/YARGAPClient", r"YARGAPClient_[\w.-]*_Windows\.zip", "{own}", linux=r"YARGAPClient_[\w.-]*_Linux\.zip", only="[^/]*/"), program="YARG.exe",
      open_on_linux=RECIPES["YARG (Guitar Hero/Rockband)"]["open_on_linux"], once="YARG needs songs of your own. In its settings, show it the folder they are in.")
AUS = ("ThatOneGuy27/Archipelago-aus", r"AnUntitledStory-AP-[\w.-]*\.zip")
alone("An Untitled Story", get(*AUS, "{own}", only="[^/]*/"), get(*AUS, "{own}=AnUntitledStory.exe", only=r"[^/]*/AnUntitledStory[^/]*\.exe$"), program="AnUntitledStory.exe")
TYRIAN = ("KScl/TyrianArchipelago", r"aptyrian-x64-Release\.zip")
alone("Tyrian / Tyrian 2000", get(*TYRIAN, "{own}", only="[^/]*/"), get(*TYRIAN, "{own}=aptyrian.exe", only=r"[^/]*/aptyrian[^/]*\.exe$"), get("=https://www.camanis.net/tyrian/tyrian21.zip", ".*", "{own}/data", only="[^/]*/"), program="aptyrian.exe")
RECIPES["Tyrian / Tyrian 2000"].update(open=[["{own}/aptyrian.exe", "--connect={name}:@{address}"]], type_in=False)
alone("Iji", get("Minish-Link/Iji-Archipelago", r"IjiRandomizer[\w.-]*\.zip", "{own}", only="[^/]*/"), program="iji.exe", write=[{"to": "{own}/ConnectionInfo.ini", "text": "[Server]\r\nAddress={address}\r\nSlotName={name}\r\nPassword=\r\n"}], once="In the menu, press Connect.")
alone("Hero Core", get("Minish-Link/HeroCore-Archipelago", r"HeroCoreRandomizer[\w.-]*\.zip", "{own}", only="[^/]*/"), program="herocore.exe")
alone("Angband", get("zane31415/APangband", r"APAngband-win64\.zip", "{own}", only="[^/]*/"), program="angband.exe")
alone("Vespadian", get("Quinn-Patrick/Archipelago-Vespadian", r"vespadian\.zip", "{own}"), program="vespadian.exe")
alone("ChecksMate (Chess)", get("chesslogic/chessv", r"APMW-ChessV-Release-[\w.-]*\.zip", "{own}", only="[^/]*/"), program="ChessV.exe", dotnet="7.0")
alone("OpenTTD Cargolock", get("kbab13reel/openttd-archipelago", r"openttd-cargolock-archipelago-v[\w.-]*-win64\.zip", "{own}", only="[^/]*/"), program="openttd.exe")
alone("Super Cat Planet", get("lone01/scp", r"CatPlanetSuperAP\.zip", "{own}", only="[^/]*/"), program="CatPlanetSuper.exe")

# Old games with a free engine, which only need the player's own files
APDOOM = get("Daivuk/apdoom", r"APDOOM_[\w.-]*\.zip", "{own}")
DOOM = [["{own}/crispy-apdoom.exe", "-apserver", "{address}", "-applayer", "{name}", "-game"]]
mod("DOOM 1993", APDOOM, get("", "{game}/base/DOOM.WAD|{game}/DOOM.WAD|{game}/rerelease/DOOM.WAD", "{own}=DOOM.WAD"), steam=2280, open=[DOOM[0] + ["doom"]], type_in=False)
mod("DOOM II", APDOOM, get("", "{game}/base/DOOM2.WAD|{game}/base/doom2/DOOM2.WAD|{game}/rerelease/DOOM2.WAD", "{own}=DOOM2.WAD"), steam=2280, open=[DOOM[0] + ["doom2"]], type_in=False)
mod("Heretic", APDOOM, get("", "{game}/base/HERETIC.WAD|{game}/base/heretic/HERETIC.WAD|{game}/dos/base/HERETIC.WAD|{game}/rerelease/HERETIC.WAD", "{own}=HERETIC.WAD"), steam=3286930,
    open=[["{own}/crispy-apheretic.exe", "-apserver", "{address}", "-applayer", "{name}"]], type_in=False)
add("Faxanadu", files=[{"setting": "frapelago.", "title": "Faxanadu (USA)"}], get=[get("Daivuk/Daxanadu", r"Daxanadu\w*\.zip", "{own}"), get("", "{file}", "{own}=Faxanadu (U).nes")], open=[["{own}/Daxanadu.exe"]], type_in=True)
add("Perfect Dark", files=[{"setting": "frapelago.", "title": "Perfect Dark (USA, version 1.1, as a .z64)", "md5s": ["e03b088b6ac9e0080440efed07c1e40f"]}],
    get=[get("ajeloom/Perfect-Dark-PC-AP", r"pd-ap-x86_64-windows-v[\w.-]*\.zip", "{own}", only="[^/]*/"), get("", "{file}", "{own}/data=pd.ntsc-final.z64")], open=[["{own}/pd.x86_64.exe"]], type_in=True)
# This one left Steam, so the player shows us its folder.
mod("Duke Nukem 3D", get("randomcodegen/NBloodAP", r"NBloodAP\.zip", "{own}"), get("", "{game}/DUKE3D.GRP", "{own}=DUKE3D.GRP"), program="DUKE3D.GRP", open=[["{own}/rednukemAP.exe"]])

# Games by Capcom, with the framework they share
REF = "praydog/REFramework"
mod("Resident Evil 2 Remake", get(REF, r"RE2_TDB66\.zip", "{game}"), get("=https://github.com/FuzzyGamesOn/RE2R_AP_Client/archive/HEAD.zip", ".*", "{game}", only="[^/]*/"), steam=883710, once="In Steam, right-click the game, press Properties, then Betas, and choose dx11_non-rtx.")
mod("Resident Evil 3 Remake", get("praydog/REFramework-nightly", r"RE3\.zip", "{game}"), get("TheRealSolidusSnake/RE3R_AP_Client", r"reframework\w*\.zip", "{game}"), steam=952060)
mod("Resident Evil 7", get(REF, r"RE7\.zip", "{game}"), get("=https://github.com/ElGrenier/RE7_AP_Client/archive/HEAD.zip", ".*", "{game}", only="[^/]*/"), steam=418370)
mod("Dead Rising Deluxe Remastered", get("Str8UpWHITE64/DRAP", r"DRAP_[\d.]*\.zip", "{game}"), steam=2527390)
mod("Resident Evil 4 Remake", get("LiterallyMetaphorical/RE4R-AP-Wizard", r"RE4R-AP-Wizard-v[\w.-]*-win-x64\.zip", "{own}", linux=r"re4r-ap-launcher-v[\w.-]*-linux-x64\.tar\.gz", only="[^/]*/"), steam=2050650, open=[["{own}/RE4R.AP.Launcher.exe"]], **ONLY_WINDOWS)

# More mods
mod("Flipwitch", get("Witchybun/FlipwitchAPClient", r"Flipwitch[\w.-]*\.zip", "{game}"), steam=2131950)
mod("Delivering Hope", get("StellatedCUBE/Delivering-Hope-Archipelago", r"DeliveringHopeArchipelago\.zip", "{game}"), steam=3278930)
mod("Noita - Enemysanity", get("madolinn/NoitaArchipelago", r"NoitaArchipelago-mod\.zip", "{game}/mods/archipelago"), steam=881100, once="In the game, open Mods and turn on Archipelago. Allow unsafe mods there if it asks.")
mod("Slay the Princess — The Pristine Cut", get("Overlord-Draconic-Fire/SlayThePrincessArchipelago", r"SlayThePrincessArchipelago\.zip", "{game}/game"), steam=1989270)
mod("Call of Duty: Black Ops 3 - Zombies", get("colin969/bo3_archipelago", r"BO3APMod[\w.-]*\.zip", "{game}/mods"), steam=311210, once="In the game's menu, open Mods and load bo3_archipelago.")
mod("Star Wars: Episode 1 Racer", get("wcolding/SWR_AP_Client", r"SWR_AP_Client_[\d.]*\.zip", "{game}"), steam=808910)
TYGER = get("ElusiveFluffy/TygerFramework", r"XInput9_1_0\.dll", "{game}")
mod("Ty The Tasmanian Tiger HD Remaster (PC)", TYGER, get("xMcacutt/TygerMemory1", r"TygerMemory\.dll", "{game}/Plugins/Dependencies"), get("xMcacutt-Archipelago/Ty1AP-Client", r"Ty1AP-Client\.zip", "{game}/Plugins", only=r"Ty1AP-Client\.dll$"),
    get("xMcacutt-Archipelago/Ty1AP-Client", r"Ty1AP-Client\.zip", "{game}", only=r"Patch_PC\.rkv$"), steam=411960)
unity("Bloons Tower Defense 6", 960090, "melonloader", ("Matt41321/BloonsArchipelago", r"BloonsArchipelago\.dll"), ("doombubbles/BTD-Mod-Helper", r"Btd6ModHelper\.dll"))
mod("Rayman 2: The Great Escape", get("spitfirex86/Ray2Fix", r"Ray2Fix_[\d.]*\.zip", "{game}"), get("spitfirex86/Twofold", r"Twofold_[\d.]*\.zip", "{game}"), get("spitfirex86/R2Console", r"R2Console_v[\d.]*\.zip", "{game}"),
    get("Aeltumn/Rayman2AP", r"Rayman2AP\.zip", "{game}"), program="Rayman2.exe", open=[["{game}/Ray2x.exe"]], once="This needs the version from GOG.")
mod("Command & Conquer: Mental Omega", get("Heinki/Mental-Omega-Randomizer", r"MentalOmegaRandomizer\.exe", "{game}"), program="MentalOmegaClient.exe", open=[["{game}/MentalOmegaRandomizer.exe"]], **ONLY_WINDOWS)
mod("Stella", steam=2940840, once="In the game's main menu, choose Archipelago.")

# Mods that talk to an Archipelago program
OWN_COPY = "This needs your own copy of version 1.0 of the game (US)."
mod("Ys I Chronicles", get("", "{game}/steam_api.dll", "{game}=steam_api_orig.dll"), get("Glomels/ys-archipelago", r"ys-chronicles-ap-v[\w.-]*\.zip", "{game}", only=r".*?(?:aphook|steam_api)\.dll$"), steam=223810,
    write=[{"to": "{game}/ap_connect.txt", "text": "server={address}\nslot={name}\npassword=\n"}])
steam("League of Legends", get=[get("kbab13reel/Archipelago", r"Connector\.exe", "{own}")], open=[["{own}/Connector.exe"]], once="Start League of Legends the way you always do. The two windows that open here watch your matches.", **ONLY_WINDOWS)
steam("Warcraft 3", get=[get("MatthewMarinets/war3-ap-maps", r"archipelago\.w3n", "{documents}/Warcraft III/Maps/Archipelago", packed=True)], open=[],
      once="Start Warcraft III the way you always do. Under Custom Games, open the Archipelago folder and pick a map.", **ONLY_WINDOWS)
add("Crash Team Racing", files=[{"setting": "frapelago.", "title": "Crash Team Racing (USA, as a .bin)"}], client=None, type_in=False,
    get=[get("dowlle/ctr-native-ap", r"ctr-archipelago-v[\w.-]*-windows-x86\.zip", "{own}", linux=r"ctr-archipelago-v[\w.-]*-linux-x86\.tar\.gz", only="[^/]*/"), get("", "{file}", "{own}/assets=ctr-u.bin")],
    write=[{"to": "{own}/ap-config.txt", "text": "uri={address}\nslot={name}\npassword=\n"}], open=[["{own}/ctr_native_ap.exe"]], open_on_linux=[["{own}/ctr_native_ap"]])
add("The Legend of Zelda: Ocarina of Time - Ship of Harkinian", files=[{"setting": "frapelago.", "title": "The Legend of Zelda: Ocarina of Time (not Master Quest)"}], client=None, type_in=True,
    get=[get("HarbourMasters/Archipelago-SoH", r"SoH_Archipelago_[\w.-]*_Windows\.zip", "{own}", linux=r"SoH_Archipelago_[\w.-]*_Linux\.zip"), get("", "{file}", "{own}=oot.z64")], open=[["{own}/soh.exe"]], open_on_linux=[["{own}/soh.appimage"]],
    once="The first time, let it make its files out of your copy. In the game, press Escape and open the Archipelago menu.")
alone("Jet Set Radio Future", get("rvanmatre50/JSRF-Archipelago-Randomizer", r"JSRF-Unleashed-Archipelago-[\w.-]*-windows-x86_64\.zip", "{own}", only="[^/]*/"), program="JSRF Unleashed.exe",
      once="The first time, it asks where your own copy of the game is. Then open Archipelago and Connect in the menu at the top. F11 shows that menu.", **ONLY_WINDOWS)
steam("Grand Theft Auto: San Andreas", program="gta_sa.exe", get=[get("GTAmodding/ASI-Loader", r"silents_asi_loader_\d*\.zip", "{game}"), get("awakenbad/SanAndreasAP", r"SanAndreasAP-v[\w.-]*\.zip", "{game}/scripts")], open=[["{game}/gta_sa.exe"]], once=OWN_COPY, **ONLY_WINDOWS)
steam("Grand Theft Auto III", program="gta3.exe", get=[get("ThirteenAG/Ultimate-ASI-Loader", r"Ultimate-ASI-Loader\.zip", "{game}"), get("Leiqart/gta3-archipelago", r"GTA3Archipelago-[\w.-]*\.zip", "{game}/scripts", only=r"[^/]*/GTA3Archipelago\.asi$")],
      open=[["{game}/gta3.exe"]], once=OWN_COPY.replace(" (US)", ""), **ONLY_WINDOWS)
steam("Castlevania: Lords of Shadow", steam=234080, get=[get("Haywire32/LoS-Archipelago", r"Game\.Folder\.[\d.]*\.zip", "{game}", only="Game Folder/")], once=CLOUD, **ONLY_WINDOWS)
steam("Red Faction Guerrilla Re-Mars-tered", steam=667720, get=[get("Haywire32/RFG-AP", r"dinput8\.dll", "{game}")], say=["first:/game_folder {game}"], **ONLY_WINDOWS)
add("Undertale Yellow", get=[get("Pugie38/Undertale-Yellow-AP", r"Undertale\.Yellow\.AP\.zip", "{own}", only="(?:Undertale[^/]*/)?")], say=["first:/savepath {local}/Undertale_Yellow"], open=[["{own}/Undertale Yellow.exe"]], **ONLY_WINDOWS)
add("AP Rummy", open=[["https://miiroun.github.io/ap-rummy/"]], client=None, type_in=True)
ARMADA = ("reedwhaley/star-trek-armada-apworld", r"StarTrekArmada-[\w.-]*-win32\.zip")
steam("Star Trek: Armada", program="Armada.exe", get=[get(*ARMADA, "{game}", only=r"armada_\w*\.(?:exe|dll)$")], open=[], once="The first time, it asks for the game's folder. Start missions from the window that opens here.", **ONLY_WINDOWS)
steam("Civilization IV", steam=8800, get=[get("VincentBorchardt/Civ4-Archipelago-Mod", r"Civ4-Archipelago-Mod-[\w.-]*\.zip", "{game}/Beyond the Sword/Mods")], once="In the game, open Advanced, then Load a Mod, and choose Civ4-Archipelago-Mod.", **ONLY_WINDOWS)
RECIPES["PAYDAY 2: Criminal Dawn"] = dict(steam=218620, settings={"pd2_crimdawn.world_options.payday2_path": "{game}/payday2_win32_release.exe"}, get=[get("=https://api.modworkshop.net/mods/58342/download", ".*", "{game}"),
    get("CATEM1NAL/PD2-Criminal-Dawn", r"BLT-Criminal_Dawn\.zip", "{game}/mods")], open=[["steam"]], once="The first time, the game asks to download the basemod. Press Yes, wait, and start it again.", windows_only=True)
mod("Turok 2", get("chikakoo/Turok-2-AP-World", r"Turok2_Randomizer_v[\w.-]*\.zip", "{game}/mods"), steam=405830, client="Turok 2 Client", type_in=False, settings={"turok2_options.turok2_path": "{game}/Turok2.exe"},
    patch=get("", "", "{game}/mods", only=r"rando\.kpf$"), once="In the game's options, turn off Auto-Switch New Weapon.", **ONLY_WINDOWS)

# Factorio runs as a server beside the game. Each player's own mod goes in its folder.
JOIN = "In Factorio, press Multiplayer, then Connect to address, and type localhost."
for name, key in {"Factorio": "factorio_options", "Factorio: Space Age": "factorio_space_age_options", "Factorio Platformer": "factorio_options", "Factorio w/ Bob's Mods": "factorio_bobs_options", "Factorio - Space Age Without Space": "factorio_saws_options"}.items():
    steam(name, steam=427520, settings={f"{key}.executable": "{game}/bin/x64/factorio.exe"}, patch=get("", "", "{roaming}/Factorio/mods"), once=JOIN + (" You need the Space Age expansion." if "Space Age" in name else ""), **ONLY_WINDOWS)

add("Touhou Koumakyou ~ the Embodiment of Scarlet Devil", program="東方紅魔郷.exe", settings={"touhou_eosd_settings.game_exe": "{game}/東方紅魔郷.exe"}, say=["/launch"], open=[], **ONLY_WINDOWS)
steam("Baba Is You", steam=736260, **ONLY_WINDOWS)
steam("Dwarf Fortress", steam=975370, settings={"dwarf_fortress_options.game_path": "{game}/Dwarf Fortress.exe"}, get=[get("EthanTheBrave/Dwarfipelago", r"mods\.zip", "{game}")],
      once="Install DFHack from Steam, which is free. In the game, make a new world, press Mods, and turn on Dwarfipelago first.", **ONLY_WINDOWS)
HADES = "{game}/Content"
add("Hades", settings={"hades_options.styx_scribe_path": "{game}/StyxScribe.py"}, keep=[HADES + "/Scripts", HADES + "/Game"], open=[], first=[[HADES + "/modimporter.exe", "--no-input"]], get=[
    get("SGG-Modding/ModImporter", r"modimporter-windows\.zip", HADES), get("=https://github.com/SGG-Modding/ModUtil/archive/refs/tags/2.10.1.zip", ".*", HADES + "/Mods/ModUtil", only="[^/]*/"),
    get("NaixGames/StyxScribeWithoutREPL", r"StyxScribeWTREPL\.zip", "{game}"), get("NaixGames/Polycosmos", r"Polycosmos\.zip", HADES + "/Mods")], **ONLY_WINDOWS)
steam("Rift Wizard", steam=1271280, settings={"riftwizard_options.root_directory": "{game}/RiftWizard"}, get=[get("TheBigSalarius/RiftWizardArchipelagoMod", r"ArchipelagoMod\.zip", "{game}/RiftWizard/mods"),
      get("=https://raw.githubusercontent.com/DaedalusGame/AAA_Loader/HEAD/AAA_Loader.py", ".*", "{game}/RiftWizard/mods/AAA_Loader")], **ONLY_WINDOWS)
steam("HITMAN: World of Assassination", steam=1659040, get=[get("thepeacockproject/Peacock", r"Peacock-v[\d.]*\.zip", "{own}", only="[^/]*/"), get("BenDipp/Archipelago", r"archipelago\.plugin\.js", "{own}/plugins")],
      open=[["{own}/Start Server.cmd"], ["{own}/PeacockPatcher.exe"], ["steam"]], once="Leave the two windows that open here alone while you play.", **ONLY_WINDOWS)
steam("Running with Rifles", steam=270150, get=[get("mjousse72/archipelago_rwr", r"rwr_archipelago_mod\.zip", "{game}/media/packages")], once="When the game starts, pick the Archipelago mod.", **ONLY_WINDOWS)
steam("A Hat in Time", steam=253230, workshop=[3026842601], once="In Steam, right-click the game, press Properties, then Betas, and choose tcplink.")
steam("Psychonauts", steam=3830, settings={"psychonauts_options.root_directory": "{game}"}, patch=get("", "", "{game}/ModResource/PsychoRando/Scripts", only=r"(?:.*/)?RandoSeed\.lua$"), open=[["{game}/AstralatheLauncher.exe"]],
      get=[get("https://gitlab.com/scrunguscrungus/astralathe", r"(?i).*\.zip", "{game}"), get("Akashortstack/PsychoRando", r"PsychoRandoV[\d.]*\.zip", "{game}/ModResource/PsychoRando", only="[^/]*/[^/]*/")])
steam("Age of Mythology: Retold", steam=1934680, once="In the game's Mods menu, find Fall of the Trident Archipelago Randomizer, subscribe and turn it on. Then restart the game.", **ONLY_WINDOWS)
mod("Teardown", get("Evereliquest/Archipelago", r"data\.zip", "{game}"), steam=1167630, client="Teardown Client", type_in=False, write=[{"to": "{ap}/teardownsettings.json", "text": '{"game_exe_path": "{game}/teardown.exe", "savegame_path": "{local}/Teardown/savegame.xml"}'}], **ONLY_WINDOWS)
steam("Nuclear Throne", steam=242680, get=[get("GraphiteGraphic/NuclearThroneArchipelago", r"archipelago\.mod_v[\d.]*\.zip", "{game}/mods/archipelago.mod")],
      once="In Steam, right-click the game, press Properties, then Betas, and choose ntt_development. This needs a game with every character unlocked.", **ONLY_WINDOWS)
steam("Postal 2", steam=223470, get=[get("SmashUniverse64/postal2-archipelago", re.escape(f), "{game}/System") for f in ("Archipelago.u", "Archipelago.int")], once="In the game, open Workshop, turn on the Archipelago mutator, and start a new game.", **ONLY_WINDOWS)
steam("Grapple Dog", steam=1345860, get=[get("ProfDeCube-org/Archipelago-GrappleDog", r"grappleDogPatch_[\w.]*\.xdelta", "{game}=data.win", changes=True)], **ONLY_WINDOWS)
steam("Lethal Crisis", steam=2438190, get=[get("HyperGeek7/LethalCrisis-AP", r"lethal-crisis-ap\.zip", "{game}")], first=[["{game}/lc-ap_patcher.exe"]], keep=["{game}/Lethal Crisis.p"], **ONLY_WINDOWS)
mod("Freedom Planet 2", BEPINEX5["x86"], get("Kuborros/FP2Lib", r"(?i)FP2Lib.*\.(?:zip|7z)", "{game}"), get("Knuxfan24/Freedom-Planet-2-Archipelago", r"Archipelago\.7z", "{game}"), steam=595500)
steam("Zork: Grand Inquisitor", steam=570680, get=[get("=https://downloads.scummvm.org/frs/scummvm/2.7.1/scummvm-2.7.1-win32-x86_64.zip", ".*", "{own}", only="(?:scummvm[^/]*/)?")], open=[["{own}/scummvm.exe", "--path={game}", "--recursive", "--auto-detect"]], **ONLY_WINDOWS)
steam("Elden Ring Nightreign", steam=2622380, open=[["{game}/Game/nightreign.exe"]], write=[{"to": "{game}/Game/steam_appid.txt", "text": "2622380"}], once="Turn off anything online in the game's settings, and make a new save for every game.", **ONLY_WINDOWS)
mod("VIVIDLOPE", get("EmilyEmmi/VIVIDLOPE-AP", r"VIVIDLOPE-AP\.xdelta", "{game}=data.win", changes=True), steam=2078510)
steam("Pizza Tower", steam=2231450, get=[get("https://gamebanana.com/mods/598236", r"(?i).*\.(?:zip|7z|xdelta)", "{game}=data.win", changes=True, only=r"(?:.*/)?[^/]*\.xdelta$")])

# More mods with everything inside
SEKIRO = "antonovanton000/SekiroArchipelagoClient"
mod("Sekiro: Shadows Die Twice", get(SEKIRO, r"randomizerAP_windows_v[\w.-]*\.zip", "{game}", linux=r"randomizerAP_linux_v[\w.-]*\.zip"), steam=814380, open=[["{game}/randomizerAP/SekiroAPClient.exe"]], once="Connect, wait for the list of items, and press Launch Game. In the game's options, choose to play offline.")
mod("Bayonetta", get("Boi-027/BayonettaArchipelago", r"dinput8\.dll", "{game}"), steam=460790, once="In the title menu, choose Archipelago.")
mod("Caves of Qud", get("SabreCat/CavesOfQudArchipelagoRandomizer", r"CavesOfQudArchipelagoRandomizer\.zip", "{user}/AppData/LocalLow/Freehold Games/CavesOfQud/Mods"), steam=333640, once="In the game, open Mods, approve the Archipelago mod, and start a new game in Joppa.")
mod("Dark Souls II", get("WildBunnie/DarkSoulsII-Archipelago", r"dinput8_sotfs\.dll", "{game}/Game=dinput8.dll"), steam=335300, once="In the window that opens with the game, type /connect, the address and your name. In your settings, choose Scholar of the First Sin.")
for number, name in ((2, "FyreDay/Ty2AP-Client"), (3, "xMcacutt-Archipelago/Ty3AP-Client")):
    client = (name, rf"Ty{number}AP-Client\.zip")
    mod(f"Ty the Tasmanian Tiger {number}", TYGER, get({2: "FyreDay", 3: "xMcacutt"}[number] + f"/TygerMemory{number}", rf"TygerMemory{number}\.dll", "{game}/Plugins/Dependencies"),
        get(*client, "{game}/Plugins", only=rf"Ty{number}AP-Client\.dll$"), get(*client, "{game}", only=r"Patch_PC\.rkv$"), steam=411960 + 10 * number - 10)
mod("Fez", get("", "{game}", "{own}=Fez"), get("FEZModding/HAT", r"HATinstaller-win-x64\.exe", "{own}", linux=r"HATinstaller-linux-x64"), get("nhyldmar/fez-ap", r"FezAP\.zip", "{own}/Fez/Mods/FezAP"), get("FEZModding/FEZUG", r"FEZUG\.zip", "{own}/Fez/Mods/FEZUG"),
    steam=224760, first=[["{own}/HATinstaller-win-x64.exe", "{own}/Fez"]], open=[["{own}/Fez/HAT.exe"]], **ONLY_WINDOWS)
mod("Look Outside", get("Turese/LOArchipelagoPlugins", r"LOAPClient\.zip", "{game}", only="Look Outside/"), steam=3373660,
    change=[{"to": "{game}/js/plugins.js", **PLUGINS_JS, "with": ',\n{"name":"archipelago","status":true,"description":"Archipelago.js build for Look Outside client","parameters":{}}$1'}])
unity("Yooka-Replaylee", 2448020, "melonloader", ("ninpalk/ReplayleeAPMod", r"Mods\.zip"))
mod("Cassette Beasts", get("sitskin/apCassetteBeasts", r"cassBeastAP\.pck", "{roaming}/CassetteBeasts/mods"), steam=1321440, once="In the game's settings, the last tab is for Archipelago.")
steam("Dome Keeper", steam=1637320, workshop=[3817887179], client=None, type_in=True, once="In the main menu, open Mod configuration to connect.")
mod("Puyo Puyo Tetris", get("dragonchem/Puyo-Puyo-Tetris-Archipelago", r"Puyo-Puyo-Tetris-Archipelago-v[\w.-]*\.zip", "{own}"), steam=546050, open=[["steam"], ["{own}/Puyo-Puyo-Tetris-Archipelago.exe"]], **ONLY_WINDOWS)
SA = "Press Install Loader, tick the Archipelago mod in the list, then press Save & Play. The mod's own settings are where you connect."
mod("Sonic Adventure DX", get("X-Hax/SA-Mod-Manager", r"(?i)release_x64\.(?:7z|zip)", "{own}"), get("ClassicSpeed/sadx-classic-randomizer", r"SADX_Archipelago_v[\w.-]*\.zip", "{game}/mods"), steam=71250, open=[["{own}/SAModManager.exe"]], dotnet="8.0", once=SA, **ONLY_WINDOWS)
mod("Sonic Adventure 2 Battle", get("X-Hax/SA-Mod-Manager", r"(?i)release_x64\.(?:7z|zip)", "{own}"), get("PoryGone/SA2B_Archipelago", r"(?i)SA2B_Archipelago.*\.zip", "{game}/mods"), steam=213610, open=[["{own}/SAModManager.exe"]], dotnet="8.0", once=SA, **ONLY_WINDOWS)
add("Animal Crossing (GameCube)", files=[{"setting": "frapelago.", "title": "Animal Crossing (USA, as an .iso, .gcm or .ciso)"}], client=None, write=[{"to": "{own}/ap_config.ini", "text": "host = {address}\nslotname = {name}\npassword =\n"}],
    get=[get("randomouscrap98/AP_ACGC_PC", r"AnimalCrossingAP-[\d.]*\.zip", "{own}", linux=r"AnimalCrossingAP-[\d.]*-linux\.tar\.gz", only="[^/]*/"), get("", "{file}", "{own}/rom")], open=[["{own}/AnimalCrossing.exe"]], open_on_linux=[["{own}/AnimalCrossing"]])

# Minecraft. The player has their own, from Mojang.
MINE = "This needs Minecraft: Java Edition. In its launcher, choose the entry that starts with Frapelago, next to the green Play button."
EULA = " By playing you agree to Minecraft's rules for servers: aka.ms/MinecraftEULA"
add("Minecraft", client=None, open=[["minecraft", "neoforge", "minecraft"]], once=MINE + " Then open Multiplayer and join the world called Frapelago." + EULA)
add("Minecraft Dig", client=None, open=[["minecraft", "forge", "minecraft_dig"]], once=MINE + " Then open Multiplayer, join the world called Frapelago, and type /start." + EULA)
add("Minecraft [AEM]", client=None, type_in=True, get=[get("KuroLynx/ArchipelagoMinecraft", r"aem-[\w.+-]*\.jar", "{own}/mods")], open=[["minecraft", "fabric"]], once=MINE + " Then make a new singleplayer world, and fill in its Archipelago tab.")
add("Minecraft Fabric", client=None, type_in=True, get=[get("threecrowsinatrenchcrowt/MinecraftFabricAPWorld", r"archipelago-[\w.+-]*\.jar", "{own}/mods")], open=[["minecraft", "fabric"]], once=MINE + " Then make a new singleplayer world.")
add("Wynncraft (Minecraft Server)", client=None, type_in=True, get=[get("EpicPuppy613/Wynnpelago", r"wynnpelago-[\w.+-]*\.jar", "{own}/mods")], open=[["minecraft", "fabric", "wynntils"]],
    once=MINE + " Then open Multiplayer, join play.wynncraft.com, and type /archipelago connect, followed by the address, the port and your name.")

# The last PC games, one by one
mod("Valheim", get(THUNDER + "denikson/BepInExPack_Valheim/", r"mod\.zip", "{game}", only="BepInExPack_Valheim/"), get(THUNDER + "ValheimModding/Jotunn/", r"mod\.zip", "{game}/BepInEx/plugins/Jotunn", only=r"(?:plugins/)?[^/]*\.dll$"),
    get("xyzzy44/ValheimArchipelagoRandomizer", r"ValheimRandomizer-[\w.-]*\.zip", "{game}"), steam=892970, once="In the window that opens with the game, tick Randomized before you connect.")
unity("Against the Storm", 1336490, "bepinex5", "ATS_for_AP_Team/Against_The_Storm_for_Archipelago")
steam("Rune Factory 4 Special", steam=1580240, settings={"rf4_settings.rf4s_install_path": "{game}"}, open=[], **ONLY_WINDOWS)
page("The Forged Curse", "cheesepak/ap-forged-curse", r"client\.zip", "client/index.html")
mod("Vision Soft Reset", BEPINEX5["x64"], get("kumquat-ir/vsrap", r"vsrap-[\w.-]*\.zip", PLUGINS), steam=1005450)
mod("ClusterTruck", get("Nullctipus/ArchipelagoClusterTruck", r"BepInEx\.zip", "{game}"), get("Nullctipus/ArchipelagoClusterTruck", r"ArchipelagoClusterTruck\.zip", PLUGINS), steam=397950)
steam("Megabyte Punch", steam=248550, get=[BEPINEX5["x86"], get("padlockRadio/Megabyte-Punch-AP", r"MegabytePunchAP-[\w.-]*\.zip", PLUGINS + "/MegabytePunchAP", only=r"(?:.*/)?[^/]*\.dll$"),
      get("padlockRadio/Megabyte-Punch-AP", r"MegabytePunchAP-[\w.-]*\.zip", "{game}/BepInEx/config", only=r"(?:.*/)?BepInEx\.cfg$"),
      get("", "C:/Windows/assembly/GAC_MSIL/System.Core/3.5.0.0__b77a5c561934e089/System.Core.dll", "{game}/MegabytePunch_Data/Managed")], once="This needs .NET Framework 3.5, which Windows offers to turn on under Optional features.", **ONLY_WINDOWS)
mod("V Rising", get(THUNDER + "BepInEx/BepInExPack_V_Rising/", r"mod\.zip", "{game}", only="BepInExPack_V_Rising/"), get("dghalfor/Archipelago.VRising", r"plugins_[\w.-]*\.zip", PLUGINS, only=r"(?:.*/)?[^/]*\.dll$"), steam=1604030,
    once="Start a private game. In its chat, type .connect, your name and the address.")
alone("YAYARG (YARG Custom Songs)", get("YARC-Official/YARG", r"YARG_v[\w.-]*-Windows-x64\.zip", "{own}"), {**BEPINEX5["x64"], "to": "{own}"}, get("Thedrummonger/YargArchipelagoPluginV2", r"YargArchipelagoPluginStable\.zip", "{own}/BepInEx/plugins"), program="YARG.exe",
      once="YARG needs songs of your own. In its settings, show it the folder they are in.")
HIDE = [{"to": "{game}/BepInEx/config/BepInEx.cfg", "text": "[Chainloader]\nHideManagerGameObject = true\n"}]
mod("Very Very Valet", {**BEPINEX5["x64"], "to": "{game}/windows"}, get("xMcacutt-Archipelago/VeryVeryValet-APClient", ALL_ZIPS, "{game}/windows/BepInEx/plugins"), steam=1448840, type_in=True, write=[{**HIDE[0], "to": "{game}/windows/BepInEx/config/BepInEx.cfg"}])
mod("Bendy and the Ink Machine", get("https://builds.bepinex.dev/projects/bepinex_be", r"BepInEx-Unity\.Mono-win-x64-.*\.zip", "{game}"), get("Lorecrafter703/BendyAndTheArchipelagoMachine", ALL_ZIPS, PLUGINS), steam=622650, type_in=True, write=HIDE)
mod("Blue Fire", get("Nebulea-dev/Blue-Fire-Archipelago", ALL_ZIPS, "{game}"), steam=1220150)
mod("Supraland", get("DrNjitram/SuprAP", ALL_ZIPS, "{game}", only=r"Supraland/"), steam=813630)
mod("Bloodstained: Ritual of the Night", get("vgfreak95/BloodstainedAPClient", r"(?i)Bloodstained[\w.-]*\.zip", "{game}", only=r"(?:[^/]*/)?Game/"), steam=692850, once="Start a new story save. Once you're in, press F5 to connect.")
reloaded("Sonic Heroes", "Tsonic_win.exe", "Sonic_Heroes_AP_Client", get("https://gamebanana.com/mods/582396", r"(?i).*\.(?:7z|zip)", "{own}/Mods/Sonic_Heroes_AP_Client"), get("crosire/d3d8to9", r"d3d8\.dll", "{game}"), program="Tsonic_win.exe")

# Sonic games share a loader. It reads which mods are on from a list.
HEDGE = "=https://raw.githubusercontent.com/thesupersonic16/HedgeModManager/rewrite/HedgeModManager/Resources/ModLoader/"


def hedge(name, app, loader, repo, file, folder="Archipelago", **more):
    dll, mods = {"HE1ML.dll": "d3d9.dll", "HE2ModLoader.dll": "d3d11.dll"}[loader], "mods_shadow" if app == 2513280 else "mods"
    ini = f"{{game}}/{mods}/{folder}/mod.ini"
    mod(name, get(HEDGE + loader, ".*", "{game}=" + dll), get(repo, file, f"{{game}}/{mods}"), steam=app, **{"write": [
        {"to": "{game}/cpkredir.ini", "text": f"[CPKREDIR]\nEnabled=1\nEnableSaveFileRedirection=0\nModsDbIni={{game}}/{mods}/ModsDB.ini\nSaveFileFallback=cpkredir.sav\nSaveFileOverride=\nLogType=none\n"},
        {"to": f"{{game}}/{mods}/ModsDB.ini", "text": f"[Main]\nManifestVersion=1.1\nReverseLoadOrder=0\nActiveModCount=1\nActiveMod0=archipelago\nFavoriteModCount=0\n[Mods]\narchipelago={ini}\n[Codes]\nCodeCount=0\n"}],
        "change": [{"to": ini, "find": f'(?m)^{key}=.*$', "with": f'{key}="{value}"'} for key, value in (("Address", "{address}"), ("Username", "{name}"))], **more})


hedge("Sonic Frontiers", 1237320, "HE2ModLoader.dll", "OnakuTV/FrontiersAP", r"(?i)archipelago[\w.-]*\.(?:zip|7z)")
hedge("Shadow Generations", 2513280, "HE2ModLoader.dll", "OnakuTV/ShadGensAP", r"(?i)archipelago[\w.-]*\.(?:zip|7z)", open=[["{game}/SONIC_X_SHADOW_GENERATIONS.exe"]])
hedge("Sonic Generations", 71340, "HE1ML.dll", "absoluteSpacehead/SonicGenerationsAP", r"(?i).*\.(?:zip|7z)", folder="SonicGenerationsAP", change=[
    {"to": "{game}/mods/SonicGenerationsAP/Config.ini", "find": f"(?m)^{key} ?=.*$", "with": f"{key}={value}"} for key, value in (("ServerAddress", "{address}"), ("SlotName", "{name}"))])

# These have an Archipelago program too
LOOSE = [{"to": "{game}/loose.txt", "find": r"(?s)\s*\z", "with": "\nmods/sr2ap_core_files\nmods/sr2ap_seed_files\n"}]
steam("Saints Row 2", steam=9480, get=[get("hoXyy/SaintsRow2Archipelago", r"SR2Archipelago\.zip", "{game}")], patch=get("", "", "{game}/mods", only="(?:mods/)?"), change=LOOSE,
      once="First install the Juiced Patch for this game: kobraworks.com/juiced. It says which file makes the game run on today's computers.", **ONLY_WINDOWS)
steam("Nubby's Number Factory", steam=3191030, get=[get("UnderminersTeam/UndertaleModTool", r".*UndertaleModToolCLI_Windows\.zip", "{own}/tool", only=r"(?:UndertaleModToolCLI[^/]*/)?"), get("SsL2727/nubbys-number-factory-apworld", r"PatchApItemLockV30_MASTER\.csx", "{own}")],
      first=[["{own}/tool/UndertaleModCli.exe", "load", "{game}/data.win", "--scripts", "{own}/PatchApItemLockV30_MASTER.csx", "--output", "{game}/data.win"]], keep=["{game}/data.win"], open=[], **ONLY_WINDOWS)
steam("Shadow Man Remastered", steam=1413870, get=[get("bropacman/shadow-man-remastered-ap-world", r"shadow_man_ap_companion\.exe", "{own}")], first=[["{own}/shadow_man_ap_companion.exe", "--_run-apply-seed", "{patch}", "--game-dir", "{game}"]],
      open=[["{game}/thoth_x64_patched.exe"]], **ONLY_WINDOWS)
steam("Deep Rock Galactic", steam=548430, settings={"deep_rock_galactic_options.root_directory": "{game}/FSD/Mods"}, once="In the game, open the Modding menu, find Archipelago, and subscribe to it. Then restart the game.", **ONLY_WINDOWS)
steam("Age of Empires II: Definitive Edition", steam=813780, settings={"age2de_options.user_folder": "{user}/Games/Age of Empires 2 DE/*"}, get=[get("dmwever/Ageipelago", r"age\.2\.files\.zip", "{own}/files")], say=["/install"],
      once="Start the game once without Frapelago first, so that it makes its folders.", **ONLY_WINDOWS)
steam("DOOM: The Dark Ages", steam=3017860, get=[get("FlavorfulGecko5/EntityAtlan", r"AtlanModLoader_v_[\w.]*\.zip", "{game}"), get("snowzzrra/TheDarkArchipelago", r"DOOM-The-Dark-Ages-Archipelago-[\w.-]*\.zip", "{game}", only=r"(?:DOOM[^/]*/)?")],
      first=[["{game}/AtlanModLoader.exe", "--nolaunch"], ["{game}/StageLogo.exe"]], keep=["{game}/base/packagemapspec.json"], once="If the game won't start on its own later, have Steam check its files.", **ONLY_WINDOWS)
mod("C&C Reloaded", get("Heinki/Reloaded-Randomizer", r"CnCReloadedRandomizer\.exe", "{game}"), program="CnCReloadedClient.exe", open=[["{game}/CnCReloadedRandomizer.exe"]], **ONLY_WINDOWS)
mod("Garry's Mod (apAdventure)", *[get("FredyH/GWSockets", rf"gmsv_gwsockets_{bits}\.dll", "{game}/garrysmod/lua/bin") for bits in ("win32", "win64")], get("ChrisCj8/gm_ap", r"gmap\.zip", "{game}/garrysmod/addons/gmap"),
    get("ChrisCj8/ap_adventure", r"apadv\.zip", "{game}/garrysmod/addons"), steam=4000, type_in=True, once="In the game, choose the game mode apAdventure at the bottom right, then start a new game on the map ap_orange. Hold C, press Connection on the left, and fill in the address and your name.",
    write=[{"to": "{ap}/gmod_apadv/gmodpath.txt", "text": "{game}"}])
mod("Frogmonster", steam=1853760, once="In Steam, right-click the game, press Properties, then Betas, and choose archipelago.")
SHAPEZ2 = "{user}/AppData/LocalLow/tobspr Games/shapez 2"
steam("shapez 2", steam=2162800, client="patch", settings={"shapez_2_settings.save_data_folder": SHAPEZ2}, get=[get("BlastSlimey/2hapezipelago", r"2hapezipelago-[\w.-]*\.zip", SHAPEZ2 + "/mods/2hapezipelago")], type_in=True, once="Start a new game and choose the scenario made for Archipelago.")
alone("Super Mario 64", get("N00byKing/SM64AP-Launcher", r"SM64AP-Launcher_windows\.zip", "{own}"), program="SM64APLauncher.exe", client=None, once="The first time, it asks for your own copy of the game (USA), and builds the game from it. That takes a while.", **ONLY_WINDOWS)
RECIPES["Super Mario 64 - Spicy Mycena 64"] = {**RECIPES["Super Mario 64"], "once": "In the list of versions, choose Spicy Mycena 64. " + RECIPES["Super Mario 64"]["once"]}


def aurie(name, app, exe, bits, *gets, **more):
    """Aurie wakes up mods in games made with GameMaker. Its patcher changes the game's program, so we keep the original."""
    steam(name, steam=app, get=[get("AurieFramework/Aurie", rf"AurieCore{bits}\.dll", "{game}/mods/native=AurieCore.dll"), get("AurieFramework/Aurie", r"AuriePatcher\.exe", "{game}/mods/bin"), get("AurieFramework/YYToolkit", rf"YYToolkit{bits}\.dll", "{game}/mods/aurie=YYToolkit.dll"), *gets],
          first=[["{game}/mods/bin/AuriePatcher.exe", "{game}/" + exe, "{game}/mods/native/AurieCore.dll", "install"]], keep=["{game}/" + exe], **ONLY_WINDOWS, **more)


aurie("Well Dweller", 3699590, "WellDweller.exe", "-x86", get("OSoffocles/Well-Dweller-APWorld", r"WellDwellerAP\.dll", "{game}/mods/aurie"))
aurie("HoloCure - Save the Fans!", 2420510, "HoloCure.exe", "", *[get("PippleCultist/HoloCureArchipelagoMod", n + r"\.dll", "{game}/mods/aurie") for n in ("CallbackManagerMod", "HoloCureArchipelagoMod")], get("PippleCultist/HoloCureArchipelagoMod", r"APCpp\.dll", "{game}"))
mod("Gemcraft: Frostborn Wrath", get("gemforce-team/BezelModLoader", r"bezel-installer-v[\w.-]*\.exe", "{game}=bezel-installer.exe"), get("Levisaxos/Archipelago_GemcraftFrostbornWrath", r"ArchipelagoMod\.swf", "{game}/Mods"), steam=1106530,
    first=[["{game}/bezel-installer.exe"]], keep=["{game}/META-INF/AIR/application.xml"], **ONLY_WINDOWS)
CONTROL = "Alias-Cynestal/ArchipelagoControlClient"
mod("Control (Ultimate Edition)", get(CONTROL, r"Ap\.Control\.exe", "{own}"), get(CONTROL, r"Ap\.Control\.Patcher\.exe", "{own}"), steam=870780, first=[["{own}/Ap.Control.Patcher.exe", "apply", "all", "--game", "{game}"]], open=[["{own}/Ap.Control.exe"], ["steam"]],
    once="Before you play without Frapelago again, have Steam check the game's files.", **ONLY_WINDOWS)
mod("Blender", get("GBFound/BlenderArchipelago", r"BlenderArchipelago\.zip", "{own}", packed=True), steam=365670, first=[["{game}/blender.exe", "--command", "extension", "install-file", "-r", "user_default", "-e", "{own}/BlenderArchipelago.zip"]], open=[["{game}/blender.exe"]],
    once="Archipelago is in the panel at the right of the 3D view. Press N to see it.", **ONLY_WINDOWS)
CRYSTAL = ("Emerassi/CrystalProjectAPWorld", r"CrystalProjectAPModInstaller\.zip")
mod("Crystal Project", get(*CRYSTAL, "{game}", only=r"(?:[^/]*/)??(?:Content/.*|[^/]*\.dll)$"), get(*CRYSTAL, "{game}=Crystal Project.exe", only=r"(?:.*/)?CrystalProjectAP\.bsdiff$", changes=True), steam=1637730, open=[["{game}/Crystal Project.exe"]],
    once="In Steam, right-click the game, press Properties, then Betas, and choose archipelago.")
IHYPS = ("chloebangbang/Archipelago", r"ihypsap_win\.zip")
mod("I Hate You, Please Suffer", get(*IHYPS, "{game}"), get(*IHYPS, "{game}=Game.rgss3a", only=r"(?:.*/)?Game\.bps$", changes=True), steam=2583620, open=[["{game}/Start Game.bat"]], **ONLY_WINDOWS)
DR2C = ("PixelShake92/DR2C-AP", r"dr2c-archipelago-v[\w.-]*\.zip")
mod("Death Road to Canada", get(*DR2C, "{game}/deathforth", only=r"(?:[^/]*/)?mod/"), get(*DR2C, "{own}", only=r"(?:.*/)?DRTC_Client\.pyw?$"), steam=252610, open=[["{python}", "{own}/DRTC_Client.py"], ["steam"]], windows_only=False)
FTLMAN = "{own}/ftlman/ftlman.exe"
mod("FTL: Faster Than Light", get("afishhh/ftlman", r"ftlman-x86_64-pc-windows-gnu\.zip", "{own}"), get("=https://github.com/FTL-Hyperspace/FTL-Hyperspace/releases/download/v1.23.1/FTL.Hyperspace.1.23.1-Windows.zip", ".*", "{own}", only=r"(?:.*/)?Hyperspace\.ftl$"),
    get("TheLiloji/FTLArchipelago", r"ArchipelagoFTL\.ftl", "{own}", packed=True), get("TheLiloji/FTLArchipelago", r"Hyperspace\.dll", "{own}"), steam=212680, keep=["{game}/" + n for n in ("ftl.dat", "FTLGame.exe", "Hyperspace.dll", "xinput1_4.dll")],
    first=[[FTLMAN, "hyperspace-install", "1.23.1", "-d", "{game}"], [FTLMAN, "patch", "-d", "{game}", "{own}/Hyperspace.ftl", "{own}/ArchipelagoFTL.ftl"], ["{python}", "-c", "import shutil, sys; shutil.copy(*sys.argv[1:])", "{own}/Hyperspace.dll", "{game}/Hyperspace.dll"]],
    once="In the game's main menu, press Connect to a multiworld.", **ONLY_WINDOWS)
steam("Guild Wars 2", steam=1284210, client=None, type_in=True, get=[get("blish-hud/Blish-HUD", r"Blish\.HUD[\w.-]*\.zip", "{own}"), get("Feldar99/Archipelago", r"GuildWars2Archipelago[\w.-]*\.zip", "{documents}/Guild Wars 2/addons/blishhud/modules", only=r"(?:.*/)?[^/]*\.bhm$")],
      open=[["{own}/Blish HUD.exe"], ["steam"]], once="Click the Blish HUD icon at the top left of the game, open Modules, and turn on Archipelago.", **ONLY_WINDOWS)
steam("Team Fortress 2 (Mann vs Machine)", steam=440, client=None, type_in=True, get=[get("m-this/tf2-archipelago", r"tf2ap\.exe", "{own}")], open=[["{own}/tf2ap.exe"], ["steam"]], once="A page opens in your browser and sets up a server for you. The first time, that downloads several gigabytes.", **ONLY_WINDOWS)
mod("Crazy Taxi 3", get("ThirteenAG/Ultimate-ASI-Loader", r"Ultimate-ASI-Loader\.zip", "{game}"), get("Hamsterface/ct3-archipelago", r"ct3-archipelago\.7z", "{game}/Plugins", only=r"(?:Plugins/)?"), program="CT3.exe", open=[["{game}/CT3.exe"]],
    write=[{"to": "{game}/Plugins/ct3-archipelago.ini", "text": "[Archipelago]\nAddress = {address}\nPlayer = {name}\nPassword =\n"}])
mod("Final Fantasy X", get("FFX-AP/Archipelago-FFX-Client", r"fahrenheit\.zip", "{game}"), steam=359870, open=[["{game}/fahrenheit/bin/fhstage0.exe", "../../FFX.exe"]], **ONLY_WINDOWS)
alone("Viva Piñata: Trouble in Paradise", get("SolarCookies/TiP-Recomp", r"retip-[\w.-]*-win-amd64\.zip", "{own}"), get("dlueben1/Viva-Pinata-TiP-Archipelago", r"viva-client-mod-[\w.-]*\.zip", "{own}/mods"), program="retip.exe", client="Launch TiP",
      write=[{"to": "{own}/mods/mods.json", "text": '{"disabled": [], "load_order": ["VivaAP"]}'}], once="The first time, it asks for your own copy of the game, as an .iso.", **ONLY_WINDOWS)
mod("Sonic Unleashed", get("TwinklePillar/Unleashed-Archipelago", r"UnleashedAP-Windows-[\w.-]*\.zip", "{game}"), program="UnleashedRecomp.exe", open=[["{game}/UnleashedAP-Windows.exe"]],
    once="First set up Unleashed Recompiled with your own copy of the game. Then show Frapelago its folder.", **ONLY_WINDOWS)
alone("Teamfight Tactics", get("Alpaka623/tft-archipelago-releases", r"TFT-Archipelago-Setup-[\w.-]*\.exe", "{own}=Setup.exe"), program="Setup.exe", once="Start Teamfight Tactics the way you always do. The helper that opens here watches your matches.", **ONLY_WINDOWS)
mod("Uncanny Cat Golf", *[get(repo, file, "{roaming}/Uncanny Cat Golf/mods", packed=True) for repo, file in (("JustSomeJello/Cooler-Mods", r"CoolerMods_[\w.-]*\.zip"), ("Jeffdev-Archipelago-Implementations/UncannyCatAP", r"UncannyCatAP_[\w.-]*\.zip"))],
    program="Uncanny Cat Golf.exe", open=[["{game}/Uncanny Cat Golf.exe"]])
mod("Celeste: Strawberry Jam", get("", "{game}", "{own}=Celeste"), get("EverestAPI/Everest", r"main\.zip", "{own}/Celeste", only="main/"), get("rubys37/StrawberryJamArchipelago", r"SJArchipelago\.zip", "{own}/Celeste/Mods", packed=True), steam=504230,
    **{k: v for k, v in RECIPES["Celeste (Open World)"].items() if k in ("first", "open", "open_on_linux", "windows_only")}, once="The first time, in Mod Options, press Install missing dependencies. It gets Strawberry Jam for you, which is large.")
mod("One Must Fall: 2097", get("stubobis1/openomf", r"openomf-windows\.[\w.-]*\.zip", "{own}", linux=r"openomf-linux\.[\w.-]*\.zip", only=r"(?:openomf[^/]*/)?"), get("", "{game}", "{own}=resources"), program="", open=[["{own}/openomf.exe"]], open_on_linux=[["{own}/openomf"]],
    once="Show Frapelago the folder with your own copy of the game.")
alone("The Legend of Dragoon", get("Legend-of-Dragoon-Modding/Severed-Chains", r"(?i)Severed_Chains[\w.-]*Windows[\w.-]*\.zip", "{own}", linux=r"Severed_Chains_Linux\.tar\.gz"), get("pkolb-dev/Archipelagoon", r"archipelagoon\.zip", "{own}/mods"),
      *[get("", "{file" + n + "}", "{own}/isos") for n in ("", "2", "3", "4")], files=[{"setting": f"frapelago.legend_of_dragoon_{n}", "title": f"The Legend of Dragoon, disc {n} (USA, as a .bin or .iso)"} for n in (1, 2, 3, 4)], program="launch.bat", open_on_linux=[["{own}/launch"]],
      once="In the game's options, open Mods and turn on Archipelagoon.")
mod("Shivers", get("=https://downloads.scummvm.org/frs/scummvm/2.9.1/scummvm-2.9.1-win32-x86_64.zip", ".*", "{own}/scummvm", only="[^/]*/"), get("Shivers-Randomizer/Shivers-Randomizer", ALL_ZIPS, "{own}/randomizer"), program="",
    open=[["{own}/scummvm/scummvm.exe", "--path={game}", "--auto-detect"], ["{own}/randomizer/Shivers Randomizer*.exe"]], once="Show Frapelago the folder with your own copy of the game. In the randomizer's window, press Attach and choose ScummVM.", **ONLY_WINDOWS)


def livesplit(name, app, dll, settings, *gets, **more):
    """These randomizers live in LiveSplit, a timer. We give it a layout with only the randomizer, already filled in."""
    import os
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "livesplit.lsl"), encoding="utf-8") as file:
        text = file.read().replace("THE_DLL", dll).replace("THE_SETTINGS", "".join(f"<{k}>{v}</{k}>" for k, v in settings.items()))
    mod(name, get("LiveSplit/LiveSplit", r"LiveSplit_[\d.]*\.zip", "{own}"), *gets, steam=app, write=[{"to": "{own}/frapelago.lsl", "text": text}], open=[["{own}/LiveSplit.exe", "-l", "{own}/frapelago.lsl"], ["steam"]], **ONLY_WINDOWS, **more)


livesplit("Ender Lilies: Quietus of the Knights", 1369630, "EnderLilies.Randomizer.dll", {"Version": "1.0", "APSlotName": "{name}", "APServer": "{address}"}, get("Trexounay/EnderLilies.Randomizer", r"EnderLilies\.Randomizer\.zip", "{own}/Components"),
          once="In the LiveSplit window, right-click, press Edit Layout, then Layout Settings, and connect there.")
livesplit("Momodora 4 - Reverie Under the Moonlight", 428550, "MomodoraRandomizer.dll", {"url": "{host}", "port": "{port}", "slot": "{name}", "password": ""}, get("ordinary-magic/MomodoraArchipelagoRandomizer", r"momo4_livesplit\.zip", "{own}"),
          once="Start a new game. If nothing happens, right-click the LiveSplit window, press Edit Layout, then Layout Settings, and connect there.")
alone("Sonic Dreams Collection", get("=https://drive.usercontent.google.com/download?id=1mAxWu9gZlft0GG-cVcvFAzuBXHVSwXdo&export=download&confirm=t", ".*", "{own}", only="Sonic Dreams Collection[^/]*/"), {**BEPINEX5["x86"], "to": "{own}"}, get("KitLemonfoot/ArchipelagoSDC", r"SDC_Patches_[\w.-]*\.zip", "{own}"), program="SonicDreamsCollection.exe")
alone("Archipelaballs", get("=https://github.com/StellatedCUBE/Archipelaballs/archive/HEAD.zip", ".*", "{own}", only="[^/]*/www/"), program="", open=[["web", "{own}/index.html"]])
alone("Simon Tatham's Portable Puzzle Collection", get("ishanpm/ap-sgtpuzzles-web", ALL_ZIPS, "{own}", only=r"(?:dist/)?"), program="", open=[["web", "{own}/index.html"]])
alone("Friday Night Funkin'", get("Z11Coding/Mixtape-Engine-Rework", r"(?i).*win.*\.(?:zip|7z)", "{own}"), program="Mixtape*.exe", once="In the main menu, choose Archipelago, then the new menu.", **ONLY_WINDOWS)
add("OpenRCT2", steam=285330, get=[get("OpenRCT2/OpenRCT2", r"(?i)OpenRCT2-[\w.-]*windows-portable-x64\.zip", "{own}"), get("Crazycolbster/rollercoaster-tycoon-randomizer", r"rctrando\.js", "{own}/user/plugin")], open=[["{own}/openrct2.exe", "--user-data-path={own}/user", "--rct2-data-path={game}"]],
    write=[{"to": "{own}/user/config.ini", "text": '[general]\ngame_path = "{game}"\n'}], once="Pick a scenario from your settings. In the window that opens in the game, press Archipelago.", **ONLY_WINDOWS)
add("Candy Box 2", open=[["https://candybox2-ap.vicr123.com/latest?hostport={address}&name={name}"]], client=None)
STALKER = "{game}/Stalker2/Binaries/Win64/ue4ss"
mod("S.T.A.L.K.E.R 2 Heart of Chornobyl", get("UE4SS-RE/RE-UE4SS", UE4SS, "{game}/Stalker2/Binaries/Win64"), get("UE4SS-RE/RE-UE4SS", r"zCustomGameConfigs\.zip", STALKER, only="(?:.*/)?Stalker2/steam/"),
    get("Hitmanty/S.T.A.L.K.E.R-2-Archipelago", r"STALKER2\.Archipelago\.Package\.zip", "{own}", only="(?:.*/)?Client/"),
    get("Hitmanty/S.T.A.L.K.E.R-2-Archipelago", r"STALKER2\.Archipelago\.Package\.zip", STALKER + "/Mods/STALKER2_AP_Bridge", only="(?:.*/)?STALKER2_AP_Bridge/"),
    write=[{"to": STALKER + "/Mods/STALKER2_AP_Bridge/enabled.txt", "text": ""}, {"to": "{own}/play.py", "text": """import sys
folder, events, address, name = sys.argv[1:]
sys.path.insert(0, folder)
from STALKER2_Archipelago_Client import ClientApp
app = ClientApp()
app.server_var.set(address)
app.slot_var.set(name)
app.events_var.set(events)
app.root.after(500, app._connect)
app.run()
"""}], steam=1643320, open=[["steam"], ["{python}", "{own}/play.py", "{own}", "{game}/Stalker2/Binaries/Win64/ap_events.jsonl", "{address}", "{name}"]], **ONLY_WINDOWS)

# GameCube and Wii games whose disc has to be prepared before Dolphin opens it. A shared game's own version is only made once.
DOLPHIN = "Dolphin.Core."
MADE = {"to": "{own}/made/about.txt", "text": "The player's own version of the game goes here."}


def disc(name, version, *gets, **more):
    console("dolphin", None, name, version, **{"get": list(gets), **more})


disc("Mario Golf: Toadstool Tour", "USA", get("JackalopeSJ/MGTT-Archipelago", r"(?i)MGTT-(Archipelago-)?[\w.-]*(Patch|Bundle)[\w.-]*\.zip", "{own}", only="(?:.*/)?"),
     first=[["unless", "{own}/game.iso", "{python}", "{own}/mgtt_patch.py", "apply", "{file}", "{own}/*.mgttpatch", "{own}/game.iso"]], open=[["emulator", "{own}/game.iso"]])
disc("Mario Super Sluggers", "USA", get("=https://github.com/MarioManTAW/mss-ap-patcher/archive/HEAD.zip", ".*", "{own}", only="[^/]*/"),
     first=[["unless", "{own}/game.wbfs", "{own}/bin/wit{exe}", "extract", "{file}", "-D", "{own}/tmp", "-o", "--psel", "DATA"], ["unless", "{own}/game.wbfs", "{python}", "{own}/patcher.py", "{patch}"],
            ["unless", "{own}/game.wbfs", "{own}/bin/wit{exe}", "copy", "{own}/tmp", "-o", "{own}/game.wbfs"]], open=[["emulator", "{own}/game.wbfs"]])
disc("The Legend of Zelda: Four Swords Adventure", "USA", get("", "{file}", "{own}=game.iso"), get("Drogebot/ZeldaFSA-APPatcher", r"FSAAPPatcher[\w.-]*\.zip", "{own}", only="(?:.*/)?"), dotnet="10.0",
     first=[["unless", "{own}/game_modified.iso", "{own}/FSAAPPatcher.exe", "<", "{own}/game.iso"]], open=[["emulator", "{own}/game_modified.iso"]])
disc("Super Mario Sunshine Arcade 2", "Super Mario Sunshine, USA, as an .iso", get("", "{file}", "{own}=game.iso"), get("https://gamebanana.com/mods/563498", ".*", "{own}=game.iso", changes=True, only=r".*\.(?:xdelta3?|vcdiff|bps)"),
     get("Jorbori/SMSA2AP", r"GMSE21\.ini", "{emulator}/GameSettings"), settings=[DOLPHIN + "EnableCheats=True"], open=[["emulator", "{own}/game.iso"]])
disc("Star Fox Adventures", "USA, version 1.0, as an .iso", get("", "{file}", "{own}=game.iso"), get("RenaKunisaki/StarFoxAdventures", r"sfa-amethyst-[\w.-]*\.xdelta", "{own}=game.iso", changes=True), settings=[DOLPHIN + "CPUThread=False"],
     open=[["emulator", "{own}/game.iso"]])
disc("LEGO Star Wars III (Wii)", "USA, version 1.1", once="Start a new game. When you see the sign that says not to close the game, wait until the window that opens here says it has loaded, connect, and press A.", type_in=True)
disc("Pikmin 1", "Europe, as an .iso", setting="pikmin_options.iso_file", open=[], then=[["emulator", "{made}*.iso"]])
disc("Scooby-Doo! Night of 100 Frights", "USA, the first version, as an .iso", get("", "{file}", "{ap}=Scooby-Doo! Night of 100 Frights.iso"), md5="6f078c687c81e26b8e81127ba4b747ba", open=[], then=[["emulator", "{made}.gcm"]])
disc("New Super Mario Bros Wii", "as an .iso or .wbfs", setting="nsmbw_settings.game_file_path", open=[])
RECIPES["New Super Mario Bros Wii"]["settings"] = {
    "nsmbw_settings.dolphin_riivolution_folder": "{emulator}/Load/Riivolution", "nsmbw_settings.auto_start_riivolution": "true", "windows nsmbw_settings.dolphin_folder": "{programs}",
    "linux nsmbw_settings.dolphin_exe": "{program}", "linux nsmbw_settings.dolphin_tool": "{programs}/dolphin-tool"}
RECIPES["New Super Mario Bros Wii"]["write"] = [{"to": "{emulator}/Load/Riivolution/about.txt", "text": "Mods for Wii games go here."}]
BRAWL = "Super Smash Bros. Brawl - The Subspace Emissary"
disc(BRAWL, "USA, as an .iso", get("=https://www.dropbox.com/s/9288lgppfw39fs3/Minus%20Launcher.elf?dl=1", ".*", "{own}=Launcher.elf"), setting="sse_settings.brawl_iso", say=["/create_sd"], open=[],
     settings=[DOLPHIN + s for s in ("WiiSDCard=True", "WiiSDCardAllowWrites=True", "WiiSDCardEnableFolderSync=True", "DefaultISO={file}")] + ["Dolphin.General.WiiSDCardSyncFolder={beside}/sd_card", "Dolphin.General.WiiSDCardPath={own}/sd.raw"],
     then=[["after", "{beside}/sd_card/private/wii/app/RSBE/pf/menu2/sc_title.pac", "emulator", "{own}/Launcher.elf"]])
RECIPES[BRAWL]["settings"] = {"windows sse_settings.dolphin_tool": "{programs}/DolphinTool.exe", "linux sse_settings.dolphin_tool": "{programs}/dolphin-tool"}
# These randomizers only have a window. It opens with everything filled in.
PRESS = "A window opens with everything filled in. Press Randomize, wait until it says that it's done, and close it. Then the game opens."
disc("The Legend of Zelda: The Wind Waker", "USA, as an .iso", get("tanjo3/wwrando", r"(?i)wwrando[-_]ap[\w.-]*-windows\.zip", "{own}", linux=r"(?i)wwrando[-_]ap[\w.-]*-linux\.zip", only=r"(?:(?:The Wind Waker|wwrando)[^/]*/)?"),
     write=[MADE, {"to": "{own}/settings.txt", "text": "clean_iso_path: '{file}'\noutput_folder: '{own}/made'\nplando_file: '{patch}'\n"}],
     first=[["unless", "{own}/made/*.iso", "{own}/The Wind Waker Archipelago Randomizer{exe}"]], open=[["emulator", "{own}/made/*.iso"]], once=PRESS)
disc("The Legend of Zelda: Skyward Sword", "USA, version 1.00, as an .iso", get("Battlecats59/SS_APWorld", r"SS_APPatcher[\w.-]*\.zip", "{own}", only="(?:.*/)?"),
     write=[MADE], first=[["unless", "{own}/made/*.iso", "{own}/sspatcher.exe", "--apssr", "{patch}", "--output-folder", "{own}/made"]], open=[["emulator", "{own}/made/*.iso"]], once="A window opens and asks for your copy of the game. Show it, press Randomize, wait until it says that it's done, and close it. Then the game opens.")

# Its program only comes with a whole copy of Archipelago. It opens the game itself.
SETTLERS = "{game}/extra2/shr/maps/user"
add("The Settlers: Heritage of Kings", program="bin/settlershok.exe", get=[
        get("=https://github.com/ZorkManu/ArchipelagoSettlersHeritageOfKingsLauncherInstallation/archive/HEAD.zip", ".*", "{own}/program", only="[^/]*/"),
        get("=https://github.com/ZorkManu/ArchipelagoS5Mappack/archive/HEAD.zip", ".*", SETTLERS, only="[^/]*/"),
        get("=https://github.com/mcb5637/s5CommunityLib/archive/5761a4634eaf36c5d6689b4830e14baf2e217d43.zip", ".*", SETTLERS + "/EMS/tools/s5CommunityLib", only="[^/]*/")],
    write=[{"to": "{own}/set.py", "text": """import json, os, sys
game, folder = sys.argv[1:]
for part in ("", "lib"):  # it looks next to itself, and it isn't clear where that is once it's packed
    with open(os.path.join(folder, part, "settlers_config.json"), "w", encoding="utf-8") as file:
        json.dump({"game_path": game, "gdb_path": None}, file)
"""}], first=[["{python}", "{own}/set.py", "{game}", "{own}/program"]], client=None,
    open=[["{own}/program/ArchipelagoSettlersHeritageOfKingsClient.exe", "--connect", "{name}@{address}"]],
    once="This needs the Gold Edition with the Legends expansion. The Steam version has to be turned into it first, with a program called S5Updater. "
         "Before your first game, open Legends yourself and start the map called __archipelago_init once. After that, press a mission in the window that opens.", **ONLY_WINDOWS)

# This one has a window of its own and keeps what the player told it, so we only fill in our part of that.
steam("Path of Exile", steam=238960, client=None, type_in=False, get=[get("stubobis1/Path-of-Exile-Archipelago-Client", r"(?i)PoE.Archipelago.Client[. -]v?\d[\w.-]*\.exe", "{own}=Client.exe")],
      write=[{"to": "{own}/set.py", "text": """import json, os, sys
file, *words = sys.argv[1:]
known = json.load(open(file, encoding="utf-8")) if os.path.isfile(file) else {}
known.update(zip(("clientTxtPath", "poeDocPath", "slotName", "serverAddress"), words))
os.makedirs(os.path.dirname(file), exist_ok=True)
json.dump(known, open(file, "w", encoding="utf-8"))
"""}], first=[["{python}", "{own}/set.py", "{roaming}/poe-archipelago-client/settings-default.json", "{game}/logs/Client.txt", "{documents}/My Games/Path of Exile", "{name}", "{address}"]],
      open=[["{own}/Client.exe"], ["steam"]], once="Make a new character for this. The window that opens asks you to log in with your Path of Exile account, and then which character is yours.", **ONLY_WINDOWS)

# Nintendo 3DS
console("azahar", None, "Metroid: Samus Returns", "USA or Europe, decrypted", setting="msr_options.rom_file", open=[])
RECIPES["Metroid: Samus Returns"]["settings"] = {"msr_options.emulator_settings.user_path": "{emulator}", "msr_options.emulator_settings.rom_start": "azahar"}
console("azahar", None, "The Legend of Zelda: A Link Between Worlds", "USA, decrypted", setting="albw_settings.rom_file", open=[],
        then=[["after", "{made}.zip", "{python}", "-m", "zipfile", "-e", "{made}.zip", "{emulator}/load/mods"], ["emulator", "{file}"]])

console("azahar", None, "Mario & Luigi: Dream Team", "USA or Europe, decrypted", get=[get("=https://github.com/MnL-Modding/Piillomizer/archive/refs/heads/main.zip", ".*", "{own}/source", only="[^/]*/")],
        write=[{"to": "{own}/make.py", "text": open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/dreamteam.py")).read()}], first=[["{python}", "{own}/make.py", "{own}", "{file}", "{patch}", "{emulator}/load/mods"]],
        once="The first time, it takes a few minutes before the game opens.")

# Wii U
console("cemu", None, "Xenoblade Chronicles X", "with its update in it, as a .wua", open=[], get=[get("cemu-project/cemu_graphic_packs", r"graphicPacks\d+\.zip", "{emulator}/graphicPacks/downloadedGraphicPacks/XenobladeChroniclesX", only="(?:[^/]*/)*?XenobladeChroniclesX/")],
        once="Without a gamepad, the arrow keys, WASD and TFGH move you, and L and K are A and B. In Cemu, Options and then Input settings has the rest.")
RECIPES["Xenoblade Chronicles X"]["settings"] = {"xenobladex_options.executable": "{program}", "xenobladex_options.cemu_mods": "{emulator}/graphicPacks/downloadedGraphicPacks/XenobladeChroniclesX/Mods"}
console("cemu", None, "The Legend of Zelda: Wind Waker HD", "USA: the file cking.rpx in its folder called code", get=[get("Teotia444/twwhd-apworld", r"wwhd_rando_AP-[\w.-]*_windows\.zip", "{own}", only=r"(?:wwhd_rando[^/]*/)?")], windows_only=True,
        write=[MADE, {"to": "{own}/config.yaml", "text": "program_version: Frapelago\nfile_version: Frapelago\n"}, {"to": "{own}/preferences.yaml", "text": "gameBaseDir: '{above}'\noutputDir: '{own}/made'\nplandomizerFile: '{patch}'\n"}],
        first=[["unless", "{own}/made/code/*.rpx", "{own}/wwhd_rando.exe"]], open=[["emulator", "{own}/made/code/cking.rpx"]], say=["/cemu"], once=PRESS)

# RetroArch
console("retroarch", None, "Zillion", "USA and Europe", setting="zillion_options.rom_file", settings=["core=genesis_plus_gx"], say=["/sms"], open=[], then=[["emulator", "{made}.sms"]])
console("retroarch", None, "Gauntlet Legends", "USA, as a .z64", setting="gl_options.rom_file", md5="9cb963e8b71f18568f78ec1af120362e", settings=["core=mupen64plus_next"], open=[],
        write=[{"to": "{emulator}/" + name, "text": ""} for name in ("retroarch.exe", "cores/mupen64plus_next_libretro.dll")])  # it only looks whether they're there
RECIPES["Gauntlet Legends"]["settings"] = {"gl_options.retroarch_path": "{emulator}"}

mod("shapez", get("BlastSlimey/shapezipelago", r"(?i)shapezipelago@[\w.-]*\.js", "{roaming}/shapez.io/mods"))
# The Jak games on PC take everything out of the player's disc once.
for name, number, repo in (("Jak and Daxter: The Precursor Legacy", "1", "ArchipelaGOAL/ArchipelaGOAL"), ("Jak II", "2", "narramoment/ArchipelaGOAL-II"), ("Jak 3", "3", "Blake645/ArchipelaGOAL-3")):
    group = {"1": "jakanddaxter_options", "2": "jakii_options", "3": "jak3_options"}[number]
    add(name, files=[{"setting": f"frapelago.jak{number}", "title": f"{name.split(':')[0]} (PlayStation 2, as an .iso)"}],
        get=[get(repo, r"(?i)windows-[\w.-]*\.zip", "{own}", linux=r"(?i)linux-[\w.-]*\.tar\.gz")], first=[["unless", f"{{own}}/data/out/jak{number}/iso/GAME.CGO", "{own}/extractor{exe}", "{file}", "-g", f"jak{number}", "-e", "-d", "-c"]],
        settings={f"{group}.root_directory": "{own_slashed}", f"{group}.auto_detect_root_directory": "false"}, open=[], once="The first time, taking everything out of your disc can take half an hour. A black window shows how far it is.")

# Kingdom Hearts. Players normally need the OpenKH Mods Manager for these. Its loader and our own `changer` do the same.
DEPENDENCIES = "avcodec-vgmstream-59|avformat-vgmstream-59|avutil-vgmstream-57|bass|bass_vgmstream|libatrac9|libcelt-0061|libcelt-0110|libg719_decode|libmpg123-0|libspeex-1|libvorbis|swresample-vgmstream-4"
KH_GAMES = {"kh1": "FINAL MIX", "kh2": "II FINAL MIX", "bbs": "Birth by Sleep FINAL MIX", "Recom": "Re_Chain of Memories", "kh3d": "Dream Drop Distance"}
KH1_MAKER = """import csv, pathlib, shutil, sys
here = pathlib.Path(__file__).parent
if sys.argv[1] == "names":
    names = {line["File"] for file in (here / "Documentation").glob("KH1FM Documentation*") for line in csv.DictReader(file.open(newline="")) if line.get("File")}
    pathlib.Path(sys.argv[2]).write_text("\\n".join(sorted(names)))
else:
    from write_mod import write_mod
    shutil.rmtree(here / "Output", ignore_errors=True)
    (here / "Output").mkdir()
    write_mod(sys.argv[2], sys.argv[3])
    shutil.move(next((here / "Output").glob("*.zip")), sys.argv[4])
"""


def kingdom_hearts(name, game, app, *mods, get_more=(), write=(), first=(), seed=()):
    own = [get(f"=https://github.com/{mod}/archive/HEAD.zip", ".*", "{own}/from/" + mod.split("/")[1]) for mod in mods]
    collection = "HD 2.8 Final Chapter Prologue" if game == "kh3d" else "HD 1.5+2.5 ReMIX"
    steam(name, steam=app, get=[
        get("OpenKH/OpenKh", r"openkh\.zip", "{game}=DBGHELP.dll", only=r"(?:.*/)?OpenKH\.Panacea\.dll$"),
        get("OpenKH/OpenKh", r"openkh\.zip", "{game}/dependencies", only=rf"(?:.*/)?(?:{DEPENDENCIES})\.dll$"),
        get("Sirius902/LuaBackend", r"DBGHELP\.zip", "{game}=LuaBackend.dll", only=r"(?:.*/)?DBGHELP\.dll$"), *own, *get_more],
        write=[{"to": "{game}/steam_appid.txt", "text": str(app)},
               {"to": "{game}/panacea_settings.txt", "text": "mod_path={own}/mods\nshow_console=False\n"},
               {"to": "{game}/LuaBackend.toml", "text": f"[{game.lower()}]\nscripts = [{{ path = '{{own}}/mods/{game}/scripts', relative = false }}]\nexe = \"KINGDOM HEARTS {KH_GAMES[game]}.exe\"\ngame_docs = \"My Games/KINGDOM HEARTS {collection}\"\n"}, *write],
        first=[*first, ["changer", "openkh", game, "{game}", "{own}/mods", *["{own}/from/" + mod.split("/")[1] for mod in mods], *seed]],
        open=[[f"{{game}}/KINGDOM HEARTS {KH_GAMES[game]}.exe"]],
        once="Before the first time, open the game from Steam once, and save in it. Then press Play here.", **ONLY_WINDOWS)


kingdom_hearts("Kingdom Hearts: RE Chain of Memories", "Recom", 2552430, "gaithern/KH-RECOM-AP-LUA")
kingdom_hearts("Kingdom Hearts: Birth by Sleep Final Mix", "bbs", 2552430, "gaithern/KH-BBS-AP-LUA", seed=["{patch}"])
kingdom_hearts("Kingdom Hearts Dream Drop Distance", "kh3d", 2552440, "LuxMake/KHDDD-AP")
kingdom_hearts("Kingdom Hearts 2", "kh2", 2552430, "KH2FM-Mods-Num/GoA-ROM-Edition", "TopazTK/KH2-ArchipelagoEnablers", "JaredWeakStrike/APCompanion", seed=["{patch}"])
kingdom_hearts("Kingdom Hearts", "kh1", 2552430, "gaithern/kh1-lua-library", seed=["{made}-seed.zip"],
               get_more=[get("=https://github.com/gaithern/KH1FM-RANDOMIZER/archive/HEAD.zip", ".*", "{own}/randomizer", only="[^/]*/")],
               write=[{"to": "{own}/randomizer/frapelago.py", "text": KH1_MAKER}],
               first=[["unless", "{own}/data/btltbl.bin", "{python}", "{own}/randomizer/frapelago.py", "names", "{own}/names.txt"],
                      ["unless", "{own}/data/btltbl.bin", "changer", "openkh-files", "kh1", "{game}", "{own}/data", "@{own}/names.txt"],
                      ["unless", "{made}-seed.zip", "{python}", "{own}/randomizer/frapelago.py", "make", "{patch}", "{own}/data", "{made}-seed.zip"]])

ps1("Digimon World 1", "USA", get=[get("ArsonAssassin/DWAP", r"DWAP\.zip", "{own}")], write=CONNECTION, open=[["emulator", "{file}"], ["{own}/DWAP.Desktop.exe"]])
ps2("Dark Cloud 2", "USA", get=[get("ArsonAssassin/DC2AP", r"DC2AP\.zip", "{own}")], write=CONNECTION, open=[["emulator", "{file}"], ["{own}/DC2AP.Desktop.exe"]], client=None, windows_only=True, type_in=True)
add("Kingdom Hearts 358/2 Days", files=[{"setting": "frapelago.days", "title": "Kingdom Hearts 358/2 Days (USA)"}], get=[get("LanaHIki/KHMelonMixAP", r"(?i)MelonMixAp[\w.-]*\.zip", "{own}")], open=[["{own}/MelonMix.exe", "{file}"]], **ONLY_WINDOWS)
console("retroarch", None, "Landstalker - The Treasures of King Nole", "USA", settings=["core=genesis_plus_gx"], client=None, type_in=False, windows_only=True,
        get=[get("Dinopony/randstalker-archipelago", r"randstalker_archipelago_[\w.-]*_win64\.zip", "{own}", only="(?:randstalker[^/]*/)?")],
        write=[{"to": "{own}/client_settings.json", "text": '{"host": "{address}", "slot_name": "{name}", "input_rom_path": "{file}", "output_rom_path": "{own}/seeds/"}'}, {"to": "{own}/seeds/.keep", "text": ""}],
        open=[["{own}/randstalker_archipelago.exe"], ["after", "{own}/seeds/*.md", "emulator", "{own}/seeds/*.md"]],
        once="In Landstalker's own window, press Connect and then Build ROM. The game opens when it's done. Then press Connect to emulator there.")

# Web pages that take a script from their players. We show the page with it.
add("Cookie Clicker", client=None, type_in=True, get=[get("Charlignon/AP_CookieClicker", r"APModCookieClicker\.user\.js", "{own}")],
    open=[["page", "https://orteil.dashnet.org/cookieclicker/", "{own}/APModCookieClicker.user.js", "host={host}", "port={port}", "name={name}"]], once="In the box at the side of the page, press Connect.")
add("Idle Loops", client=None, type_in=True, get=[get("=https://raw.githubusercontent.com/IHaveNoFunnyName/IdleLoopsAP/HEAD/idle-loops-ap.user.js", ".*", "{own}")],
    open=[["page", "https://dmchurch.github.io/omsi-loops/", "{own}/idle-loops-ap.user.js", "APhost={host}", "APport={port}", "APslotName={name}"]], once="At the top right of the page, press Connect.")
add("Johnny Upgrade", client=None, type_in=True, get=[get("barretg/johnny-upgrade-ap", r"johnny-upgrade-ap\.user\.js", "{own}")],
    open=[["page", "https://www.coolmathgames.com/0-johnny-upgrade/play", "{own}/johnny-upgrade-ap.user.js", "#ap-ju-server={address}", "#ap-ju-slot={name}"]], once="In the box on the page, press Connect.")
add("Stick Ranger", client=None, type_in=True, get=[get("Kryen112/AP_Stick_Ranger", r"stick-ranger-archipelago\.user\.js", "{own}")],
    open=[["page", "https://dan-ball.jp/en/javagame/ranger/", "{own}/stick-ranger-archipelago.user.js"]])
add("Nonograhmm", open=[["https://nonograhmm.netlify.app/"]], client=None, type_in=True)

MINIT = "{own}/workspace/Minit Vanilla Copy"
steam("Minit", steam=609490, get=[get("qwint/UFO-50-MOD-LOADER", r"minit_modloader_win\.zip", "{own}/loader"), get("=https://github.com/qwint/archipelago_minit_mod/archive/HEAD.zip", ".*", "{own}/archipelago", only="[^/]*/"),
                                  get("", "{game}", "{own}/workspace=Minit Vanilla Copy")],
      write=[{"to": "{own}/workspace/settings.json", "text": '{"GamePath": "{game}", "FirstTimeRun": false, "CopiedVanillaVersion": "1", "CheckForUpdatesAutomatically": false}'}],
      first=[["unless", "{own}/workspace/Minit Modded Copy/data.win", "{own}/loader/minit Mod Loader.exe", "--headless", "--mod", "{own}/archipelago", "--game-path", "{game}", "--ignore-warnings"]],
      open=[["{own}/workspace/Minit Modded Copy/minit.exe"]], **ONLY_WINDOWS)
YOHANE = "{game}/.mods"
mod("YOHANE THE PARHELION -BLAZE in the DEEPBLUE-", get("SilicDev/YohaneBIDModLoader", r"YohaneBIDModLoader_release\.dll", "{game}=dinput8.dll"), get("SilicDev/YohaneAPMod", r"YohaneAPMod\.zip", YOHANE + "/YohaneAPMod"),
    get("SilicDev/YohaneAPMod", r"YohaneAPMod\.zip", "{game}", only=r"(?:.*/)?APCpp\.dll$"), steam=2404370, client=None, type_in=False,
    write=[{"to": YOHANE + "/.modloader/config.ini", "text": "[DEBUG]\nconsole=False\nlog=True\ncrash=True\n\n[Profile]\nactive_mods=YohaneAPMod\n"},
           {"to": YOHANE + "/YohaneAPMod/config.ini", "text": "[AP Config]\nip={address}\nplayer_name={name}\npsswd=\n"}, {"to": "{game}/steam_appid.txt", "text": "2404370"}])
add("Gato Roboto B-Side", steam=916730, say=["/auto_patch {game}"], keep=["{game}/data.win"], open=[], then=[["steam"]], windows_only=False, once="Remove the save you have before you start a new shared game.")
steam("System Shock 2", steam=866570, get=[get("https://codeberg.org/api/v1/repos/Partatio/SS2-Apworld", r"Archipelago\.kpf", "{game}/mods", packed=True)], settings={"ss2_options.ss2_path": "{user}/Saved Games/Nightdive Studios/System Shock 2 Remastered"},
      once="Play the 25th Anniversary Remaster once before this. In it, press New Game, then Mods, and choose Archipelago.")
SIMS = "{documents}/Electronic Arts/The Sims 4"
steam("The Sims 4", steam=1222670, get=[get("Simsipelago/Sims4ArchipelagoMod", r"s4ap\.zip", SIMS + "/Mods"), get("DeviantGameMods/Sims4CommunityLibrary", r"sims4communitylib\.v[\d.]*\.zip", SIMS + "/Mods"), get("", "{file}", SIMS + "/Mods")], files=[theirs("the mod Lot 51 Core Library", "https://lot51.cc/mods/core-library", r"[^/]*lot51[^/]*\.ts4script|[^/]*core[^/]*\.ts4script")],
      settings={"sims4_options.mods_folder": SIMS + "/Mods"}, change=[{"to": SIMS + "/Options.ini", "find": r"scriptmodsenabled\s*=\s*0", "with": "scriptmodsenabled = 1"}, {"to": SIMS + "/Options.ini", "find": r"modsdisabled\s*=\s*1", "with": "modsdisabled = 0"}])
add("Five Nights at Freddy's Pentalogy", steam=319510, get=[get("EmpressMango/Archipelago-FNaFP", r"FNaF-Pentalogy-Launcher\.exe", "{ap}/FNaF Pentalogy")],
    settings={"fnafp_options.steam_path": "{game}/..", "fnafp_options.pentalogy_save_path": "{roaming}/MMFApplications"}, say=["first:/auto_patch"], open=[], write=[{"to": "{roaming}/MMFApplications/.frapelago", "text": ""}],
    once="This uses each of the first five games that you have in Steam. Start the ones you have once before this.", **ONLY_WINDOWS)
add("LEGO Rock Raiders/Manic Miners", program="ManicMiners.exe", settings={"manicminers.world_options.manic_miners_level_dir": "{documents}/ManicMiners/Levels", "manicminers.world_options.manic_miners_install_dir": "{game}"}, open=[["{game}/ManicMiners.exe"]],
    once="Play a level without this first. Then choose the profile called Archipelago. What you unlock is under Community Levels.", **ONLY_WINDOWS)
steam("Anno 1800", steam=916440, patch=get("", "", "{game}/mods"), settings={"a1800_options.a1800_mods_folder_path": "{game}/mods"}, once="The first time, the game asks whether it may use mods. Say yes. Then start a new free play game with the same extras as in your settings.", **ONLY_WINDOWS)
steam("Trackmania", steam=2225070, once="First install Openplanet from openplanet.dev. In the game, press F3, open the Plugin Manager and install Archipelago Plugin. It is under Scripts from then on.", **ONLY_WINDOWS)
steam("Crypt of the NecroDancer", steam=247080, change=[{"to": "{game}/Necrodancer64/config.json", "find": r'("scriptWhitelist"\s*:\s*\[[^\]]*")', "with": '$1,"system.file.Storage","system.network.Client"'}],
      once="In the game, press Escape, then Customize and Mods, and get Archipelago Redux. Then step on the trap called Archipelago in the lobby and choose Connect.")
add("osu!", program="osu!.exe", open=[["{game}/osu!.exe"]], say=["/load_keys"], once="On osu.ppy.sh, in your account's settings, make a new application under OAuth. In the window next to the game, type /set_client_id, /set_client_secret and /set_player_id, each with what the page says, and then /save_keys.", **ONLY_WINDOWS)
steam("MONOMOON", steam=3285880, client=None, type_in=True)
steam("Fakutori", steam=1459800, client=None, type_in=True)
add("Prisma Road", program="", open=[["{game}/Prisma*.exe"]], client=None, type_in=True, once="Get version 1.0.6 or newer, which has a mode for Archipelago.", **ONLY_WINDOWS)

YAKUZA_MAKER = """import os, pathlib, shutil, sys
here = pathlib.Path(__file__).parent
os.chdir(here)
sys.path[:0] = [str(here), str(here / "Scripts")]
for old in [*(here / "AP_PATCH").glob("*.zip"), here / "Gaiden_Rando.zip"]:
    old.unlink(missing_ok=True)
shutil.copy(sys.argv[1], here / "AP_PATCH" / "patch.zip")
import Scripts.archipelago_item_creation, Scripts.replace_items, Scripts.convert
for step in (Scripts.archipelago_item_creation, Scripts.replace_items, Scripts.convert):
    step.main()
shutil.rmtree(sys.argv[2], ignore_errors=True)
shutil.unpack_archive(here / "Gaiden_Rando.zip", sys.argv[2])
"""
GAIDEN = "{game}/runtime/media"
steam("Yakuza | Like a Dragon Gaiden: The Man Who Erased His Name", steam=2375550, get=[get("SRMM-Studio/ShinRyuModManager", r"ShinRyuModManager-Windows-[\d.]*\.zip", GAIDEN),
      get("=https://github.com/zorasknight/YakLaDGaiRando/archive/HEAD.zip", ".*", "{own}/randomizer", only="[^/]*/")], write=[{"to": "{own}/randomizer/frapelago.py", "text": YAKUZA_MAKER}],
      first=[["{python}", "{own}/randomizer/frapelago.py", "{patch}", GAIDEN + "/mods"], [GAIDEN + "/ShinRyuModManager.exe", "--silent"]], open=[["steam"]], **ONLY_WINDOWS)
LUCAS = "{own}/launcher"
steam("The Simpsons: Hit & Run", steam=4231510, dotnet="10.0-x86", get=[get("=https://modbakery.donutteam.com/project-branch-version-files/download/6/46/529/580", ".*", LUCAS), get("nmize1/AP-SHARRandomizer", r"SHARAP\.lmlm", LUCAS + "/Mods", packed=True),
      get("nmize1/AP-SHARRandomizer", r"SHARRandomizer\.zip", "{own}/client")], open=[], settings={"simpsonshitnrun.world_options.sharrandomizer": "{own}/client/SHARRandomizerFrontend.exe", "simpsonshitnrun.world_options.lucas_launcher": LUCAS + "/Lucas' Simpsons Hit & Run Mod Launcher.exe"},
      once="In Lucas' Mod Launcher, tick Archipelago Randomizer, then press Launch and choose Simpsons.exe in the game's folder.", **ONLY_WINDOWS)
H2 = "{game}/Ship/ReturnOfModding/plugins/"
steam("Hades 2 (Rogue)", steam=1145350, get=[get(THUNDER + "Hell2Modding/Hell2Modding/", r"mod\.zip", "{game}/Ship", only="ReturnOfModdingPack/"),
      *[get(THUNDER + f"{who}/{what}/", r"mod\.zip", f"{H2}{who}-{what}", only="(?:plugins/)?") for who, what in (("LuaENVY", "ENVY"), ("SGG_Modding", "Chalk"), ("SGG_Modding", "ReLoad"), ("SGG_Modding", "SJSON"), ("SGG_Modding", "ModUtil"),
        ("zerp", "NPCRoomRandomizer"), ("zerp", "Extended_NPC_Encounters"), ("zerp", "DreamDiveTweaks"), ("BrittisH39", "Hades2RogueArchipelago"))]], once="Start a new save in the game.", **ONLY_WINDOWS)

# Games whose add-on we had to look for again, or repair.
mod("Kingdom Two Crowns", get("Collop1/KTC-Archipelago", r"KTC-Archipelago-v[\w.-]*\.zip", "{game}", only=r"(?:KTC-Archipelago[^/]*/)?"), steam=701160, once="The first time, the game takes a few minutes to open. Start a new campaign of the kind you chose in your settings, then press F2 to connect.")
steam("Empire Earth", steam=254760, once="If the window next to the game keeps waiting for it, close Frapelago, right-click it and choose Run as administrator. Play The Art of Conquest and start a skirmish alone.", **ONLY_WINDOWS)
MOMODORA = ("Ham5andw1ch/Momodora-RUtM-Archipelago", r"Momodora[\w.-]*\.zip")
steam("Momodora: Reverie Under the Moonlight", steam=428550, get=[get("", "{game}/D3DX9_43.dll", "{game}=MomodoraD3DXOriginal.dll"), get(*MOMODORA, "{game}/MomodoraBridge", only=r"(?:.*/)?MomodoraBridge/"), get(*MOMODORA, "{game}", only=r"(?:.*/)?d3dx9_43\.dll$")])
unity("Lil Gator Game", 1586800, "bepinex5", ("natronium/GatorRando", r"(?i)GatorRando[\w.-]*\.zip"))
unity("Peaks of Yore", 2236070, "bepinex5", "c0der23/PeaksOfArchipelago")
mod("Brutal Orchestra", workshop=[3767731509], steam=1734320, once="In the game, turn on the mod and start the game again. Begin with a new save.")
mod("One Step From Eden", get("Surreptitious1/OSFE-Archipelago-Client-Mod", ALL_ZIPS, "{game}/OSFE_Data/StreamingAssets/Mods/Archipelago", only=r"(?:[^/]*/)?"), steam=960690, once="In the game's list of mods, turn on Archipelago.")
mod("ANTONBLAST", get("https://gamebanana.com/mods/686523", r"(?i).*\.(?:zip|7z|rar)", "{game}"), get("https://gamebanana.com/mods/686523", r"(?i).*\.(?:zip|7z|rar)", "{game}=data.win", only=r"(?:.*/)?[^/]*\.xdelta", changes=True), steam=1887400,
    once="In Steam, right-click the game, press Properties, then Betas, and choose vm_public.")
mod("Into the Breach", get("itb-community/ITB-ModLoader", ALL_ZIPS, "{game}"), get("Ishigh1/ITB-randomizer-for-AP", r"(?i).*randomizer.*\.zip", "{game}/mods/randomizer", only=r"(?:.*/)?randomizer/"), steam=590380,
    once="In the game, open Mod Content, then Configure Mods, and turn on the randomizer, modApiExt and memedit. Make a new profile, open the console with the key left of the 1, type makeitso, and start the game again.", **ONLY_WINDOWS)
mod("Rogue Legacy", get("", "{game}/Content", "{own}/app=Content"), get("ThePhar/RogueLegacyRandomizer", r"(?i)Rogue[\w. -]*Legacy[\w. -]*Randomizer[\w. -]*\.exe", "{own}=Setup.exe"), steam=241600,
    first=[["unless", "{own}/app/Rogue Legacy Randomizer.exe", "{own}/Setup.exe", "/SILENT", "/NOICONS", "/SUPPRESSMSGBOXES", "/DIR={own}/app"]], open=[["{own}/app/Rogue Legacy Randomizer.exe"]], once="The first time, Windows asks whether its installer may make changes. Say yes.", **ONLY_WINDOWS)
unity("Tevi", 2230650, "bepinex5", ("BlackSoulKnight/Tevi_Randomizer", r"(?i)tevi[ ._-]?randomizer[\w.-]*\.(?:rar|zip)"))
mod("Made in Abyss BSFD", get("UE4SS-RE/RE-UE4SS", UE4SS, "{game}/MadeInAbyss-BSFD/Binaries/Win64"), get("=https://github.com/OctoberWolf/MadeInAbyssBSFD-AP/raw/HEAD/MadeInAbyssMod.7z", ".*", "{game}/MadeInAbyss-BSFD/Binaries/Win64", only=r"(?:MadeInAbyssMod[^/]*/)?"), steam=1324340,
    open=[["{game}/MadeInAbyss-BSFD/Binaries/Win64/Mods/BSFDArchiMod/AP_BSFDLauncher.exe"]], once="Play the game once without this first. In the window that opens, fill in the address and your name, then start the game from there. The mod is for Deep in Abyss.")
VOTV = "{game}/VotV/Binaries/Win64"
mod("Voices of the Void", get("UE4SS-RE/RE-UE4SS", r"UE4SS_v[\d.]+-\d+-g\w+\.zip", VOTV), get("Nathan-R-Og/Archipelago", r"(?i)votv[\w.-]*\.zip", VOTV + "/ue4ss/Mods"), program="VotV.exe", open=[["{game}/VotV.exe"]],
    once="Start a new story save, pause, press F10, and type connect, the address and your name.", **ONLY_WINDOWS)
steam("Lingo 2", steam=2523310, open=[])
add("Sweet Defeat", program="", open=[["{game}/*weet*efeat*.exe"]], client=None, type_in=True, **ONLY_WINDOWS)
for name, page in {"Clique": "https://clique.pharware.com", "Scrokkpelago": "https://scrokkle.io/ap/", "Tombola": "https://arenes214.itch.io/ap-tombola"}.items():
    add(name, open=[[page]], client=None, type_in=True)
# Its page needs Flash, which browsers no longer have. Ours brings a stand-in for it.
add("Seedling", client=None, type_in=True, write=[{"to": "{own}/flash.user.js", "text": "// ==UserScript==\n// @run-at document-start\n// ==/UserScript==\nconst flash = document.createElement('script'); flash.src = 'https://unpkg.com/@ruffle-rs/ruffle'; (document.head || document.documentElement).append(flash);\n"}],
    open=[["page", "https://madisonsilver.github.io/seedling/", "{own}/flash.user.js"]])

alone("Castlevania: Symphony of the Night (SymphonyRecomp)", get("BlackLabelHQ/SymphonyRecomp", r"SymphonyRecomp-[\w.-]*-windows-x64\.zip", "{own}", linux=r"SymphonyRecomp-[\w.-]*-linux-x64\.(?:zip|tar\.gz)"),
      get("Arcadia64/sotn-recomp-archipelago", r"sotn-archipelago-mod\.zip", "{own}/mods", packed=True), program="sotn{exe}", once="The first time, the game asks for your disc from the USA. Then press F1, open Mods and turn on Archipelago.")
# An original Xbox, which needs three files of the player's before it starts.
XEMU = "[general]\nshow_welcome = false\n\n[sys.files]\nbootrom_path = '{file2}'\nflashrom_path = '{file3}'\nhdd_path = '{file4}'\neeprom_path = '{own}/eeprom.bin'\n"
add("Sneak King", get=[get("xemu-project/xemu", r"xemu-win-(?:x86_64-)?release\.zip", "{own}")], files=[{"setting": "sneak_king_options.rom_file", "title": "Sneak King, as an .iso"}, {"setting": "frapelago.xbox_boot", "title": "your Xbox's MCPX boot ROM"},
    {"setting": "frapelago.xbox_bios", "title": "your Xbox's BIOS"}, {"setting": "frapelago.xbox_disk", "title": "your Xbox's hard disk, as a .qcow2"}], write=[{"to": "{own}/xemu.toml", "text": XEMU}],
    settings={"sneak_king_options.xemu_path": "{own}/xemu.exe"}, open=[], then=[["{own}/xemu.exe", "-config_path", "{own}/xemu.toml", "-dvd_path", "{made}.iso"]], once="This is a game for the first Xbox. It needs three files from an Xbox of your own, which the guide explains.", **ONLY_WINDOWS)
# The page that changes the player's game saves it with their downloads. We take it from there.
FROM_DOWNLOADS = """import os, pathlib, shutil, subprocess, sys, time
patch, ending, made = sys.argv[1:4]
folder = pathlib.Path.home() / "Downloads"
if os.name != "nt":
    try:
        folder = pathlib.Path(subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True).stdout.strip() or folder)
    except OSError:
        pass
folder.mkdir(exist_ok=True)
began = time.time()
if os.path.isfile(patch):
    shutil.copy(patch, folder / ("Frapelago" + os.path.splitext(patch)[1]))
while time.time() - began < 3600:
    for file in folder.glob("*" + ending):
        seen = file.stat()
        if seen.st_mtime > began:
            time.sleep(2)
            if file.stat().st_size == seen.st_size:
                shutil.move(file, made)
                sys.exit()
    time.sleep(1)
sys.exit("Press Play again once the page gave you the game.")
"""
add("Donkey Kong 64", emulator={"kind": "retroarch", "settings": ["core=mupen64plus_next"]}, write=[{"to": "{own}/take.py", "text": FROM_DOWNLOADS}],
    first=[["unless", "{own}/game.z64", "https://dk64randomizer.com/randomizer"], ["unless", "{own}/game.z64", "{python}", "{own}/take.py", "{patch}", ".z64", "{own}/game.z64"]], open=[["emulator", "{own}/game.z64"]],
    once="A page opens. Choose Generate from Patch File, show it your own Donkey Kong 64 from the USA and the file called Frapelago in your downloads, and press Generate Seed. The game opens when the page is done.")

# These patchers only have a window. It takes the player's copy, and this game's patch out of their Downloads folder.
WITH_WINDOW = """import os, pathlib, shutil, subprocess, sys, time
patch, ending, made, program, *beside = sys.argv[1:]
folder = pathlib.Path.home() / "Downloads"
folder.mkdir(exist_ok=True)
began, own = time.time(), pathlib.Path(program).parent
shutil.copy(patch, folder / ("Frapelago" + os.path.splitext(patch)[1]))
subprocess.run([program], cwd=own)
found = [f for place in (folder, own, *(pathlib.Path(b).parent for b in beside)) for f in place.rglob("*" + ending) if f.stat().st_mtime > began]
if not found:
    sys.exit("Press Play again, and close the window only once it says that it's done.")
shutil.move(max(found, key=lambda f: f.stat().st_mtime), made)
"""


def with_window(name, version, get, program, once):
    disc(name, version, get, write=[{"to": "{own}/window.py", "text": WITH_WINDOW}], windows_only=True, once=once + " When it says that it's done, close it. Then the game opens.",
         first=[["unless", "{own}/game.iso", "{python}", "{own}/window.py", "{patch}", ".iso", "{own}/game.iso", "{own}/" + program]], open=[["emulator", "{own}/game.iso"]])


with_window("PokéPark Wii: Pikachu's Adventure", "as an .iso", get("Mekurushi/pokeparkrando", r"pokeparkrando-windows-x86_64\.zip", "{own}", only="(?:.*/)?"), "pokeparkrando.exe",
            "A window opens. Press Use suggested, import your own copy of the game, choose the patch file called Frapelago in your downloads, and press Create patched ISO.")
with_window("Chibi Robo! Plug into Adventure", "USA, as an .iso", get("EverydaySimpleDev/Chibi-Robo-Randomizer", r"(?i)[\w.-]*\.zip", "{own}", only="(?:.*/)?"), "Chibi-Robo Unplugged.exe",
            "A window opens. Press Open ISO and show it your own copy of the game, Browse and choose your downloads folder, Open AP and choose the file called Frapelago in your downloads, and then Randomize.")
disc("Final Fantasy: Crystal Chronicles", "USA, as an .iso", get("=https://github.com/EverydaySimpleDev/Final-Fantasy-Crystal-Chronicles-Randomizer/archive/HEAD.zip", ".*", "{own}", only="[^/]*/"),
     first=[["unless", "{own}/game.iso", "{python}", "-c", "import shutil, sys; shutil.copyfile(*sys.argv[1:])", "{file}", "{own}/new.iso"],
            ["unless", "{own}/game.iso", "{python}", "{own}/randomizer.py", "ap-hybrid", "{own}/new.iso", "--ref", "{file}", "--ffcc", "{patch}"],
            ["unless", "{own}/game.iso", "{python}", "-c", "import os, sys; os.replace(*sys.argv[1:])", "{own}/new.iso", "{own}/game.iso"]], open=[["emulator", "{own}/game.iso"]])
TWILIGHT = "https://github.com/zsrtp/SaveFileHacker/releases/download/1.3/GZ2E01_REL_Loader_v2.gci"
disc("The Legend of Zelda: Twilight Princess", "GameCube version, USA", get("=" + TWILIGHT, ".*", "{own}/saves/gamecube"), write=[{"to": "{own}/take.py", "text": FROM_DOWNLOADS}],
     first=[["unless", "{own}/saves/gamecube/seed.gci", "https://ap.tprandomizer.com/"], ["unless", "{own}/saves/gamecube/seed.gci", "{python}", "{own}/take.py", "{patch}", ".gci", "{own}/saves/gamecube/seed.gci"]],
     once="A page opens. Under AP File Upload, choose the file called Frapelago in your downloads, press Get Download Link, and download. The game opens when that's done. In the game, start the save file called REL Loader first.")
# Its program reads what we answer here instead of asking, and wants a save file to be there already.
MARIO_KART = """import builtins, json, pathlib, runpy, shutil, sys, urllib.parse
ap, own, name, address = sys.argv[1:5]
client = pathlib.Path(own, "MKWii Client")
save = pathlib.Path(own, "saves/wii/title/00010004/524d4350/data/rksys.dat")
if not save.exists():
    save.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(client / "Saves/Empty Save/rksys.dat", save)
settings = {"save_path": str(save), "remind_backup": False, "tracker_auto_launch": True}
(client / "mkwii_ap_config.json").write_text(json.dumps(settings))
builtins.input = lambda *asked: "y"
sys.path[:0] = [str(client), ap]
sys.argv = ["mkwii_client.py", "--connect", f"archipelago://{urllib.parse.quote(name)}:@{address}"]
runpy.run_path(str(client / "mkwii_client.py"), run_name="__main__")
"""
disc("Mario Kart Wii", "Europe", get("=https://github.com/toent/Archipelago-MKWii/archive/HEAD.zip", ".*", "{own}", only="[^/]*/(?:worlds/mkwii/)"), client=None, write=[{"to": "{own}/play.py", "text": MARIO_KART}],
     open=[["{python}", "{own}/play.py", "{ap}", "{own}", "{name}", "{address}"], ["emulator", "{file}"]], once="In the game, use the license at the top left.")
KND = "{own}/KND_Easy_Client/Core_Client_v15"
disc("Codename: Kids Next Door, Operation: VIDEOGAME", "USA, as an .iso", get("themasterzuku-debug/knd_apworld", r"knd_apworld_final\.zip", "{own}"),
     write=[{"to": "{own}/play.py", "text": """import sys
folder, address, name = sys.argv[1:]
sys.path.insert(0, folder)
import knd_easy_client_clean_v15 as client
client.prompt_settings = lambda: {"connect": client.normalize_server_input(address), "player": name}
client.main()
"""}], first=[["unless", "{own}/game.iso", "{python}", "{own}/build_rc6_120_n1_banks.py", "{file}", "--output", "{own}/game.iso", "--yes"]],
     open=[["emulator", "{own}/game.iso"], ["{python}", "{own}/play.py", KND, "{address}", "{name}"]], client=None)

# Its mod is a list of numbers for Dolphin's own cheats.
CHEATS = """import pathlib, sys
own, settings = map(pathlib.Path, sys.argv[1:3])
settings.mkdir(parents=True, exist_ok=True)
for region, code in {"NTSC": "G5SE7D", "PAL": "G5SP7D"}.items():
    lines = "\\n".join(line for line in next(own.glob(region + "*")).read_text("utf-8-sig").splitlines() if line.strip())
    (settings / (code + ".ini")).write_text("[ActionReplay]\\n$Archipelago\\n" + lines + "\\n[ActionReplay_Enabled]\\n$Archipelago\\n")
"""
disc("Spyro: A Hero's Tail", "GameCube version, USA or Europe", get("PhoenixAki/PhoenixAP", r"NTSC_AR_Code[\w.-]*\.txt", "{own}"), get("PhoenixAki/PhoenixAP", r"PAL_AR_Code[\w.-]*\.txt", "{own}"),
     write=[{"to": "{own}/cheats.py", "text": CHEATS}], first=[["{python}", "{own}/cheats.py", "{own}", "{emulator}/GameSettings"]], settings=[DOLPHIN + "EnableCheats=True"], type_in=True,
     once="Wait until you're at the game's main menu, and only then connect in the window that opens here.")
ps2("Transformers (2004)", "USA, as an .iso", get=[get("=http://darlingeclipseprogramming.com/Exodus/ArchiExodus.7z", ".*", "{own}/exodus", only="(?:[^/]*/)?")], windows_only=True, write=[{"to": "{own}/window.py", "text": WITH_WINDOW}],
    first=[["unless", "{own}/game.iso", "{python}", "{own}/window.py", "{patch}", "_Randomizer.iso", "{own}/game.iso", "{own}/exodus/Exodus.exe", "{file}"]], open=[["emulator", "{own}/game.iso"]],
    once="The first time, a program called Exodus opens. Under Build, choose Unpack ISO, show it your copy of the game and an empty folder. Then, in its Randomizer tab, tick Import Placements and Automatically Build, choose that folder, another empty folder, the file called Frapelago in your downloads and your copy of the game, and press Randomize. When it's done, close it. Then the game opens.")

mod("Nova Lands", melon("0.7.3"), get("Foxolotl713/NovaLandsMods", r"NovaLandsArchipelago\.dll", "{game}/Mods"), get("Foxolotl713/NovaLandsMods", r"Archipelago\.MultiClient\.Net\.dll", "{game}/UserLibs"), steam=1501610)
HAMMER = ("Parcosmic/HammerwatchAPMod", r"(?i)[\w.-]*\.zip", "{game}")
mod("Hammerwatch", get(*HAMMER, only="(?:Hammerwatch[^/]*/)?"), get(*HAMMER, only="(?:Hammerwatch[^/]*/)?libraries/"), steam=239070, keep=["{game}/SDL2-CS.dll"], first=[["changer", "hammerwatch", "{game}"]],
    once="In the game, choose Archipelago in the main menu.", **ONLY_WINDOWS)


def persona(*parts):
    """The mods that this one needs, and that need each other."""
    return [get(repo, file + r"[\d.]*\.(?:7z|zip)", "{own}/Mods/" + name) for repo, file, name in parts]


FRAMEWORK, CRI, WORDS = "Sewer56/FileEmulationFramework", "Sewer56/CriFs.V2.Hook.ReloadedII", "AnimatedSwine37/Reloaded.Universal.Localisation.Framework"
P5R = persona((FRAMEWORK, "FileEmulationFramework", "reloaded.universal.fileemulationframework"), (FRAMEWORK, r"BF\.File\.Emulator", "reloaded.universal.fileemulationframework.bf"),
              (FRAMEWORK, r"BMD\.File\.Emulator", "reloaded.universal.fileemulationframework.bmd"), (FRAMEWORK, r"PAK\.Stream\.Emulator", "reloaded.universal.fileemulationframework.pak"),
              (FRAMEWORK, r"SPD\.File\.Emulator", "reloaded.universal.fileemulationframework.spd"), (FRAMEWORK, r"AWB\.Stream\.Emulator", "reloaded.universal.fileemulationframework.awb"),
              (CRI, r"CriFs\.V2\.Hook", "crifs.v2.hook"), (CRI, r"CriFs\.V2\.Hook\.Awb", "CriFs.V2.Hook.Awb"), ("Reloaded-Project/Reloaded.Memory.SigScan", r"[\w.]*SigScan[\w.]*?", "Reloaded.Memory.SigScan.ReloadedII"),
              (WORDS, r"Reloaded\.Universal\.Localisation\.Framework", "Reloaded.Universal.Localisation.Framework"), (WORDS, r"Reloaded\.Universal\.Localisation\.Provider\.Steam", "Reloaded.Universal.Localisation.Provider.Steam"),
              (WORDS, r"Reloaded\.Universal\.Localisation\.Provider\.Windows", "Reloaded.Universal.Localisation.Provider.Windows"), ("Sewer56/p5rpc.modloader", r"p5rpc\.modloader", "p5rpc.modloader"))
reloaded("Persona 5 Royal", "P5R.exe", "p5rpc.randomizer.archipelago_randomizer", *P5R, get("Daphoa/ArchipelagoP5RMod", r"P5R_Archipelago[\d.]*\.7z", "{own}/Mods/p5rpc.randomizer.archipelago_randomizer"), steam=1687950, type_in=False,
         loader=[g["to"].rpartition("/")[2] for g in P5R], write=[{"to": "{own}/User/Mods/p5rpc.randomizer.archipelago_randomizer/Config.json",
         "text": '{"SaveDirectory": "{own}/ap", "ServerAddress": "{address}", "ServerPassword": "", "SlotName": "{name}", "LogDebug": false}'}, {"to": "{own}/ap/about.txt", "text": "What Archipelago has to remember about this game."}])

reloaded("Persona 5 Royal (luigiarc)", "P5R.exe", "luigi.p5r.archipelago", *P5R, get("LuigiARC/Persona5AP.Client", r"(?i)Persona.5.AP[\w.-]*\.zip", "{own}/Mods/luigi.p5r.archipelago", only=r"(?:Persona.5.AP/|luigi\.p5r\.archipelago/|P5RArchipelago/)?"), steam=1687950, type_in=False,
         loader=[g["to"].rpartition("/")[2] for g in P5R], write=[{"to": "{own}/User/Mods/luigi.p5r.archipelago/Connection.json", "text": '{"Host": "{address}", "Slot": "{name}", "AutoConnect": true}'}],
         once="Start a new game. It connects after the casino at the start. F9 opens the menu for it.")

NEXUS = "https://www.nexusmods.com/"
steam("Baldur's Gate 3 - Trials of Tav", steam=1086940, settings={"bg3tot.world_options.root_directory": "{local}/Larian Studios/Baldur's Gate 3"},
      files=[theirs("the mod AdvancedTTSpells", NEXUS + "baldursgate3/mods/14429?tab=files", r"[^/]*TTSpells[^/]*\.pak|AdvancedTTSpells\.pak")],
      get=[get("Norbyte/bg3se", r"BG3SE-Updater-\d+\.zip", "{game}/bin"), get("", "{file}", "{local}/Larian Studios/Baldur's Gate 3/Mods", only=r"(?:.*/)?[^/]*\.pak"),
           get("Zoltun456/Archipelago-BG3-ToT", r"Archipelago-BG3-Trials[\w.-]*\.zip", "{local}/Larian Studios/Baldur's Gate 3/Mods", only=r"(?:.*/)?ArchipelagoToT\.pak")],
      once="The first time, turn on AdvancedTTSpells and Trials of Tav in the game's Mod Manager, start a new game and say yes to what Trials of Tav asks.")
steam("Lobotomy Corporation", steam=568220, files=[theirs("BaseMod", NEXUS + "lobotomycorporation/mods/2?tab=files", r"Managed/LobotomyBaseModLib\.dll")],
      get=[get("", "{file}", "{game}/LobotomyCorp_Data", only=r"(?:[^/]*basemod(?:[^s/][^/]*)?/)?(?:(?:[^/]*/)?LobotomyCorp_Data/)?"), get("Kli333/LobCorp-AP", r"LobCorp-AP-Mod[\w.-]*\.zip", "{game}/LobotomyCorp_Data/BaseMods")], **ONLY_WINDOWS)
add("Hytale", open=[["{python}", "{own}/open.py"]], client=None,
    write=[{"to": "{own}/open.py", "text": "import os\nprogram = os.path.join(os.environ.get('ProgramFiles', 'C:/Program Files'), 'Hypixel Studios', 'Hytale Launcher', 'hytale-launcher.exe')\nif os.path.exists(program):\n    os.startfile(program)\n"}], type_in=True, files=[theirs("the mod Hytelago", "https://www.curseforge.com/hytale/mods/hytelago/files/all", r"hytelago[^/]*\.jar")],
    get=[get("", "{file}", "{roaming}/Hytale/UserData/Mods")], once="In Hytale, right-click your world, turn on Hytelago under Mods, and open the world. In its chat, type /op self. Then type /arch-connect with the address, "
    "the number after the colon and your name, with spaces between them.", **ONLY_WINDOWS)

# Bartz24's randomizers make the player's game themselves. FF12Mods.cs in FFModdingWPF says where these loaders go.
ZODIAC = dict(steam=595520, **ONLY_WINDOWS)
LOADERS = [theirs("the mod External File Loader", NEXUS + "finalfantasy12/mods/170?tab=files", r"x64/modules/ff12-file-loader\.dll|dinput[^/]*/dinput8\.dll"), theirs("the mod Lua Loader", NEXUS + "finalfantasy12/mods/171?tab=files", r"modules/ff12-lua-loader\.dll")]


def loaders(first, second):
    return [get("", first, "{game}/x64", only=r"(?:.*/)?x64/"), get("", first, "{game}/x64", only=r"(?:.*/)?dinput[^/]*/"), get("", second, "{game}/x64/modules", only=r"(?:[^/]*/)*?modules/")]


steam("Final Fantasy XII: Open World", files=[*LOADERS, theirs("the VM script tools", NEXUS + "finalfantasy12/mods/124?tab=files", r"ff12-text\.exe"), theirs("the mod The Insurgent's Manifesto", NEXUS + "finalfantasy12/mods/218?tab=files", r"data/x64/scripts/TheInsurgentsManifesto\.lua|data/mods/deploy/ff12data/ps2data/image\.bin")],
      get=[get("Bartz24/Archipelago", r"FF12Randomizer[\d.]*\.7z", "{own}"), *loaders("{file}", "{file2}"), get("", "{file3}", "{own}/data/tools", only=r"(?:.*/)?"),
           get("", "{file4}", "{game}/x64/scripts", only=r"(?:.*/)?data/x64/scripts/"), get("", "{file4}", "{game}/rando/ps2data", only=r"(?:.*/)?data/mods/deploy/ff12data/ps2data/")],
      write=[{"to": "{own}/data/RandoPaths.csv", "text": "12;{game}\\x64\\FFXII_TZA.exe\r\n"}], change=[{"to": "{game}/x64/modules/config/ff12-file-loader.ini", "find": r"\[Paths\]", "with": "[Paths]\r\nrando=rando"}],
      patch=get("", "", "{own}"), dotnet="8.0", first=[["unless", "{own}/docs/*.zip", "{own}/FF12Rando.exe"]],
      once="Press Play. In the randomizer that opens, press Load from ZIP/APFF12OW and pick the file with your name in the folder that says FF12Rando. Then press Generate Seed under Finish, and close it when it's done. In the game, play in English and start a new game.", **ZODIAC)

steam("Final Fantasy XII: Trial Mode", files=LOADERS,
      get=[*loaders("{file}", "{file2}"), get("silasary/FFXII-Trial-Mode-AP-Source", r"test\.zip", "{game}/mods"), get("silasary/FFXII-Trial-Mode-AP-Source", r"ffxii_tm_ap\.lua", "{game}/x64/scripts"),
           get("silasary/FFXII-Trial-Mode-AP-Source", "FFXII_001", "{own}")], change=[{"to": "{game}/x64/modules/config/ff12-file-loader.ini", "find": r"\[Paths\]", "with": "[Paths]\r\ntest=mods\\test"}],
      write=[{"to": "{own}/save.py", "text": open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/trial.py")).read()}],
      first=[["unless", "{own}/saved.txt", "{python}", "{own}/save.py", "{own}", "{documents}/My Games/FINAL FANTASY XII THE ZODIAC AGE"]],
      once="If you never opened this game before, open it from Steam once first. In the game, load the newest saved game. It's the one that Trial Mode starts from.", **ZODIAC)

NOVA = theirs("the mod manager Nova Chrysalia", "https://mega.nz/file/24gyiB7b#nTIlktJb8ZCo8dXZDxCgwsdHAUDPURQhixSfucypIVg", r"NovaChrysalia\.exe")
NOVAS = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/nova.py")).read()
for name, app, repo, file, short, exe, data, program, ending in (
        ("Final Fantasy XIII-2", 292140, "Bartz24/FFModdingWPF", r"FF13_2Randomizer(?:0\.[89]|[1-9])[\d.]*\.7z", "13-2", "alba_data\\prog\\win\\bin\\ffxiii2img.exe", "alba_data", "FF13_2Rando.exe", "APFF132"),
        ("Final Fantasy XIII - Lightning Returns", 345350, "Bartz24/ArchipelagoLR", r"LRRandomizer[\d.]*\.7z", "LR", "LRFF13.exe", "weiss_data", "LRRando.exe", "APLRFF13")):
    steam(name, steam=app, files=[NOVA], get=[get(repo, file, "{own}"), get("", "{file}", "{documents}/Nova Chrysalia", only=r"(?:[^/]*/)??(?:Nova[^/]*/)?")], write=[{"to": "{own}/data/RandoPaths.csv", "text": f"{short};{{game}}\\{exe}\r\nNova;{{documents}}\\Nova Chrysalia\\NovaChrysalia.exe\r\n"}, {"to": "{own}/make.py", "text": NOVAS}],
          patch=get("", "", "{own}"), dotnet="8.0", first=[["unless", "{own}/made.txt", "{python}", "{own}/make.py", "{own}", "{game}/" + data + "/db/resident/wdbpack.bin", "{documents}/Nova Chrysalia/NovaChrysalia.exe", program]],
          once=f"Press Play. Nova Chrysalia opens first. Show it the game's folder, press Unpack Game Data (EN Audio), wait for that, and close it. In the randomizer that opens next, press Load from ZIP/{ending}, pick the file with your name, press Generate, "
          "and close it when it's done. Nova opens once more. Install the new pack from the folder that says packs, and close it.", **ONLY_WINDOWS)

# The mod is a PlayStation 3 program of its own. It starts the game that RPCS3 already has, and its makers run a server for it.
add("Ratchet & Clank", program="rpcs3.exe", client=None, type_in=True, place="You need RPCS3, the PlayStation 3 emulator, with your own copy of Ratchet & Clank HD installed in it (the European NPEA00385 works best). Show us the folder with rpcs3.exe, and you won't be asked again.",
    get=[get("bordplate/rac1-multiplayer", r"BDUPS3-BORD00001[\w.-]*\.pkg", "{own}=mod.pkg")],
    write=[{"to": "{game}/config/custom_configs/config_BORD00001.yml", "text": "Net:\n  Internet enabled: Connected\n"}],
    first=[["unless", "{game}/dev_hdd0/game/BORD00001/PARAM.SFO", "{game}/rpcs3.exe", "--installpkg", "{own}/mod.pkg"]], open=[["{game}/rpcs3.exe", "--no-gui", "{game}/dev_hdd0/game/BORD00001/USRDIR/EBOOT.BIN"]],
    once="The first time, RPCS3 asks to install Ratchet Multiplayer. Say yes, and close RPCS3 when that's done. In the game, pick the server called Randomizer, make a lobby, and fill in the address there.", **ONLY_WINDOWS)

add("Minecraft: Vault Hunters (Modpack)", program="minecraftinstance.json", client=None, type_in=True, get=[get("Studmuffin2227/VHAPMod", r"vhapmod-[\w.-]*\.jar", "{game}/mods")], open=[["{python}", "{own}/open.py"]],
    write=[{"to": "{own}/open.py", "text": "import webbrowser\nwebbrowser.open('curseforge://')\n"}],
    place="You need the free modpack Vault Hunters Official Modpack (3rd Ed). Install it with the CurseForge app, which needs your own Minecraft: Java Edition. In CurseForge, right-click the pack and press Open Folder to see where it is. Then show us that folder, and you won't be asked again.",
    once="In CurseForge, press Play on Vault Hunters. Make a new singleplayer world. In the chat, type /apconnect with the address, the number after the colon and your name, with spaces between them.")

steam("Monster Hunter World", steam=582010, client=None, type_in=True, keep=["{game}/nativePC"], dotnet="8.0",
      files=[theirs("the mod Stracker's Loader", NEXUS + "monsterhunterworld/mods/1982?tab=files", r"loader\.dll"), theirs("the mod Performance Booster and Plugin Extender", NEXUS + "monsterhunterworld/mods/3473?tab=files", r"nativePC/plugins/[^/]*\.dll")],
      get=[get("", "{file}", "{game}", only=r"(?:[^/]*loader[^/]*/)?"), get("", "{file2}", "{game}/nativePC", only=r"(?:.*/)?nativePC/"), get("QPL22/MHW_Archipelago", r"MHWGenerator[\w.-]*\.zip", "{own}")],
      write=[{"to": "{own}/make.py", "text": open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/mhw.py")).read()}], first=[["{python}", "{own}/make.py", "{own}", "{game}"]],
      once="Your saved game may be changed, so keep a copy of it. The first time, a window asks where to connect and where Monster Hunter World is. Fill it in. In the game, connect in the window next to it or in the chat.", **ONLY_WINDOWS)

BUTR = [get(f"BUTR/Bannerlord.{n}", rf"Bannerlord\.{n}[\w.-]*\.(?:7z|zip)", "{game}/Modules", only="Modules/") for n in ("Harmony", "ButterLib", "UIExtenderEx")]
steam("Mount & Blade II: Bannerlord", steam=261550, client=None, files=[theirs("the mod Archipelago for Bannerlord", NEXUS + "mountandblade2bannerlord/mods/11783?tab=files", r"SubModule\.xml")],
      get=[*BUTR, get("Aragas/Bannerlord.MBOptionScreen", r"Bannerlord\.MBOptionScreen[\w.-]*\.(?:7z|zip)|MCMv5[\w.-]*\.(?:7z|zip)", "{game}/Modules", only="Modules/"), get("", "{file}", "{game}/Modules", only="(?:Modules/)?")],
      write=[{"to": "{documents}/Mount and Blade II Bannerlord/Configs/ModSettings/Global/BannerlordArchipelago/BannerlordArchipelago_v1.json", "text": '{"Host": "{host}", "Port": "{port}", "SlotName": "{name}", "Password": ""}'},
             {"to": "{own}/play.py", "text": open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/bannerlord.py")).read()}],
      open=[["{python}", "{own}/play.py", "{game}"]], once="Start a new campaign. It connects by itself. It needs the War Sails DLC.", **ONLY_WINDOWS)
steam("No Rest for the Wicked", steam=1371980, client=None, files=[theirs("the mod Wicked Randomizer", NEXUS + "norestforthewicked/mods/33?tab=files", r"[^/]*Randomizer[^/]*\.dll")],
      get=[melon("0.7.3"), get("", "{file}", "{game}/Mods", only=r"(?:.*/)?"), get("=https://api.nuget.org/v3-flatcontainer/archipelago.multiclient.net/6.7.0/archipelago.multiclient.net.6.7.0.nupkg", ".*", "{game}/Mods", only=r"lib/net6\.0/Archipelago\.MultiClient\.Net\.dll")],
      write=[{"to": "{game}/Mods/archipelago_config.json", "text": '{"host": "{address}", "slot_name": "{name}", "password": "", "auto_connect": true}'}],
      once="The mod was made for the game's version called Together Hotfix 7. If the game doesn't open with it, look for that version in Steam: right-click the game, press Properties, then Betas. In the game, start a new realm.", **ONLY_WINDOWS)
add("Beat Saber", program="Beat Saber.exe", client=None, type_in=True, patch=get("", "", "{game}/Playlists"), get=[get("CurrentlyPending/BeatSaberAP", r"BeatSaberAP_bundle\.dll", "{game}/Plugins")],
    place="You need Beat Saber 1.40.8, which is older than the one in Steam. The free program BSManager (bsmanager.io) gets it for you with your Steam account. In it, install version 1.40.8, open Mods, turn on BSIPA, BS Utils, SongDetailsCache, SiraUtil, BeatSaberMarkupLanguage, "
    "BeatLeader, BeatSaberPlaylistsLib and PlaylistManager, and press Install. Then open that version's folder from the same menu, and show us which one it is. You won't be asked again.",
    write=[{"to": "{game}/steam_appid.txt", "text": "620980"}], open=[["{game}/Beat Saber.exe", "--no-yeet"]], once="The very first time, close Beat Saber once it's open and press Play again. In the game, press Archipelago on the left.", **ONLY_WINDOWS)
add("Archipelacode", client=None, type_in=True, open=[["{python}", "{own}/open.py"]], write=[{"to": "{own}/open.py", "text": "import webbrowser\nwebbrowser.open('vscode:extension/ShackledMars261.archipelacode')\n"}],
    once="Install Visual Studio Code, which is free, from code.visualstudio.com. Press Play, and press Install on the page that opens in it. Then press Ctrl, Shift and P together, choose Start ArchipelaCode Session, and fill in what it asks. The address is the part before the colon, the port the part after it.")
alone("vardrain--", get("https://kenan238.itch.io/vardrain", r"(?i).*(?:win|vardrain|zip).*", "{own}"), get("flingoXD/Archipelago", r"vardrainAP\.xdelta", "{own}=data.win", changes=True), program="vardrain.exe", type_in=True, **ONLY_WINDOWS)

# Browsers based on Chromium can open with an extension, in a profile of its own.
EXTENSION = """import os, shutil, subprocess, sys
own, page = sys.argv[1:3]
places = [os.path.join(os.environ.get(v, ""), p) for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData") for p in
          ("Microsoft/Edge/Application/msedge.exe", "BraveSoftware/Brave-Browser/Application/brave.exe", "Chromium/Application/chrome.exe")]
names = ["chromium", "chromium-browser", "brave-browser", "brave", "microsoft-edge", "microsoft-edge-stable", "vivaldi"]
found = next((p for p in places if os.path.isfile(p)), None) if os.name == "nt" else next(filter(None, map(shutil.which, names)), None)
if not found:
    sys.exit("This needs Chromium, Brave or Edge. Install one of them, then press Play again.")
subprocess.run([found, "--user-data-dir=" + os.path.join(own, "browser"), "--load-extension=" + os.path.join(own, "extension"), "--disable-features=DisableLoadExtensionCommandLineSwitch", "--no-first-run", "--no-default-browser-check", page])
"""
add("Geoguessr", get=[get("remigranotier/geoguessr-archipelago", r"geoguessr-archipelago-client-[\d.]*-chrome\.zip", "{own}/extension")], write=[{"to": "{own}/open.py", "text": EXTENSION}], client=None, type_in=True,
    open=[["{python}", "{own}/open.py", "{own}", "https://www.geoguessr.com/"]], once="This needs a GeoGuessr Pro account. A browser window opens. Sign in there, then press the puzzle piece next to the address and Geoguessr Archipelago.")

# Games that live on itch.io
SPACE, CARTOGRAP, BROKEN_TIME = (f"https://{p}" for p in ("berserker66.itch.io/space-archipelago", "xmcacutt.itch.io/cartograp", "echtergott.itch.io/time-is-broken-again"))
alone("A Space Archipelago", get(SPACE, r"ASpaceArchipelago_[\w.-]*_win64\.zip", "{own}", linux=r"ASpaceArchipelago_[\w.-]*_linux64\.tar\.gz", only=r"(?:exe\.[^/]*/)?"), program="SpaceArchipelago.exe", open_on_linux=[["{own}/SpaceArchipelago"]])
alone("CartogrAP", get(CARTOGRAP, r"cartograp-windows\.zip", "{own}", linux=r"cartograp-linux\.zip"), program="CartogrAP.exe", open_on_linux=[["{own}/CartogrAP.x86_64"]])
alone("Time is broken again", get(BROKEN_TIME, r"timeisbrokenagain\.exe", "{own}"), program="timeisbrokenagain.exe")
alone("Lakelands", get("https://ninjakakes.itch.io/lakelands", r"Lakelands\.zip", "{own}", only="Lakelands/"), program="Lakelands.exe")

# Its player's name is in the game's own settings, and the mod only listens to the player it was told about.
VINTAGE = """import json, os, pathlib, sys
data, name, host, port = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4])
mine = {"APName": name, "APIP": host, "APPort": port}
try:
    player = json.loads((data / "clientsettings.json").read_text("utf-8-sig"))["stringSettings"]["playername"]
except (OSError, KeyError, ValueError):
    sys.exit("Start Vintage Story once the way you always do and sign in. Then press Play again.")
(data / "ModConfig").mkdir(exist_ok=True)
for file in ("multiworld_config.json", "multiworld.json"):
    file = data / "ModConfig" / file
    try:
        told = json.loads(file.read_text("utf-8-sig"))
    except (OSError, ValueError):
        told = {}
    if {k: told.get(k) for k in mine} != mine:  # it also remembers what the player already got
        file.write_text(json.dumps({**mine, "VSName": player, "win_condition": "Iron", "APReceivedIndex": 0, "APData": None}, indent=2))
"""
add("Vintage Story", files=[{"setting": "frapelago.", "title": "Vintagestory.exe, in the folder where the game is"}], get=[get("vintagestory:apclient", ".*", "{beside}/Mods", packed=True)], write=[{"to": "{own}/connect.py", "text": VINTAGE}],
    first=[["{python}", "{own}/connect.py", "{roaming}/VintagestoryData", "{name}", "{host}", "{port}"]], open=[["{file}"]], once="Make a new world. If the game isn't connected, press T in the world and type .aplogin", **ONLY_WINDOWS)

# With the free levels of FreeDoom, so that nobody has to own anything. The game and its program talk through two files.
UZDOOM = """import os, runpy, sys
ap, what, name, address = sys.argv[1:5]
there = os.path.join(ap, "uzdoom")
if what == "prepare":
    os.makedirs(os.path.join(there, "ipc"), exist_ok=True)
    open(os.path.join(there, "ipc", "GZAPIPC"), "w").write("." * 4096)
    open(os.path.join(there, "uzdoom.log"), "w").close()
    sys.exit()
os.chdir(ap)
sys.path.insert(0, ap)
import frapelago_open
frapelago_open.load()
from worlds.uzdoom.client.UZDoomClient import main
main("--connect", address, "--name", name, "--wad", "FreeDoom 2")
"""
DOOM_MODS = "=https://raw.githubusercontent.com/ToxicFrog/doom-mods/HEAD/release/"
add("UZDoom", client=None, get=[get("UZDoom/UZDoom", r"(?i)[\w.-]*win[\w.-]*4\.14[\w.-]*\.zip", "{own}/engine", linux=r"(?i)[\w.-]*4\.14[\w.-]*\.AppImage"), get("freedoom/freedoom", r"freedoom-[\d.]*\.zip", "{own}", only="[^/]*/"),
                                get(DOOM_MODS + "UZArchipelago-latest.pk3", ".*", "{own}=UZArchipelago.pk3", packed=True)], write=[{"to": "{own}/play.py", "text": UZDOOM}],
    first=[["{python}", "{own}/play.py", "{ap}", "prepare", "{name}", "{address}"]],
    open=[["{python}", "{own}/play.py", "{ap}", "play", "{name}", "{address}"], ["{own}/engine/uzdoom{exe}", "-iwad", "{own}/freedoom2.wad", "-file", "{own}/UZArchipelago.pk3", "{patch}", "{ap}/uzdoom/ipc", "-config", "{own}/settings.ini", "-savedir", "{own}/saves", "+logfile", "{ap}/uzdoom/uzdoom.log"]],
    once="In the game, press New Game.")
add("Crosswords", open=[["https://jm771.github.io/ap_crossword/"]], client=None, type_in=True)
# Its own patcher makes the version for Archipelago. We only tell it where the player's copy is, and wait.
ECHIDNA = """import os, pathlib, subprocess, sys
ap, file, to = sys.argv[1:4]
if not any(pathlib.Path(to).glob("*/*.exe")):
    os.makedirs(to, exist_ok=True)
    os.chdir(ap)
    sys.path.insert(0, ap)
    import frapelago_open
    frapelago_open.load()
    from worlds.ewdx import components
    components.launch_exe = lambda words: subprocess.run([*map(str, words), "--ewdx-zip", file, "--output", os.path.join(to, "")], env={**os.environ, "APPIMAGE_EXTRACT_AND_RUN": "1"})
    components.run_patcher()
    if not any(pathlib.Path(to).glob("*/*.exe")):
        sys.exit("The game wasn't patched. Press Play again, then press Patch in the window that opens, and wait until it says that it's done.")
"""
add("Echidna Wars DX", files=[{"setting": "frapelago.", "title": "Echidna Wars DX 1.11, as the .zip from DLsite"}], write=[{"to": "{own}/patch.py", "text": ECHIDNA}],
    first=[["{python}", "{own}/patch.py", "{ap}", "{file}", "{own}/game"]], open=[], then=[["{own}/game/*/*.exe"]], once="A window opens with everything filled in. Press Patch, wait until it's done, and close it. Then the game opens.")
mod("Celeste", get("", "{game}", "{own}=Celeste"), get("EverestAPI/Everest", r"main\.zip", "{own}/Celeste", only="main/"), get("doshyw/CelesteArchipelago", r"CelesteArchipelago\.zip", "{own}/Celeste/Mods", packed=True), steam=504230,
    **{k: v for k, v in RECIPES["Celeste (Open World)"].items() if k in ("first", "open", "open_on_linux", "windows_only")}, once="In the game, open Mod Options to say where to connect.")
alone("Santa Needs YOU!", get("Ishigh1/Santa_AP", r"santa\.zip", "{own}", only="Game/"), program="Santa needs YOU.exe", dotnet="7.0")
# Its launcher reads from a file which game to join.
mod("Ori and the Will of the Wisps", get("https://ori-rando-update.schwarzer.dev", r"(?i)[\w. -]*\.exe", "{own}=Setup.exe"), steam=1057090, first=[["unless", "{own}/app/randomizer/Injector.exe", "{own}/Setup.exe", "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR={own}/app"]],
    write=[{"to": "{own}/app/randomizer/.newgameseedsource", "text": "archipelago:ws://{address}|{name}|"}], open=[["{own}/app/Ori and the Will of the Wisps Randomizer.exe"]],
    once="A window opens. Press Launch in it, and start a new save file. If your antivirus takes away a file called Injector, allow it.", **ONLY_WINDOWS)
mod("Re-Volt (RVGL)", get("", "{game}", "{own}=revolt"), get("=https://rvgl.org/downloads/rvgl_23.1030a1_setup_win64.exe", ".*", "{own}=Engine.exe"), get("HansyRod/rvgl-randomizer", r"rvgl-randomizer_[\w.-]*x64\.zip", "{own}=Setup.exe", only=r".*\.exe$"), steam=287310,
    first=[["unless", "{own}/revolt/rvgl.exe", "{own}/Engine.exe", "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR={own}/revolt"], ["unless", "{own}/app/rvgl-randomizer.exe", "{own}/Setup.exe", "/S", "/D={own}/app"]],
    patch=get("", "", "{own}"), open=[["{own}/app/rvgl-randomizer.exe"]], once="Choose Archipelago, press Browse, and show it rvgl.exe in the folder that says revolt, then the file that ends in .aprvgl.", **ONLY_WINDOWS)
DREHMAL = "https://github.com/Drehmal-Team/map/releases/download/v2.2.2f/"
add("Drehmal APOTHEOSIS (Minecraft Map)", client=None, type_in=True, get=[get("threecrowsinatrenchcrowt/DrehmalAPWorld", r"drehmal_archipelago-[\w.+-]*\.jar", "{own}/mods"), get("threecrowsinatrenchcrowt/DrehmalAPWorld", r"hi_drehmal_rando\.zip", "{own}/datapacks", packed=True)],
    write=[{"to": "{own}/world.json", "text": __import__("json").dumps({"name": "Drehmal", "parts": [f"{DREHMAL}shard_{n}.zip" for n in (1, 2, 3)], "resources": DREHMAL + "resources.zip", "replace": "hi_drehmal"})}],
    open=[["minecraft", "fabric", "koala_lib"]], once=MINE + " The first time, the map has to download, which is 4 GB. In Minecraft, turn on Drehmal under Options, Resource Packs, open the world called Drehmal, and type /connect, followed by the address in quotation marks and your name.")
alone("OpenTTD", get("solida1987/openttd-archipelago", r"game_package\.zip", "{own}", only="(?:[^/]*/)?"), program="openttd.exe", **ONLY_WINDOWS)
RECIPES["OpenTTD"].update(type_in=False, write=[{"to": "{own}/join.py", "text": open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/openttd.py")).read()}], open=[["{python}", "{own}/join.py", "{ap}", "{own}/openttd.exe", "{name}", "{address}"]])
console("bizhawk", "ps1", "A Bug's Life", "USA, as a .cue", client=None, type_in=True, windows_only=True, get=[get("WalWalrus/ABLAP", r"(?i)A[\w.' -]*Client[\w.-]*\.zip", "{own}/client", only="(?:[^/]*/)?"), get("WalWalrus/ABLAP", r"(?i)abl[\w.-]*\.lua", "{own}=abl.lua")],
        open=[["{own}/client/ABLArchipelago.exe"], ["emulator", "--lua={own}/abl.lua", "{file}"]], once="A window asks where to connect. Fill it in before you start playing.")

# Unity Mod Manager's own window only puts these files in place, so we do.
UMM = "DerailValley_Data/Managed/UnityModManager"
mod("Derail Valley", get("newman55/unity-mod-manager", r"UnityModManager[\w.-]*\.zip", "{game}=winhttp.dll", only=r".*winhttp_x64\.dll$"), get("newman55/unity-mod-manager", r"UnityModManager[\w.-]*\.zip", "{game}/" + UMM, only=r"(?:UnityModManagerInstaller/)?(?:0Harmony|dnlib|UnityModManager)\.(?:dll|xml)$"),
    get("Bacucysone/DvMod-Randomizer", r"(?i)Randomizer[\w.-]*\.zip", "{game}/Mods/Randomizer", only="(?:Randomizer/)?"), steam=588030, write=[
        {"to": "{game}/doorstop_config.ini", "text": "[General]\nenabled = true\ntarget_assembly = " + UMM.replace("/", "\\") + "\\UnityModManager.dll\n"},
        {"to": "{game}/" + UMM + "/Config.xml", "text": '<?xml version="1.0" encoding="utf-8"?>\n<GameInfo Name="Derail Valley">\n  <Folder>Derail Valley</Folder>\n  <ModsDirectory>Mods</ModsDirectory>\n  <ModInfo>Info.json</ModInfo>\n  <GameExe>DerailValley.exe</GameExe>\n'
            '  <EntryPoint>[UnityEngine.CoreModule.dll]UnityEngine.Display.cctor:After</EntryPoint>\n  <StartingPoint>[Assembly-CSharp.dll]DV.Globals.AssignSelfToHelpers:After</StartingPoint>\n  <UIStartingPoint>[Assembly-CSharp.dll]DV.UI.MainMenu.Start:After</UIStartingPoint>\n'
            '  <SessionStartPoint>[Assembly-CSharp.dll]DV.UI.Inventory.InventoryProvider.Awake:After</SessionStartPoint>\n  <MinimalManagerVersion>0.27.0</MinimalManagerVersion>\n</GameInfo>\n'},
        {"to": "{game}/Mods/Randomizer/Settings.xml", "text": '<?xml version="1.0" encoding="utf-8"?>\n<Settings xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n  <serverName>{host}</serverName>\n  <Port>{port}</Port>\n  <User>{name}</User>\n  <Password></Password>\n  <CreateAPSave>true</CreateAPSave>\n</Settings>\n'}])
JAVA = get("adoptium/temurin21-binaries", r"OpenJDK21U-jre_x64_windows_hotspot_[\w.-]*\.zip", "{own}/java", linux=r"OpenJDK21U-jre_x64_linux_hotspot_[\w.-]*\.tar\.gz", only="[^/]*/")
add("Old School Runescape", client=None, type_in=True, get=[get("runelite/launcher", r"RuneLite\.jar", "{own}"), JAVA], open=[["{own}/java/bin/java{exe}", "-jar", "{own}/RuneLite.jar"]],
    once="Make a new free character for this. In RuneLite, press the wrench, then the plug, and install the plugins called Archipelago and Region Locker. Then open the Archipelago plugin's settings and fill this in. With a Jagex account, open RuneLite from the Jagex Launcher instead.")
add("Archipela-Go!", client=None, type_in=True, open=[["https://impiaaa.itch.io/ap-go-web-client"]], once="You play this one outside, on your phone. Open impiaaa.itch.io/ap-go-web-client there, or install the app from github.com/aki665/react-native-archipelago/releases on an Android phone.")
add("Minecraft Modded", client=None, type_in=True, get=[get("Stuff691734/Archipelago", r"archipelago-1\.21\.11-[\w.+-]*neoforge[\w.+-]*\.jar", "{own}/mods")], open=[["minecraft", "neoforge_mods"]],
    once=MINE + " Make a new world and type /archipelago connect, followed by your name and the address. It plays with Minecraft's own advancements, or with those of your own mods if you paste what /archipelago generate writes into the setting called Checks.")
RAFT = "=https://raftmodding.com/mods/{}?ignoreVirusScan=true"
mod("Raft", get("=https://raftmodding.com/launcher/2.8.15/download", ".*", "{own}=RMLLauncher.exe"), *[get(RAFT.format(n), ".*", "{game}/mods=" + n.rpartition("/")[2], packed=True) for n in ("modutils/1.2.5/ModUtils.rmod", "raftipelago/2.3.2/Raftipelago.rmod")], steam=648800, open=[["{own}/RMLLauncher.exe"]], **ONLY_WINDOWS,
    once="In Steam, right-click Raft, press Properties, then Game Versions & Betas, and choose 1.09_precrossplayupdate. In the window that opens, press Play. In the game's mod manager (F9), turn on ModUtils first and then Raftipelago. Then press F10 and type /connect, followed by the address and your name.")
RETURNS = "{game}/ReturnOfModding/plugins/"
mod("Risk of Rain", get(THUNDER + "ReturnOfModding/ReturnOfModding/", r"mod\.zip", "{game}", only=r"(?:.*/)?version\.dll$"), *[get(THUNDER + f"{who}/{what}/", r"mod\.zip", f"{RETURNS}{who}-{what}", only="(?:plugins/)?") for who, what in (("ReturnsAPI", "ReturnsAPI"), ("LuaENVY", "ENVY"), ("studkid", "Archipelago"))],
    steam=1337520, **ONLY_WINDOWS, once="This is for Risk of Rain Returns. In the game, press Insert, and fill this in under Connection.")
# Its author only gives out the source, because the pictures and sounds are on the player's own disc.
add("Zelda's Adventure GDX", client=None, files=[{"setting": "frapelago.", "title": "Zelda's Adventure for the CD-i, as a .chd"}],
    get=[get("nebbii/za-gdx", r"za-gdx-[\d.]+\.zip", "{own}/source", only="[^/]*/"), get("adoptium/temurin17-binaries", r"OpenJDK17U-jdk_x64_windows_hotspot_[\w.-]*\.zip", "{own}/java", linux=r"OpenJDK17U-jdk_x64_linux_hotspot_[\w.-]*\.tar\.gz", only="[^/]*/")],
    write=[{"to": "{own}/play.py", "text": open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs/zagdx.py")).read()}], open=[["{python}", "{own}/play.py", "{own}", "{file}", "{name}", "{address}"]],
    once="The first time, it takes a few minutes before the game opens.")
LEFT = "{game}/left4dead2/addons/sourcemod/"
L4D2 = ("yufiievershade/Left-4-Dead-2-Archipelago", r"(?i)Left4dead2[\w.-]*\.zip")
mod("Left 4 Dead 2", get("alliedmodders/metamod-source", r"mmsource-[\w.-]*-windows\.zip", "{game}/left4dead2"), get("alliedmodders/sourcemod", r"sourcemod-[\w.-]*-windows\.zip", "{game}/left4dead2"),
    get("=https://github.com/SilvDev/Left4DHooks/archive/refs/heads/main.zip", ".*", LEFT, only=r"[^/]*/sourcemod/"), get("=https://raw.githubusercontent.com/SocksTheWolf/L4D2Bridge/HEAD/L4D2Mods/UnknownLicense/l4d_zspawn.sp", ".*", LEFT + "scripting"),
    get(*L4D2, LEFT + "plugins", only="Smx Files/"), get(*L4D2, LEFT + "data", only="Data Folder Files/"), get(*L4D2, "{game}/left4dead2/addons", only=r".*\.vpk$"), get(*L4D2, "{game}/left4dead2/cfg/sourcemod", only=r".*\.cfg$"), get(*L4D2, "{own}", only=r".*\.exe$"),
    steam=550, keep=[LEFT + "plugins/l4d_zspawn.smx"], first=[["unless", LEFT + "plugins/l4d_zspawn.smx", LEFT + "scripting/spcomp.exe", LEFT + "scripting/l4d_zspawn.sp", "-o=" + LEFT + "plugins/l4d_zspawn.smx"]],
    open=[["{own}/ap_companion_clean.exe"], ["{game}/left4dead2.exe", "-steam", "-insecure"]], once="Start a game of the mutation called Archipelago. The mod only works there.", **ONLY_WINDOWS)
alone("Ark: Survival Evolved", get("aSoberAvocado/ARK-Ipelago-Evolved-Launcher", r"(?i)ARKipelago[\w.+ -]*\.(?:exe|zip)", "{own}", only=r"(?:ARKipelago[^/]*/)?"), program="ARKipelago*.exe", steam=346110, **ONLY_WINDOWS,
    once="This one runs a world of its own on your computer, which takes 20 GB. In Steam, right-click the game and press Properties. Under General, type -NoBattlEye in the box at the bottom. Then press Betas and choose preaquatica. In the window that opens, go through its Get Started page, and leave out the part about the Archipelago room. In the chat of the game, type /connect, followed by the address and your name.")
steam("VRChat", steam=438100, **ONLY_WINDOWS, get=[get("Nichologeam/VRChat-AP", r"Udon-MIDI-Web-Helper\.exe", "{own}"), get("=https://www.tobias-erichsen.de/wp-content/uploads/2020/01/loopMIDISetup_1_0_16_27.zip", ".*", "{own}", only="(?:.*/)?")],
    first=[["unless", "C:/Windows/System32/teVirtualMIDI.dll", "{own}/loopMIDISetup.exe"]], open=[["{own}/Udon-MIDI-Web-Helper.exe"], ["https://vrchat.com/home/launch?worldId=wrld_9f4b45a2-4209-4d83-ae46-e63449c7575c"]],
    once="The first time, loopMIDI installs. It lets VRChat talk to Archipelago. After that, a page opens: press Launch World there, and wait for the game to say that it is ready.")


# Mods that remember where they connected last. We write that down for them, so there is nothing left to type.
def fill(name, to, text):
    recipe = RECIPES[name]
    recipe["write"] = [*recipe.get("write", []), {"to": to, "text": text}]
    recipe["type_in"] = True


SERVER_SLOT = '{"server": "{address}", "slot": "{name}", "password": ""}'
THREE_LINES = "{address}\n{name}\n\n"
for name, to, text in (
    ("Hacknet", "{game}/archipelago.txt", THREE_LINES),
    ("Okami HD", "{game}/connection.json", '{"Server": "{address}", "Slot": "{name}", "Password": ""}'),
    ("Ty The Tasmanian Tiger HD Remaster (PC)", "{game}/connection.json", '{"server": "{address}", "slot": "{name}", "password": "", "mulTyName": "{name}"}'),
    ("Ty the Tasmanian Tiger 2", "{game}/connection.json", SERVER_SLOT),
    ("Ty the Tasmanian Tiger 3", "{game}/connection.json", SERVER_SLOT),
    ("Subnautica", "{game}/SNAppData/SavedGames/ArchipelagoSaves/archipelago_last_connection.json", '{"host_name": "{address}", "slot_name": "{name}", "password": ""}'),
    ("Gravity Circuit (MuratDev's Implementation)", "{roaming}/Gravity Circuit/archipelago/connection.json", '{"server": "{address}", "slot": "{name}", "password": "", "autoconnect": true}'),
    ("ClusterTruck", "{game}/BepInEx/config/ArchipelagoClusterTruck.cfg", "[Archipelago]\nHost = {address}\nSlotName = {name}\nPassword = \n"),
    ("PowerWash Simulator", "{game}/ApConnection.txt", "{address}\n\n{name}"),
    ("Crab Champions", "{game}/Binaries/Win64/Mods/CrabChampionsAP/Scripts/ap_config.json", SERVER_SLOT),
    ("FTL: Faster Than Light", "{roaming}/ftl-archipelago/last_connection.txt", "{address}\n{name}\n"),
    ("YAYARG (YARG Custom Songs)", "{roaming}/YARChipelago/connection.json", '{"Address": "{address}", "SlotName": "{name}", "Password": ""}'),
    ("Flipwitch", "{game}/BepInEx/plugins/FlipwitchAP/LastConnectionInfo.json", '{"Uri": "{address}", "SlotName": "{name}", "Password": ""}'),
    ("Call of Duty: Black Ops 3 - Zombies", "{game}/archipelago.json", '{"server": "{address}", "slot": "{name}", "password": "", "usePassword": 0, "enableDeathlink": 1}'),
    ("Jet Set Radio Future", "{own}/archipelago.txt", "server={address}\nslot={name}\npassword=\n"),
    ("Yellow Taxi Goes Vroom", "{game}/BepInEx/plugins/YellowTaxiAP/login.txt", THREE_LINES),
    ("Very Very Valet", "{game}/windows/ArchipelagoSaves/connection_info.json", '{"Server": "{address}", "Slot": "{name}", "Password": ""}'),
    ("Phoenotopia: Awakening", "{game}/BepInEx/config/PhoA_AP_client.cfg", "[Archipelago]\nhost = {host}\nport = {port}\nslot = {name}\npassword = \n"),
    ("Valheim", "{game}/BepInEx/config/com.samupo.randomizer.cfg", "[Archipelago]\nHost = {host}\nPort = {port}\nSlot = {name}\n"),
    ("Vertical Drop Heroes HD", "{local}/Vertical_Drop_Heroes_HD/archipelago.ini", '[Archipelago]\r\nHost="{address}"\r\nSlot="{name}"\r\nPassword=""\r\n'),
    ("Uncanny Cat Golf", "{roaming}/Uncanny Cat Golf/ap/last_connection.cfg", '[connection]\n\nip="{host}"\nport="{port}"\nslot="{name}"\npwd=""\n'),
    ("Crash Bandicoot N. Sane Trilogy", "{local}/CrashNSTAP/state/connection.json", '{"server": "{address}", "slot": "{name}"}'),
    ("Astalon: Tears of the Earth", "{game}/BepInEx/config/Archipelago.Astalon.cfg", "[Archipelago]\nuri = {address}\nslotName = {name}\npassword = \n"),
    ("Freedom Planet 2", "{game}/BepInEx/config/K24_FP2_Archipelago.cfg", "[Connection]\nServer Address = {address}\nSlot Name = {name}\nPassword = \n"),
    ("The Talos Principle Reawakened", "{game}/Talos1/Binaries/Win64/ue4ss/Mods/ArchipelagoMod/config.json", '{"server": "{address}", "slot_name": "{name}", "password": "", "game": "The Talos Principle Reawakened", "death_link": false}'),
    ("Cyberpunk 2077", "{game}/bin/x64/plugins/cyber_engine_tweaks/mods/Cyberpunk_Archipelago_Bridge/config.json", '{"ip": "{host}", "port": {port}, "slotName": "{name}"}'),
    ("Celeste (Open World)", "{own}/Celeste/Saves/modsettings-Archipelago Open World.celeste", 'Address: "{address}"\nSlotName: "{name}"\n'),
    ("Celeste", "{own}/Celeste/Saves/modsettings-CelesteArchipelagoDev.celeste", 'Name: "{name}"\nServer: "{host}"\nPort: "{port}"\n'),
    ("Hatsune Miku: Project Diva Megamix+", "{game}/mods/ArchipelagoMod/settings.toml", '[client]\nslot_name = "{name}"\nslot_server = "{address}"\nslot_password = ""\n'),
    ("Hero Core", "{own}/ConnectionInfo.ini", "[Server]\r\nAddress={address}\r\nSlotName={name}\r\nPassword=\r\n"),
    ("An Untitled Story", "{own}/ArchipelagoConnectionInfo.ini", "[Server]\r\nHostUrl={host}\r\nPort={port}\r\nSlotName={name}\r\nPassword=\r\n"),
    ("Starship Titanic", "{roaming}/StarshipTitanicAp/connection.json", '{"Server": "{address}", "Slot": "{name}", "Password": "", "HideConnectionInfo": false}'),
):
    fill(name, to, text)

# The mod keeps other things in these too, so only where to connect changes in them.
AP_REF = '{"APHost": "{address}", "APSlot": "{name}"}'
CREDS = "{host}\n{port}\n{name}\n\n"
for name, to, text in (
    *((game, "{game}/reframework/data/AP_REF.json", AP_REF) for game in ("Resident Evil 2 Remake", "Resident Evil 3 Remake", "Resident Evil 7", "Monster Hunter Rise", "Dead Rising Deluxe Remastered")),
    ("Bat to the Heavens", "{godot}/BTTHArchipelago/network_info.sav", '{"server_url": "{host}", "server_port": "{port}", "slot_name": "{name}"}'),
    ("Cassette Beasts", "{godot}/archipelago_mod_settings.cfg", '[apSettings]\nserverUrl="{address}"\nplayer="{name}"\n'),
    ("Funi Raccoon Game", "{godot}/ap_connect.json", '{"ap_server": "{address}", "ap_player": "{name}", "ap_password": ""}'),
    ("Pronoun Palace", "{godot}/archipelago_connection.cfg", '[connection]\nserver="{address}"\nslot="{name}"\n'),
    ("WEBFISHING", "{godot}/ap_data/conncache.save", '{"url": "{host}", "port": "{port}", "slot_name": "{name}"}'),
    ("Balatro", "{roaming}/Balatro/APSettings.json", '{"APAddress": "{host}", "APPort": "{port}", "APSlot": "{name}", "APPassword": ""}'),
    ("Death Road to Canada", "{home}/.drtc_ap_client.json", '{"server": "{address}", "slot": "{name}"}'),
    ("Super Meat Boy", "{home}/.smb_ap_client.json", '{"server": "{address}", "slot": "{name}"}'),
    ("Duke Nukem 3D", "{own}/rednukem.cfg", '[AP]\nServer = "{address}"\nUser = "{name}"\nPassword = ""\n'),
    ("Faxanadu", "{roaming}/Daxanadu/usersettings.cfg", "ap_address\n{address}\nap_slot\n{name}\n"),
    ("Dark Souls III", "{own}/apconfig.json", '{"url": "{address}", "slot": "{name}"}'),
    ("DOOM Eternal", "{own}/ap_config.json", '{"server_address": "{address}", "slot": "{name}"}'),
    ("Geometry Dash", "{local}/GeometryDash/geode/mods/1257plays.archipelagogd/saved.json", '{"recent-url": "{address}", "recent-slot": "{name}", "recent-pass": ""}'),
    ("Sonic Adventure 2 Battle", "{game}/mods/SA2B_Archipelago/config.ini", "[AP]\nIP={address}\nPlayerName={name}\n"),
    ("Sonic Adventure DX", "{game}/mods/SADX_Archipelago/config.ini", "[AP]\nIP={address}\nPlayerName={name}\n"),
    ("Star Wars: Episode 1 Racer", "{game}/SWR_AP_Client.ini", "[Archipelago]\nServer={address}\nPlayer={name}\nPassword=\n"),
    ("Ys Origin", "{game}/yso_ap.cfg", "host=ws://{host}\nport={port}\nslot={name}\npassword=\nautoconnect=1\n"),
    ("VIVIDLOPE", "{game}/ap_settings.json", '{"server": "{host}", "port": "{port}", "name": "{name}", "password": "", "uuid": "{name}-{port}"}'),
    ("Minecraft: Vault Hunters (Modpack)", "{game}/config/vhapmod_connection.json", '{"host": "{host}", "port": {port}, "slotName": "{name}", "password": "", "autoConnect": true}'),
    ("One Must Fall: 2097", "{roaming}/OpenOMF/openomf.conf", 'ap_server = "{address}"\nap_slot = "{name}"\n'),
    ("OpenTTD Cargolock", "{own}/ap_connection.cfg", "host={host}\nport={port}\nslot={name}\npass=\nssl=0\n"),
    ("OpenTTD Cargolock", "{own}/openttd.cfg", "[misc]\nlanguage = english.lng\n"),  # so that it keeps its things in its own folder
):
    fill(name, to, text)
    RECIPES[name]["write"][-1]["merge"] = True


# Some mods only keep it in their own code, where it can be put before the game opens.
def tell(name, to, *changes):
    """Put where to connect in the mod itself. Each change is what to look for and what it becomes."""
    recipe = RECIPES[name]
    recipe["change"] = [*recipe.get("change", []), *({"to": to, "find": find, "with": put, "maybe": True} for find, put in changes)]
    recipe["filled"] = True


BUCKSHOT = "{game}/Buckshot Roulette_windows/mods/asdfwyay-APBuckshot-*.zip!scripts/APClient.gd"
tell("Buckshot Roulette", BUCKSHOT, (r'(?m)^var slot: String = ""', 'var slot: String = "{name}"'), (r'(?m)^var hostname: String = "[^"]*"', 'var hostname: String = "{host}"'), (r'(?m)^var port: String = "[^"]*"', 'var port: String = "{port}"'))
tell("Brotato", "{game}/../../workshop/content/1942280/3369699033/RampagingHippy-Archipelago.zip!manifest.json",
     (r'(?s)("ap_server".*?"default": )"[^"]*"', '$1"{address}"'), (r'(?s)("ap_player".*?"default": )"[^"]*"', '$1"{name}"'))
tell("Nodebuster", "{game}/mods/NodebusterAP.zip!mod_main.gd", (r"(?m)^var local_server: String[ \t\r]*$", 'var local_server: String = "{address}"'), (r"(?m)^var local_name: String[ \t\r]*$", 'var local_name: String = "{name}"'))
for name in ("Noita", "Noita - Enemysanity"):
    tell(name, "{game}/mods/archipelago/init.lua", (r'(?m)^(\s*local host = )ModSettingGet\("archipelago.server_address"\)', '$1"{host}"'),
         (r'(?m)^(\s*local port = )ModSettingGet\("archipelago.server_port"\)', '$1"{port}"'), (r'(?m)^(\s*local slot_name = )(?:tostring\()?ModSettingGet\("archipelago.slot_name"\)+', '$1"{name}"'))
tell("Into the Breach", "{game}/mods/randomizer/scripts/ap/ap_ui.lua", (r'modApi:readProfileData\("server"\) or "[^"]*"', '"{address}"'), (r'modApi:readProfileData\("slot"\) or "[^"]*"', '"{name}"'))
tell("Clair Obscur Expedition 33", "{game}/Sandfall/Binaries/Win64/ue4ss/Mods/COE33AP/Scripts/main.lua", (r"(local hostStr = )[^\r\n]*", '$1"{host}"'), (r"(local portStr = )[^\r\n]*", '$1"{port}"'), (r"(local slotStr = )[^\r\n]*", '$1"{name}"'))
tell("Three Goblin Wobblin'", "{game}/WobblinGame/Binaries/Win64/ue4ss/Mods/RandomizerMod/Scripts/main.lua", (r"(host = )Address:Get\(\):ToString\(\)", '$1"{address}"'), (r"(slot = )SlotName:Get\(\):ToString\(\)", '$1"{name}"'))
tell("Look Outside", "{game}/js/plugins/LookOutsideAPClient.js", (r'ConfigManager\.slotName \|\| ""', '"{name}"'), (r'ConfigManager\.roomId \|\| ""', '"{address}"'))
tell("Spelunky 2", "{game}/Mods/Packs/Spelunky2-Archipelago/src/ap/Menu.lua", (r'(?m)^(\s*slotName = )""', '$1"{name}"'), (r'(?m)^(\s*serverIP = )"[^"]*"', '$1"{host}"'), (r'(?m)^(\s*serverPort = )"[^"]*"', '$1"{port}"'), (r"private\.(slotName|serverIP|serverPort) = loginData\.\w+", ""))
for name, to in (
    ("CrossCode", "{game}/assets/mods/CCMultiworldRandomizer-*.ccmod!mw-rando/plugin.js"),
    ("Alabaster Dawn", "{game}/mods/APClient.mod.zip!.js"),
    ("shapez", "{roaming}/shapez.io/mods/shapezipelago@*.js"),
):
    tell(name, to, (r"\A", "{connect_js}"))
# It's a part that its own download leaves out.
RECIPES["Horse Magnifier: The Full Horse"]["get"].append(get("=https://github.com/EmilyV99/GodotAP/archive/refs/tags/0.4.1.zip", ".*", "{game}/godot_ap", only="[^/]*/godot_ap/"))

for recipe in RECIPES.values():
    if recipe.get("type_in") and "{name}" in str(recipe.get("write", "")):
        recipe["filled"] = True
# A game that is a web page goes through a small server of ours, which has it connect to the right place.
for recipe in RECIPES.values():
    if recipe.get("type_in"):
        recipe["open"] = [["web", *step] if step[0].startswith("https://") or step[0].endswith(".html") else step for step in recipe.get("open", [])]
