#!/usr/bin/env bash
# Pack a private Python and Archipelago into app/runtime, so players never install either. Needs uv, git and dotnet.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(sed -n 's/^ARG ARCHIPELAGO=//p' ../server/Dockerfile)  # the server must be able to run what we create
rm -rf runtime/{python,archipelago,mono,mods,changer,.uv,runtime.*}
UV_PYTHON_INSTALL_DIR="$PWD/runtime/.uv" uv python install --no-bin 3.12
mv "$(find runtime/.uv -maxdepth 1 -name 'cpython-3.12.*' -type d | head -1)" runtime/python
rm -rf runtime/.uv
python=runtime/python/bin/python3; [ -f runtime/python/python.exe ] && python=runtime/python/python.exe
git clone -q --depth 1 --branch "$version" https://github.com/ArchipelagoMW/Archipelago runtime/archipelago
rm -rf runtime/archipelago/{.git,.github,test,WebHostLib}
extra=(); [ "$(uname -s)" = Linux ] && extra=(pysdl2-dll)  # for Linux games that expect SDL2 to be there
# Some games and older add-ons still import pkg_resources, which newer setuptools dropped.
uv pip install --python "$python" --break-system-packages --link-mode copy -r runtime/archipelago/requirements.txt 'setuptools<81' requests python-sat "${extra[@]}"
# What add-ons for GameCube and Wii games take discs apart with. The official Archipelago makes players add it by hand.
uv pip install --python "$python" --break-system-packages --link-mode copy psutil gcbrickwork==3.0.5 'disc-riider-py>=0.3.1' py-randomprime==1.31.1 ppc-asm==1.9.0 \
  'gclib[speedups] @ git+https://github.com/LagoLunatic/gclib.git@abae309e05a8de4c2642e903611e65b4b124e1ce'
for needs in runtime/archipelago/worlds/*/requirements.txt; do
  uv pip install --python "$python" --break-system-packages --link-mode copy -r "$needs" || { echo "::error::$needs didn't install"; exit 1; }
done
# Archipelago would try to build this part each time it starts, for which players lack the tools.
(cd runtime/archipelago && "../../$python" -m Cython.Build.Cythonize -b -i _speedups.pyx && rm -rf _speedups.pyx _speedups.pyxbld _speedups.c build)
for mod in mods/*/; do
  dotnet build -c Release -v q --nologo -o "runtime/mods/build" "$mod"
  mv "runtime/mods/build/Frapelago.dll" "runtime/mods/$(basename "$mod").dll"
  rm -rf runtime/mods/build
done
# Our own program for games whose mods normally need a mod manager. It's built from these two.
from=$(mktemp -d)
git clone -q --filter=blob:none https://github.com/OpenKH/OpenKh "$from/openkh"
git -C "$from/openkh" checkout -q 8623094673ff9bd1c685c34f1a6afd495f099326
git -C "$from/openkh" submodule update -q --init --depth 1 XeEngine.Tools.Public
cp tools/changer/Ionic.cs "$from/openkh/OpenKh.Egs/"
git clone -q https://github.com/TheMasterZelda/etrian-odyssey-1-archipelago-patcher "$from/etrian"
git -C "$from/etrian" checkout -q 502a5e33a0d6fa80c4857484c7501551a4d0a15f
sources=$from; command -v cygpath >/dev/null && sources=$(cygpath -m "$from")
dotnet publish -c Release -v q --nologo -o runtime/changer "-p:Sources=$sources" tools/changer
cp "$from/openkh/LICENSE" runtime/changer/OpenKH-licence.txt
cp "$from"/etrian/LICENSE* runtime/changer/etrian-licence.txt
rm -rf "$from" runtime/changer/*.pdb tools/changer/{bin,obj}
parts=(python archipelago mods changer)
if [ "$(uname -s)" = Linux ]; then tools/mono.sh; parts+=(mono); fi
find runtime -name __pycache__ -type d -prune -exec rm -rf {} +
echo "$version-$(git rev-parse --short HEAD)" > runtime/runtime.version
tar -C runtime -czf runtime/runtime.tar.gz "${parts[@]}"
du -sh runtime/*
