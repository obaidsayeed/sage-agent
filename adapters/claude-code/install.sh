#!/usr/bin/env bash
# Install SAGE into Claude Code at user scope by symlinking this adapter's
# agents and skills into ~/.claude, so edits in the repo take effect at once.
# Safe to re-run. Refuses to replace an existing non-symlink file.
set -euo pipefail
ADAPTER="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_HOME="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
mkdir -p "$CLAUDE_HOME/agents" "$CLAUDE_HOME/skills"

link() {  # link <source> <dest>
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    echo "SKIP $2 exists and is not a symlink; move it aside first" >&2; return 1
  fi
  ln -sfn "$1" "$2" && echo "linked $2 -> $1"
}

for f in "$ADAPTER"/.claude/agents/*.md; do
  link "$f" "$CLAUDE_HOME/agents/$(basename "$f")"
done
for d in "$ADAPTER"/.claude/skills/*/; do
  d="${d%/}"; link "$d" "$CLAUDE_HOME/skills/$(basename "$d")"
done
# Remove dead links to agents or skills that were removed from this adapter.
for l in "$CLAUDE_HOME"/agents/*.md "$CLAUDE_HOME"/skills/*; do
  if [ -L "$l" ] && [ ! -e "$l" ]; then
    case "$(readlink "$l")" in
      "$ADAPTER"/*) rm "$l" && echo "removed dead link $l" ;;
    esac
  fi
done
echo "Done. Start SAGE with: claude --agent sage"
