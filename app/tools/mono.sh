#!/usr/bin/env bash
# Pack what BizHawk needs on Linux into runtime/mono, so players don't have to install Mono. Needs Debian or Ubuntu.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
apt=(apt-get -o Dir::State::status=/dev/null)  # as if nothing were installed, whatever this PC already has
packages=$("${apt[@]}" install -s --no-install-recommends \
  mono-runtime mono-devel libgdiplus libopenal1 liblua5.4-0 | awk '/^Inst/ {print $2}')
# Only these. The rest comes with every Linux desktop, and our own copies of it could clash with the player's.
ours='mono|gdiplus|openal|sndio|lua5\.4|tiff|jpeg|gif|exif|webp|sharpyuv|jbig|deflate|lerc|bsd|md[0-9.]'
packages=$(grep -E "^(lib)?($ours)" <<< "$packages")
(cd "$work" && "${apt[@]}" download -q $packages > /dev/null)
for package in "$work"/*.deb; do dpkg-deb --fsys-tarfile "$package" | tar -x -C "$work" ./usr ./etc 2> /dev/null || true; done
rm -rf runtime/mono; mkdir -p runtime/mono/{bin,lib/mono,etc}
cp -L "$work/usr/bin/mono-sgen" runtime/mono/bin/mono
cp -r "$work/etc/mono" runtime/mono/etc/
cp -rL "$work/usr/lib/mono/4.5" runtime/mono/lib/mono/  # Mono finds its parts by where they are from its program
find "$work" -name '*.so*' | grep -iE "/lib($ours)[^/]*$" | while read -r library; do
  name=$(objdump -p "$library" | awk '/SONAME/ {print $2}'); cp -L "$library" "runtime/mono/lib/$(basename "$library")"
  [ -z "$name" ] || [ "$(basename "$library")" = "$name" ] || [ "${library%.so}" != "$library" ] || rm "runtime/mono/lib/$(basename "$library")"
done
mkdir runtime/mono/licences; for d in "$work"/usr/share/doc/*/copyright; do cp -L "$d" "runtime/mono/licences/$(basename "$(dirname "$d")").txt" 2> /dev/null || true; done
find runtime/mono/lib/mono/4.5 -name '*.exe' -delete
ldd runtime/mono/bin/mono runtime/mono/lib/*.so* | grep 'not found' | grep -vE "lib($ours)" && exit 1 || true
