"""Creates the shared game. A few games are built from the player's own game file, so we say where those are first."""
import json
import sys

files = json.loads(sys.argv.pop(1))

import settings  # noqa: E402
settings.no_gui = True  # some add-ons ask for a file as soon as they load, even if nobody plays them
import frapelago_mend  # noqa: E402
import Generate  # noqa: E402
import Utils  # noqa: E402

Utils.init_logging("Generate")
import worlds  # noqa: E402, F401
frapelago_mend.settle()
players, seed = Generate.main()
for setting, file in files.items():
    group, name = setting.rsplit(".", 1)
    if group in settings.get_settings():
        setattr(settings.get_settings()[group], name, file)

from Main import main  # noqa: E402
main(players, seed)
