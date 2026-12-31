"""Runs one Archipelago game in its own process: python game.py ARGUMENTS FOR MULTISERVER, from Archipelago's folder.

Archipelago's own way of starting is fine at home. Here strangers can knock, so its log can't be allowed to fill the
disk, and a save must never be half written when the power goes or the disk is full.
"""
import asyncio
import logging
import os
import sys
import threading

sys.path.insert(0, os.getcwd())
import Utils  # noqa: E402

LINE = 1000  # characters
MOST = 8 * 1024 * 1024


class Short(logging.StreamHandler):
    """One short line for each thing that happens, starting over when the file gets big."""

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        return text if record.exc_info else " ".join(text[:LINE].splitlines())

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if os.fstat(self.stream.fileno()).st_size > MOST:
                os.ftruncate(self.stream.fileno(), 0)
        except OSError:
            pass  # not a file
        super().emit(record)


def init_logging(*_, loglevel="info", **__) -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=Utils.loglevel_mapping.get(loglevel, loglevel), handlers=[Short(sys.stdout)], format="%(message)s", force=True)


Utils.init_logging = init_logging
import MultiServer  # noqa: E402

write, saving = MultiServer.Context._save, threading.Lock()


def save(self, exit_save: bool = False) -> bool:
    with saving:
        real = self.save_filename
        self.save_filename = real + ".new"
        try:
            if not write(self, exit_save):
                return False
            with open(self.save_filename, "rb+") as file:
                os.fsync(file.fileno())
            os.replace(self.save_filename, real)
            return True
        except OSError as error:
            logging.error("couldn't save: %s", error)
            return False
        finally:
            self.save_filename = real


MultiServer.Context._save = save

if __name__ == "__main__":
    try:
        asyncio.run(MultiServer.main(MultiServer.parse_args()))
    except asyncio.CancelledError:
        pass
