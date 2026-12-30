"""Where the mods for Steam games remember where to connect, so that their boxes are filled in already. Each comes from the
mod's own code. `{unity}` is where a Unity game keeps what it remembers and `{by X*.dll}` is the folder that file is in."""
import json

BOXES = {}


def box(title, to, text, merge=False):
    BOXES[title] = [{"to": to, "text": text, **({"merge": True} if merge else {})}]


def bepinex(title, mod, section, **keys):
    """Settings of a BepInEx mod. The file has the mod's id for a name."""
    box(title, f"{{game}}/BepInEx/config/{mod}.cfg", f"[{section}]\n" + "".join(f"{name.replace('_', ' ')} = {value}\n" for name, value in keys.items()), True)


def melon(title, section, file="MelonPreferences", **keys):
    """The same for MelonLoader, where text is in quotes."""
    box(title, f"{{game}}/UserData/{file}.cfg", f"[{section}]\n" + "".join((f'"{name.replace("_", " ")}"' if "_" in name else name) + f" = {value}\n" for name, value in keys.items()), True)


def info(title, to, **keys):
    box(title, to, json.dumps(keys).replace('"{port}"', "{port}").replace("'{port}'", '"{port}"'), True)


ADDRESS, HOST, PORT, NAME = "{address}", "{host}", "{port}", "{name}"
TEXT = "'{port}'"  # where the port is text too

bepinex("A Dance Of Fire And Ice", "com.shotal.ADOFAI_AP", "ConnectionForm", pseudo=NAME, IP=HOST, Port=PORT)
for title, mod in (("A Difficult Game About Climbing", "GrabbingChecks"), ("Getting Over It with Bennett Foddy", "CheckingOverIt")):
    bepinex(title, "BlastSlimey." + mod, "General", ConnectionList="[{'slot':'{name}','addressPort':'{address}','password':''}]", ActiveSlot="0")
bepinex("Another Crab's Treasure", "ACTPlugins.Automagic.Archipelago", "Archipelago", Address=HOST, Port=PORT, Slot=NAME)
bepinex("Content Warning", "automagic.cw-archipelago", "Connection", Address=HOST, Port=PORT, Slot=NAME)
bepinex("Cult of the Lamb", "io.github.iancichy.archipelago-cultofthelamb", "Archipelago", SlotName=NAME, ServerName=HOST, Port=PORT)
bepinex("Deathbulge Battle of the Bands", "DeathbulgeArchipelagoClient", "Archipelago.Login", Adress=HOST, Port=PORT, Slot_Name=NAME)
bepinex("Dressmaker", "DressmakerArchipelago", "Connection", Server=ADDRESS, SlotName=NAME)
bepinex("DUSK", "flapjackretro.dusk.archipelago", "Archipelago", Server=ADDRESS, Slot=NAME)
bepinex("Grunn", "grunnchipelago.client", "Connection", Host=HOST, Port=PORT, Slot=NAME)
bepinex("holo8", "ArchipelagoHolo8", "General", ArchipelagoIP=ADDRESS, ArchipelagoSlotName=NAME)
bepinex("Homura-Hime", "com.homurahime.archipelago", "Archipelago", Server=ADDRESS, Slot=NAME)
bepinex("Jet Island", "JetIslandArchipelago", "Archipelago", Host=ADDRESS, SlotName=NAME)
bepinex("La-Mulana 2", "com.Crownmuri.Archipelago.LaMulana2", "Connection", Host=ADDRESS, SlotName=NAME)
bepinex("Lost But Found", "com.antigravity.lostbutfound.ap", "Archipelago", Server=HOST, Port=PORT, Slot=NAME)
bepinex("Once Upon a Katamari", "OnceUponAnArchipelago", "Archipelago", serverAddress=ADDRESS, slotName=NAME)
bepinex("Outward: Definitive Edition", "com.daemonarium.apoutward", "Archipelago", Host=HOST, Port=PORT, Slot=NAME)
bepinex("PEAK", "com.mickemoose.peak.ap", "Connection", Server=HOST, Port=PORT, Slot=NAME)
bepinex("Peaks of Yore", "com.c0der23.PeaksOfArchipelago", "Session", Username=NAME, ServerIP=ADDRESS)
bepinex("R.E.P.O", "Automagic.ArchipelagoREPO", "Connection", Address=HOST, Port=PORT, Slot_Name=NAME)
bepinex("Rhythm Doctor", "gg.archipelago.rhythmdoctor", "zzyLastConnected", Uri=ADDRESS, SlotName=NAME)
bepinex("Scritchy Scratchy", "com.yourname.scritchyscratchyap", "Connection", Host=HOST, Port=PORT, SlotName=NAME)
bepinex("SEUM: Speedrunners from Hell", "dev.seum.archipelago", "Archipelago", Host=ADDRESS, SlotName=NAME)
bepinex("Slime Rancher 2", "com.archipelago.slimerancher2", "Connection", Host=HOST, Port=PORT, SlotName=NAME)
bepinex("Streets of Rogue", "jmarcs.streetsofrogue.archipelago", "General.ArchipelagoData", Uri=ADDRESS, SlotName=NAME)
bepinex("Supermarket Simulator", "com.lemix028.supermarketsimulator.archipelago", "Archipelago", ServerUrl=ADDRESS, SlotName=NAME)
bepinex("TCG Card Shop Simulator", "TCG_AP_Client", "Connection", LastUsedIP=ADDRESS, LastUsedSlot=NAME)
bepinex("The Farmer Was Replaced", "TFWRArchipelago", "General", Archipelago_Url=HOST, Archipelago_Port=PORT, Username=NAME)
bepinex("TOEM: A Photo Adventure", "Archipelago.TOEM", "Archipelago", uri=ADDRESS, slotName=NAME)
bepinex("UNBEATABLE", "unbeatAP", "Other", IP=HOST, Port=PORT, Slot=NAME)
bepinex("Wizard of Legende", "com.skelrin.wolarchipelago", "Connection", Host=HOST, Port=PORT, SlotName=NAME)

