# Claude Code adapter

## Recommended: user-scope install (SAGE available everywhere, opt-in)

```sh
./adapters/claude-code/install.sh      # symlinks agents + skill into ~/.claude
claude --agent sage                    # start a SAGE session in any project
```

`install.sh` symlinks `.claude/agents/*.md` into `~/.claude/agents/` and
`.claude/skills/*/` into `~/.claude/skills/`, so edits in this repository take
effect in the next session. It refuses to replace existing non-symlink files.
A plain `claude` session is unaffected; to make every session SAGE, set
`"agent": "sage"` in settings instead.

SAGE must run as the **main session** (`--agent sage`) to orchestrate. The
`sage.md` prompt replaces Claude Code's default system prompt, so it is
self-contained; keep it in sync with the repository's `AGENTS.md`.

### MCP servers (user scope)

```sh
R=/absolute/path/to/sage-agent
claude mcp add --scope user rea -- npx -y rea-agents@6.7.0 mcp
claude mcp add --scope user figcraft -- /absolute/path/to/figcraft-cli mcp \
  --automation-read-root $R/figcraft-input --automation-write-root $R/figcraft-output
claude mcp add --scope user genesis-recall -- python3 $R/recall.py mcp
claude mcp add --scope user --transport http reactiveResume http://127.0.0.1:39176/mcp
```

Then authenticate Reactive Resume once with `/mcp` inside Claude Code. The
repository's root `.mcp.json` uses a Copilot-only `tools` key on
`reactiveResume`, which Claude Code rejects (that one entry is skipped);
the user-scope entry above is the one Claude Code uses.

## Alternative: per-project install

1. Copy the repository's `AGENTS.md` and this adapter's `CLAUDE.md` to the
   target workspace root (`CLAUDE.md` imports `AGENTS.md`).
2. Copy `.claude/agents/` and `.claude/skills/` into the workspace's `.claude/`.

## Workers and tool access

| Agent | Tools |
| --- | --- |
| `sage` | All (main-session orchestrator) |
| `sage-scout`, `sage-verifier` | Read, Grep, Glob |
| `sage-implementer` | Read, Edit, Write, Grep, Glob, Bash |
| `sage-rea-analyst` | Read, Grep, Glob, `mcp__rea__*` |
| `sage-figcraft-designer` | 14 explicit `mcp__figcraft__*` tools |
| `sage-resume-job-analyst` | Files, Bash, WebSearch/WebFetch, 7 `mcp__reactiveResume__*` tools; preloads `sage-job-application` |

## Known differences from the VS Code adapter

- No interactive browser for the resume worker; WebFetch sees static HTML only.
- Genesis Recall does not yet index Claude Code transcripts.
- REA's tool suite includes runtime instrumentation (Frida, GDB, ADB); the REA
  analyst is read-only by instruction, not by tool restriction.

Docs: [subagents](https://code.claude.com/docs/en/sub-agents),
[MCP](https://code.claude.com/docs/en/mcp),
[skills](https://code.claude.com/docs/en/skills).
