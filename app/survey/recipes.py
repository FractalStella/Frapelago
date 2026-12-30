"""What it takes to set up each game that needs more than its add-on: read from every author's guide and code, one by one.

A recipe starts from what the survey found (the game's number in Steam, its Archipelago program, its guide) and adds the
rest. `core/src/games.rs` explains the parts."""

RECIPES = {}
ONLY_WINDOWS = dict(windows_only=True)


def add(name, **recipe):
    assert name not in RECIPES, name
    RECIPES[name] = recipe


def get(repo, file, to, **more):
    return {"repo": repo, "file": file, "to": to, **more}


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
add("Sternly Worded Adventures", get=[get("ChaoskillerSR/Sternly-Worded-Peninsula", r"Archipelago\.zip", "{roaming}/SternlyWordedAdventures/mods")], open=[["steam"]],
    change=[], once="In the game, open the Almanac, press Mods, and turn on Archipelago.")