melon("Pipistrello and the Cursed Yoyo", "Archipelago", Host='"{host}"', Port=PORT, Slot_Name='"{name}"')
melon("Plants vs. Zombies: Replanted", '"Archipelago Connection"', Host='"{address}"', SlotName='"{name}"')
melon("Schedule I", "Narcopelago", "Narcopelago", Host='"{host}"', Port=PORT, Category='"{name}"')  # that is the mod's name for the name
melon("SUPERHOT", "SuperhotArchipelago", Server='"{address}"', Slot='"{name}"')
melon("Yooka-Replaylee", "ArchipelagoConnection", server='"{host}"', port='"{port}"', name='"{name}"')

for title in ("Conbunn Cardboard", "Loddlenaut", "Placid Plastic Duck Simulator", "Poco", "Slime Rancher", "The WereCleaner", "Widget Inc"):
    info(title, "{game}/ApConnection.json", AddressPort=ADDRESS, SlotName=NAME)
for title in ("Casualties: Unknown (Scav Prototype Demo)", "Vampire Survivors"):
    box(title, "{game}/ApConnection.txt", "{address}\n\n{name}")
for title in ("Bits & Bops", "Melatonin"):
    info(title, "{game}/ArchipelagoSaves/connection_info.json", Server=ADDRESS, Slot=NAME, Password="")
for title in ("Muse Dash", "Everhood 2"):
    box(title, "{game}/UserData/ArchSaves/LastLogin.txt", "{address}\n{name}\n")
for title in ("Pikuniku", "Unfair Flips"):
    box(title, "{unity}/last_connection.txt", "{host}\n{port}\n{name}\n\n")
box("A Robot Named Fight!", "{game}/apconfig.xml", '<?xml version="1.0" encoding="utf-8"?>\n<ArchipelagoConfiguration>\n  <url>{address}</url>\n  <slot>{name}</slot>\n</ArchipelagoConfiguration>\n')
box("CloverPit", "{game}/BepInEx/config/AP_LOGIN/login.txt", "{address}\n{name}\n\n")
box("Fantastic Fist", "{roaming}/FantasticFistArchipelagoClient/Connection Info.txt", "{address}\n{name}\n")
box("PAC-MAN WORLD 2 Re-PAC", "{game}/UserData/ap_connection.ini", "domain={host}\nport={port}\nslot={name}\npassword=\n")
info("Corn Kidz 64", "{unity}/APConnInfo.json", HostName=ADDRESS, SlotName=NAME, Password="")
info("DORONKO WANKO", "{game}/AP.json", Url=ADDRESS, SlotName=NAME, Password="")
info("Duck Life 4", "{by DuckLife4Archipelago.dll}/lastconnection.json", Uri=ADDRESS, SlotName=NAME, Password="")
info("Here Comes Niko!", "{game}/BepInEx/plugins/APSavedSettings.json", Host=ADDRESS, SlotName=NAME, RememberMe=True)
info("Hexcells Infinite", "{game}/APInfo.json", host=HOST, port=TEXT, slot=NAME, password="")
info("Kindergarten 2", "{game}/ArchipelagoConnectionInfo.json", HostUrl=HOST, Port=PORT, SlotName=NAME, DeathLink=False, Password="")
info("Lil Gator Game", "{unity}/AP_Saves/lastConnection.txt", Uri=ADDRESS, SlotName=NAME, Password="")
info("Megabonk", "{by Bonkipelago*.dll}/Saves/bonkipelagoSettings.json", ServerHost=HOST, ServerPort=TEXT, SlotName=NAME)
info("NEO: The World Ends with You", "{game}/Mods/NeoTwewyArchipelago/NEOTwewyArchipelagoConfig.json", hostName=HOST, port=PORT, slotName=NAME)
info("Operation Octo", "{game}/Mods/config.json", serverAddress=HOST, serverPort=PORT, slotName=NAME, password="")
info("Rogue Legacy 2", "{game}/BepInEx/config/RL2Archipelago/connection-data.json", Hostname=HOST, Port=PORT, SlotName=NAME)
info("Sayonara Wild Hearts", "{game}/APInfo.json", hostname=HOST, port=PORT, slot=NAME, password="")
info("Smushi Come Home", "{unity}connection_info.json", Server=HOST, Port=TEXT, Slot=NAME, Password="")  # it leaves the / out
info("SUPERHOT: Mind Control Delete", "{by SUPERHOT_MCD_Archipelago.dll}/connection_info.json", hostname=HOST, port=TEXT, slot=NAME, password="")
info("Cyber Hook", "{game}/UserData/CyberHookAP/settings.json", Connection={"AutoConnect": True, "Server": HOST, "Port": PORT, "Slot": NAME})
