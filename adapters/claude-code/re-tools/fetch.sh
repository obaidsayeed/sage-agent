#!/usr/bin/env bash
# Download pinned RE tool releases and verify their GitHub-published SHA-256 digests.
set -euo pipefail
DL=~/.local/share/re-tools/downloads; cd $DL
get(){ # repo tag asset
  local d; d=$(gh api repos/$1/releases/tags/$2 --jq ".assets[] | select(.name==\"$3\") | .digest")
  [ -f "$3" ] || gh release download "$2" -R "$1" -p "$3" -D .
  local h; h="sha256:$(shasum -a 256 "$3" | cut -d' ' -f1)"
  if [ -n "$d" ] && [ "$d" != "null" ]; then [ "$d" = "$h" ] && echo "OK   $3 $h" || { echo "BAD  $3 expected $d got $h"; exit 1; }; else echo "NODIGEST $3 $h"; fi
}
get NationalSecurityAgency/ghidra Ghidra_12.1.4_build ghidra_12.1.4_PUBLIC_20260921.zip
get rizinorg/rizin v0.9.1 rizin-macos-v0.9.1.pkg
get WebAssembly/wabt 1.0.42 wabt-1.0.42-macos-arm64.tar.gz
get skylot/jadx v1.5.7 jadx-1.5.7.zip
get iBotPeaches/Apktool v3.0.3 apktool_3.0.3.jar
get 1013503897/jadx-headless-mcp v0.7.1 jadx-headless-mcp-0.7.1-all.jar
