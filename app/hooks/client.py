"""Opens a game's own Archipelago program for a game the player sets up from a guide."""
import sys

import frapelago_open

if __name__ == "__main__":
    name, address, patch = sys.argv[1:4]
    sys.argv = [sys.argv[0]]
    frapelago_open.open_connected(name, address, patch)
