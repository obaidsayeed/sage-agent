#!/bin/bash
# Download pinned releases, each into its own empty folder, and check SHA-256.
set -u
D=~/.local/share/sage-apps/downloads
mkdir -p "$D"
GH=https://github.com
fetch() { # name url sha256
  local n=$1 u=$2 s=$3 f
  f="$D/$n/$(basename "$u")"
  mkdir -p "$D/$n"
  if [ ! -f "$f" ] || ! echo "$s  $f" | shasum -a 256 -c --status; then
    curl -fsSL --retry 5 --retry-all-errors -C - -o "$f" "$u" || { echo "FAIL download $n $u"; return; }
  fi
  if echo "$s  $f" | shasum -a 256 -c --status; then echo "OK   $n $(basename "$f")"; else echo "BAD  $n $(basename "$f") got $(shasum -a 256 "$f" | cut -c1-16)"; fi
}
side() { # name url (small signature/checksum files, no pinned hash)
  mkdir -p "$D/$1"; curl -fsSL --retry 3 -o "$D/$1/$(basename "$2")" "$2" || echo "FAIL side $1 $2"
}
for p in photocraft:v0.23.1:0.23.1:a6ecdc6d4add02881642bda0a0b191b4974118651f2ec5641dc71b2c3ff4b752 \
         wordcraft:v0.19.1:0.19.1:f008db7e1dd3f81a4f9ba65d34358ed4da8e30ebf9191258bef3f7be2cc32c53 \
         filmcraft:v0.21.0:0.21.0:edabb29c2e2ff310e34fde6507283d2f56bda784231ac487719c2f755bfe0085 \
         cadcraft:v0.21.0:0.21.0:18419d96cc384c04c1939c35e3e73fd1958f195440a36d67004469122ff4b202; do
  IFS=: read n tag ver sha <<<"$p"
  base=$GH/storytold/$n/releases/download/$tag
  for x in SHA256SUMS.txt SHA256SUMS.txt.asc release-signing-key.asc; do side $n "$base/$x"; done
  fetch $n "$base/$n-cli-$ver-macos-universal.zip" $sha
done
side solidcraft $GH/tangency-labs/solidcraft/releases/download/v0.54.1/SHA256SUMS.txt
fetch solidcraft $GH/tangency-labs/solidcraft/releases/download/v0.54.1/solidcraft-cli-0.54.1-macos-universal.zip 447eb6fd9fd2a4df44682a64aee8d5ec7191cc817c38e9c2d150d04ace2142c4
fetch imagemagick $GH/ImageMagick/ImageMagick/releases/download/7.1.2-36/ImageMagick-7.1.2-36-portable-Q16-HDRI-macos-arm64.tar.xz 224157488f2863a834c979607fe6666d749075279c12a2d01c41917d4acd561e
side shotcut $GH/mltframework/shotcut/releases/download/v26.11.15/sha256sums.txt
fetch shotcut $GH/mltframework/shotcut/releases/download/v26.11.15/shotcut-macos-26.11.15.dmg 664c6ea4195d58dbf3fd43f3d74ae46d59b6310f9ac628d5e70a8e2786a4f80b
LO=https://download.documentfoundation.org/libreoffice/stable/26.8.3/mac/aarch64/LibreOffice_26.8.3_MacOS_aarch64.dmg
side libreoffice "$LO.asc"
fetch libreoffice "$LO" 66524a2350123ab7dfd48c76be86f3e8e371fb2e2acb606cd0e734e9aa455454
fetch kicad $GH/KiCad/kicad-source-mirror/releases/download/10.0.8/kicad-unified-universal-10.0.8.dmg 501d3e2933a385f1833497469f55326662df7e5d40401239826c40d6fa583f16
echo DONE
