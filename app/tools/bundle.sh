#!/usr/bin/env bash
# Pack a private Python and Archipelago into app/runtime, so players never install either. Needs uv, git and dotnet.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(sed -n 's/^ARG ARCHIPELAGO=//p' ../server/Dockerfile)  # the server must be able to run what we create
rm -rf runtime/{python,archipelago,mono,mods,.uv,runtime.*}
UV_PYTHON_INSTALL_DIR="$PWD/runtime/.uv" uv python install --no-bin 3.12
mv "$(find runtime/.uv -maxdepth 1 -name 'cpython-3.12.*' -type d | head -1)" runtime/python
rm -rf runtime/.uv
python=runtime/python/bin/python3; [ -f runtime/python/python.exe ] && python=runtime/python/python.exe
git clone -q --depth 1 --branch "$version" https://github.com/ArchipelagoMW/Archipelago runtime/archipelago
rm -rf runtime/archipelago/{.git,.github,test,WebHostLib}
extra=(); [ "$(uname -s)" = Linux ] && extra=(pysdl2-dll)  # for Linux games that expect SDL2 to be there
# Some games and older add-ons still import pkg_resources, which newer setuptools dropped.
uv pip install --python "$python" --break-system-packages --link-mode copy -r runtime/archipelago/requirements.txt 'setuptools<81' requests "${extra[@]}"
# What add-ons for GameCube and Wii games take discs apart with. The official Archipelago makes players add it by hand.
uv pip install --python "$python" --break-system-packages --link-mode copy psutil gcbrickwork==3.0.5 'disc-riider-py>=0.3.1' py-randomprime==1.31.1 ppc-asm==1.9.0 \
  'gclib[speedups] @ git+https://github.com/LagoLunatic/gclib.git@abae309e05a8de4c2642e903611e65b4b124e1ce'
for needs in runtime/archipelago/worlds/*/requirements.txt; do
  uv pip install --python "$python" --break-system-packages --link-mode copy -r "$needs" || { echo "::error::$needs didn't install"; exit 1; }
done
for mod in mods/*/; do
  dotnet build -c Release -v q --nologo -o "runtime/mods/build" "$mod"
  mv "runtime/mods/build/Frapelago.dll" "runtime/mods/$(basename "$mod").dll"
  rm -rf runtime/mods/build
done
parts=(python archipelago mods)
if [ "$(uname -s)" = Linux ]; then tools/mono.sh; parts+=(mono); fi
find runtime -name __pycache__ -type d -prune -exec rm -rf {} +
echo "$version-$(git rev-parse --short HEAD)" > runtime/runtime.version
tar -C runtime -czf runtime/runtime.tar.gz "${parts[@]}"
du -sh runtime/*
