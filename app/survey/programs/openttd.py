"""Keeps OpenTTD and the shared game in touch. The game speaks one line at a time over a pipe, which its author wrote down
in docs/ap_pipe_protocol.md. Usage: openttd.py ARCHIPELAGO GAME.EXE NAME ADDRESS"""
import asyncio
import ctypes
import json
import os
import subprocess
import sys
import urllib.parse

ap, program, name, address = sys.argv[1:5]
os.chdir(ap)
sys.path.insert(0, ap)
import frapelago_open  # noqa: E402

frapelago_open.load()
import Utils  # noqa: E402
from CommonClient import CommonContext, gui_enabled, server_loop  # noqa: E402
from NetUtils import ClientStatus  # noqa: E402

GAME = "OpenTTD"
# News in the game is for what players say, and for what happens to this player.
QUIET = {"ItemSend", "ItemCheat", "Hint", "Countdown", "Tutorial", "TagsChanged"}


class Pipe:
    def __init__(self, name):
        self.system = ctypes.WinDLL("kernel32", use_last_error=True)
        self.system.CreateNamedPipeW.restype = ctypes.c_void_p
        both_ways, bytes_only = 3, 0
        self.handle = ctypes.c_void_p(self.system.CreateNamedPipeW("\\\\.\\pipe\\" + name, both_ways, bytes_only, 1, 1 << 20, 1 << 20, 0, None))
        if self.handle.value == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())

    def wait(self):
        connected_already = 535
        if not self.system.ConnectNamedPipe(self.handle, None) and ctypes.get_last_error() != connected_already:
            raise ctypes.WinError(ctypes.get_last_error())

    def read(self):
        """What is there now. None once the game is gone."""
        waiting, done = ctypes.c_ulong(), ctypes.c_ulong()
        if not self.system.PeekNamedPipe(self.handle, None, 0, None, ctypes.byref(waiting), None):
            return None
        if not waiting.value:
            return b""
        into = ctypes.create_string_buffer(waiting.value)
        self.system.ReadFile(self.handle, into, waiting.value, ctypes.byref(done), None)
        return into.raw[:done.value]

    def write(self, bytes):
        done = ctypes.c_ulong()
        self.system.WriteFile(self.handle, bytes, len(bytes), ctypes.byref(done), None)


class Context(CommonContext):
    game, items_handling, want_slot_data, tags = GAME, 0b111, True, {"AP"}

    def __init__(self, pipe):
        super().__init__(urllib.parse.quote(name) + ":@" + address, None)
        self.auth, self.pipe, self.told, self.slot_data, self.greeted, self.sent_slot, self.given, self.seed = name, pipe, b"", None, False, False, 0, ""

    async def server_auth(self, password_requested=False):
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        self.auth = name
        await self.send_connect()

    def tell(self, what, text=""):
        if self.greeted:
            self.pipe.write((what + ":" + str(text).replace("\r", " ").replace("\n", " ") + "\n").encode())

    def label(self, location):
        return self.location_names.lookup_in_game(location, GAME)

    def catch_up(self):
        """Everything the game has to know, in the order it wants it."""
        if not self.greeted or self.slot_data is None:
            return
        if not self.sent_slot:  # a second time would undo what the game knows about its missions
            self.tell("SEED", self.seed)
            self.tell("SLOTDATA", json.dumps(self.slot_data, separators=(",", ":")))
            self.sent_slot = True
        self.tell("LOCCOUNT", len(self.missing_locations | self.checked_locations))
        self.tell("CHECKED", ",".join(self.label(i) for i in self.checked_locations))
        self.tell("STATE", 2)
        self.hand_out()

    def hand_out(self):
        if self.sent_slot:
            for index in range(self.given, len(self.items_received)):
                self.tell("ITEM", f"{self.items_received[index].item}:{index:d}")
            self.given = len(self.items_received)

    def on_package(self, cmd, args):
        super().on_package(cmd, args)
        if cmd == "RoomInfo":
            self.seed = args["seed_name"]
        elif cmd == "Connected":
            self.slot_data, self.given = args["slot_data"], 0
            if self.slot_data.get("death_link"):
                asyncio.create_task(self.update_death_link(True))
            self.catch_up()
        elif cmd == "ReceivedItems":
            self.given = min(self.given, args["index"])
            self.hand_out()
        elif cmd == "RoomUpdate" and args.get("checked_locations"):
            self.tell("CHECKED", ",".join(self.label(i) for i in args["checked_locations"]))
        elif cmd == "LocationInfo":
            for item in args["locations"]:
                self.tell("HINT", f"{self.label(item.location)}:{self.player_names[item.player]}")

    def on_print_json(self, args):
        super().on_print_json(args)
        if args.get("type") not in QUIET:
            self.tell("PRINT", "".join(part.get("text", "") for part in args["data"] if not part.get("type")) or "")

    def on_deathlink(self, data):
        super().on_deathlink(data)
        self.tell("DEATHLINK", data.get("cause") or "Death Link")

    async def connection_closed(self):
        await super().connection_closed()
        self.tell("STATE", 0)

    async def heard(self, line):
        what, _, text = line.partition(":")
        if what == "GRFEND":
            self.greeted = True
            self.catch_up()
        elif what in ("CHECK", "CHECKNAME"):
            known = {self.label(i): i for i in self.missing_locations}
            found = int(text) if what == "CHECK" and text.isdigit() else known.get(text)
            if found is not None:
                await self.check_locations([found])
        elif what == "GOAL":
            self.finished_game = True
            await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
        elif what == "DEATH" and "DeathLink" in self.tags:
            await self.send_death(text)
        elif what == "SAY":
            await self.send_msgs([{"cmd": "Say", "text": text}])
        elif what == "SCOUT":
            shop = [i for i in self.missing_locations if self.label(i).startswith("Shop_Purchase_")]
            if shop:
                await self.send_msgs([{"cmd": "LocationScouts", "locations": shop, "create_as_hint": 0}])

    async def listen(self):
        await asyncio.get_running_loop().run_in_executor(None, self.pipe.wait)
        while (new := self.pipe.read()) is not None:
            self.told += new
            *lines, self.told = self.told.split(b"\n")
            for line in lines:
                await self.heard(line.decode(errors="replace").rstrip("\r"))
            await asyncio.sleep(0.05)


async def main(make_pipe=Pipe):
    Utils.init_logging("OpenTTDClient")
    at = f"frapelago_{os.getpid()}"
    context = Context(make_pipe(at))
    context.server_task = asyncio.create_task(server_loop(context), name="server loop")
    if gui_enabled:
        context.run_gui()
    context.run_cli()
    game = subprocess.Popen([program, "-ap-pipe", at], cwd=os.path.dirname(program))
    listening = asyncio.create_task(context.listen())
    await asyncio.wait([asyncio.create_task(context.exit_event.wait()), asyncio.create_task(asyncio.to_thread(game.wait))], return_when=asyncio.FIRST_COMPLETED)
    listening.cancel()
    await context.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
