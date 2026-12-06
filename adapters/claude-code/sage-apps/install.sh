#!/bin/bash
# Install the pinned media/office/CAD tools for the SAGE photo, video, office,
# CAD and PCB workers. Run fetch.sh first: it downloads every file and checks
# its SHA-256. This script does not use Homebrew and needs no admin password.
#   CLIs   -> ~/.local/share/sage-apps/<tool>-<version>/, linked in ~/.local/bin
#   apps   -> ~/Applications (Shotcut, LibreOffice, KiCad)
#   Python -> ~/.local/share/sage-apps/build123d-0.13.0 (uv venv)
# Safe to re-run.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
A=~/.local/share/sage-apps; D=$A/downloads; BIN=~/.local/bin
R=~/Projects/sage-agent   # repository with the input/output folders
mkdir -p "$BIN" ~/Applications

for p in photocraft:0.23.1 wordcraft:0.19.1 filmcraft:0.21.0 cadcraft:0.21.0 solidcraft:0.54.1; do
  n=${p%%:*}; v=${p#*:}; z=$D/$n/$n-cli-$v-macos-universal.zip
  [ -f "$z" ] || { echo "missing $z (run fetch.sh)"; continue; }
  mkdir -p "$A/$n-$v" && unzip -q -o "$z" -d "$A/$n-$v"
  b=$A/$n-$v/$n-cli-$v-macos-universal/$n-cli
  codesign --verify --strict "$b" && ln -sfn "$b" "$BIN/$n-cli" && echo "linked $n-cli $v"
done

IM=$A/imagemagick-7.1.2-36
mkdir -p "$IM" && tar xJf $D/imagemagick/ImageMagick-7.1.2-36-portable-Q16-HDRI-macos-arm64.tar.xz -C "$IM"
cp "$HERE/magick-fonts.conf" "$IM/fonts.conf"
rm -f "$BIN/magick"; install -m 755 "$HERE/magick" "$BIN/magick"; echo "installed magick wrapper"

app() {  # app <dmg> <App name>
  local mp; mp=$(mktemp -d)
  hdiutil attach -nobrowse -readonly -mountpoint "$mp" "$1" -quiet
  [ -e ~/Applications/"$2" ] && chmod -R u+w ~/Applications/"$2"   # undo the KiCad guard below
  rm -rf ~/Applications/"$2"; ditto "$mp/$2" ~/Applications/"$2"
  hdiutil detach "$mp" -quiet
  local t=~/Applications/"$2"; [ -d "$t/Contents" ] || t="$t/$2.app"   # KiCad is a folder of apps
  if spctl -a "$t"; then echo "installed $2 (notarized)"; else echo "WARNING: $t is not notarized"; return 1; fi
}
app $D/shotcut/shotcut-macos-26.11.15.dmg Shotcut.app
app $D/libreoffice/LibreOffice_26.8.3_MacOS_aarch64.dmg LibreOffice.app
if [ -f $D/kicad/kicad-unified-universal-10.0.8.dmg ]; then   # 1.3 GB download, 4.8 GB installed
  app $D/kicad/kicad-unified-universal-10.0.8.dmg KiCad
  mp=$(mktemp -d); hdiutil attach -nobrowse -readonly -mountpoint "$mp" $D/kicad/kicad-unified-universal-10.0.8.dmg -quiet
  mkdir -p $A/kicad-10.0.8 && ditto "$mp/demos" $A/kicad-10.0.8/demos; hdiutil detach "$mp" -quiet
  # Guard: the bundled Python writes __pycache__ into the app and breaks its
  # code signature. Read-only folders stop that (folder modes are not sealed).
  find ~/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework -type d -exec chmod a-w {} +
  codesign --verify --deep --strict ~/Applications/KiCad/KiCad.app && echo "KiCad seal valid"
fi

V=$A/build123d-0.13.0
[ -x "$V/bin/python" ] || uv venv -q --python 3.12 "$V"
uv pip install -q --python "$V/bin/python" "build123d==0.13.0"
mkdir -p "$A/templates" && cp -R "$HERE/templates/." "$A/templates/"

mkdir -p $R/photocraft-input $R/photocraft-output $R/cad-input $R/cad-output $R/video-output $R/office-input $R/office-output $R/pcb-output
cat <<EOF
Done. Register the confined MCP servers (user scope):
  claude mcp add --scope user photocraft -- $BIN/photocraft-cli mcp --automation-read-root $R/photocraft-input --automation-read-root $R/photocraft-output --automation-write-root $R/photocraft-output
  claude mcp add --scope user solidcraft -- $BIN/solidcraft-cli mcp --headless --all-tools --allow-path $R/cad-input --allow-path $R/cad-output --require-allow-path
  claude mcp add --scope user cadcraft -- $BIN/cadcraft-cli mcp --automation-read-root $R/cad-input --automation-write-root $R/cad-output
  claude mcp add --scope user wordcraft -- $BIN/wordcraft-cli mcp --automation-read-root $R/office-input --automation-write-root $R/office-output
EOF
