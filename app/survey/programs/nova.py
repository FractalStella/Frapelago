"""Has the player make their Final Fantasy XIII game, one window after another. Its own programs do the work."""
import os
import subprocess
import sys

own, unpacked, nova, randomizer = sys.argv[1:]


def run(program):
    subprocess.run([program], cwd=os.path.dirname(program))


if not os.path.exists(unpacked):
    run(nova)
packs = os.path.join(own, "packs")
if not (os.path.isdir(packs) and any(n.endswith(".ncmp") for n in os.listdir(packs))):
    run(os.path.join(own, randomizer))
if os.path.isdir(packs) and any(n.endswith(".ncmp") for n in os.listdir(packs)):
    run(nova)
    open(os.path.join(own, "made.txt"), "w").close()
