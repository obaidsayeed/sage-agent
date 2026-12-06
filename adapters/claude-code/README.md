# Claude Code adapter

## Recommended: user-scope install (SAGE available everywhere, opt-in)

```sh
./adapters/claude-code/install.sh      # symlinks agents + skills into ~/.claude
claude --agent sage                    # start a SAGE session in any project
```

`install.sh` symlinks `.claude/agents/*.md` into `~/.claude/agents/` and
`.claude/skills/*/` into `~/.claude/skills/`, so edits in this repository take
effect in the next session. It refuses to replace existing non-symlink files.
A plain `claude` session is unaffected; to make every session SAGE, set
`"agent": "sage"` in settings instead.

SAGE runs as the **main session** (`--agent sage`) so it can converse with
you and delegate to workers. (Subagents can also spawn subagents in Claude
Code, but SAGE workers cannot, because none lists the Agent tool.) The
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
# confined servers for the CAD, photo, and office workers (see "Media, office, and CAD tools")
claude mcp add --scope user photocraft -- ~/.local/bin/photocraft-cli mcp \
  --automation-read-root $R/photocraft-input --automation-read-root $R/photocraft-output \
  --automation-write-root $R/photocraft-output
claude mcp add --scope user solidcraft -- ~/.local/bin/solidcraft-cli mcp --headless --all-tools \
  --allow-path $R/cad-input --allow-path $R/cad-output --require-allow-path
claude mcp add --scope user cadcraft -- ~/.local/bin/cadcraft-cli mcp \
  --automation-read-root $R/cad-input --automation-write-root $R/cad-output
claude mcp add --scope user wordcraft -- ~/.local/bin/wordcraft-cli mcp \
  --automation-read-root $R/office-input --automation-write-root $R/office-output
```

Then authenticate Reactive Resume once with `/mcp` inside Claude Code. The
repository's root `.mcp.json` uses a Copilot-only `tools` key on
`reactiveResume`, which Claude Code rejects (that one entry is skipped);
the user-scope entry above is the one Claude Code uses.

## Alternative: per-project install

1. Copy the repository's `AGENTS.md` and this adapter's `CLAUDE.md` to the
   target workspace root (`CLAUDE.md` imports `AGENTS.md`).
2. Copy `.claude/agents/` and `.claude/skills/` into the workspace's `.claude/`
   with `cp -RL` (the skill's schema file is a symlink that must be resolved).

## Workers and tool access

| Agent | Tools |
| --- | --- |
| `sage` | All (main-session orchestrator) |
| `sage-scout`, `sage-verifier` | Read, Grep, Glob |
| `sage-graph-analyst` | Bash, Read, Grep, Glob; needs the `graphify` CLI (`uv tool install graphifyy`) |
| `sage-implementer` | Read, Edit, Write, Bash (Grep/Glob listed; this Claude Code build folds them into Bash) |
| `sage-rea-analyst` | Read, Grep, Glob, ToolSearch, Skill, `mcp__rea__*`; Bash (`jq` on saved results and `sage-cm` only) and Write (`sage-cm` scripts only), by instruction |
| `sage-figcraft-designer` | 14 explicit `mcp__figcraft__*` tools |
| `sage-forma-modeler` | Bash, Read, Write, Glob; needs the `forma` CLI 0.4.2 on `PATH` (built from `wrong-nebula/forma` commit `2d6fa78`); preloads `sage-forma` |
| `sage-cad-engineer` | Bash, Read, Write, Glob, 21 explicit `mcp__solidcraft__*` tools, 12 `mcp__cadcraft__*` tools; needs build123d 0.13.0, SolidCraft 0.54.1, CADCraft 0.21.0; preloads `sage-build123d`, `sage-solidcraft`, and `sage-cadcraft` |
| `sage-photo-editor` | Bash, Read, Glob, 18 explicit `mcp__photocraft__*` tools (no bridge/UI tools); needs PhotoCraft 0.23.1 and the `magick` wrapper; preloads `sage-photocraft` and `sage-imagemagick` |
| `sage-video-editor` | Bash, Read, Write, Glob; needs ffmpeg 8.0.1 (Homebrew), Shotcut 26.11.15 (`melt` 7.43.0), FilmCraft 0.21.0; preloads `sage-video-tools` |
| `sage-office-editor` | Bash, Read, Write, Glob, 13 explicit `mcp__wordcraft__*` tools (no UI tools); needs WordCraft 0.19.1 and LibreOffice 26.8.3; preloads `sage-libreoffice` and `sage-wordcraft` |
| `sage-pcb-designer` | Bash, Read, Write, Glob; needs KiCad 10.0.8 in `~/Applications/KiCad` (`kicad-cli` and the bundled `pcbnew` Python); preloads `sage-kicad` |
| `sage-resume-job-analyst` | Files, Bash, WebSearch/WebFetch, 7 `mcp__reactiveResume__*` tools; preloads `sage-job-application` |
| `sage-unslop-designer` | Read, Edit, Write, Glob, Grep, Bash, Skill; preloads `unslop:unslop` from the `unslop@heydamir` plugin |
| `sage-comfyui-generator` | Bash, Read, Write, Glob; needs Comfy Desktop open (ComfyUI 0.47.x on `127.0.0.1:8188`) and installed models in `~/ComfyUI-Shared/models`; preloads `sage-comfyui` |
| `sage-web-crawler` | Bash, Read, Write, Glob; needs Scrapy 2.20 (`uv tool install scrapy --with scrapy-playwright`) and Obscura 0.2.x; preloads `sage-scrapy` and `sage-obscura` |
| `sage-browser-tester` | Bash, Read, Write, Glob; needs `playwright-cli` 0.1.x (`npm install -g @playwright/cli`), Python Playwright 1.62 (pyenv 3.11.9), and Obscura 0.2.x (`brew install obscura`); preloads `sage-playwright` and `sage-obscura` |

### Skills

Tool know-how (commands, known problems, checks) is in skills in
`.claude/skills/`. The workers above preload the skills of their tools. SAGE
also loads a skill directly for a small task. These skills have no worker,
and SAGE uses them directly:

| Skill | Needs |
| --- | --- |
| `sage-openproject` | a local OpenProject 18 at `http://localhost:8090` and a token in `~/.sage/openproject/api-token` |
| `sage-chatwoot` | a local Chatwoot 4.20 at `http://localhost:3010`, a token in `~/.sage/chatwoot/api-token`, and the account id in `~/.sage/chatwoot/account-id` |
| `sage-voice-studio` | the VoiceStudio desktop app 0.5.x open (backend at `http://127.0.0.1:3900`) |
| `sage-cap` | the Cap app 0.6.x (`/Applications/Cap.app/Contents/MacOS/cap-cli`) and Screen Recording permission for the terminal app |

When SAGE uses a skill directly, the worker's `tools:` limit does not apply.
The skill's rules (tools, folders, approvals) apply by instruction only.
`install.sh` also removes dead links to agents or skills that were removed
from this adapter.

## Known differences from the VS Code adapter

- No interactive browser for the resume worker; WebFetch sees static HTML only.
- Genesis Recall indexes Claude Code transcripts from `~/.claude/projects`
  (main chain only; subagent files and `/tmp` scratch projects are skipped)
  and stores one checkpoint for each session, read with `recall_checkpoint`.
- FigCraft is registered globally with roots inside this repository, so
  designs from any project land in `figcraft-output/`.
- REA's tool suite includes runtime instrumentation (Frida, GDB, ADB); the REA
  analyst is read-only by instruction, not by tool restriction.
- The graph analyst has Bash so it can run `graphify`; it too is read-only by
  instruction. It runs with `GRAPHIFY_BACKEND=none` and `--code-only`, and
  writes graphs to `~/.cache/sage-graphs/`. The VS Code and Codex adapters do
  not have this worker yet.
- The Forma modeler has Bash so it can run `forma`; it is limited to the CLI
  and its output folder by instruction, not by tool restriction. Unless the
  parent names a folder, outputs go to `forma-output/` in this repository. It
  does not use `forma-mcp`, whose `export` tool can write to any path. To
  install the pinned CLI, build it from source and copy it to `~/.local/bin`:
  `git clone https://github.com/wrong-nebula/forma && cd forma && git checkout 2d6fa78 && cargo build --release --locked -p forma-cli && install -m 755 target/release/forma ~/.local/bin/forma`.
  The VS Code and Codex adapters do not have this worker yet.
- The unslop designer needs the third-party `unslop` plugin
  (https://github.com/heydamir/unslop, by Damir Sokolovsky, CC BY 4.0):
  `claude plugin install unslop --marketplace heydamir/unslop`. It has Bash
  and edit tools; the limits to named files, an output folder, no installs,
  and no image generation are by instruction, not by tool restriction. For
  screenshots it uses system Chrome (`CHROME_PATH`), because a new
  `playwright` package can need a browser build that is not installed. A
  session loads plugin skills only at start: in a session that started
  before the plugin was installed, the worker reports `Unknown skill` and
  stops. Start a new session (or run `/reload-plugins`). The VS Code and
  Codex adapters do not have this worker yet.
- The OpenProject and Chatwoot skills use Bash only for `curl` to
  their local server; that limit, and the rules against invites, deletes,
  and messages to real customers, are by instruction, not by tool
  restriction. Each server runs as its own Docker Compose project with
  ports bound to `127.0.0.1` (`~/.sage/openproject/compose.yml`,
  `~/.sage/chatwoot/compose.yml`); secrets and tokens stay in `~/.sage/`
  (mode 600), outside this repository. SAGE does not start containers unless
  the user asks.
  `~/.sage/apps-manifest.md` lists every installed part and how to remove it.
  The VS Code and Codex adapters do not have these skills yet.
- The VoiceStudio skill uses Bash only for `curl` to the local VoiceStudio
  backend, by instruction. It does not use VoiceStudio's MCP server, which
  returns audio as inline base64. The default OmniVoice weights are CC-BY-NC
  (non-commercial). VoiceStudio 0.5.7 can hit an Electron `setTypeOfService
  EINVAL` bug that stops the backend; quit and reopen the app. The VS Code
  and Codex adapters do not have this skill yet.
- The Cap skill uses Bash only for local `cap-cli` commands (record,
  project, export, targets, doctor), by instruction. It never runs `upload`,
  `auth`, `account`, or other cloud commands. macOS gives Screen Recording
  permission to the terminal app (iTerm2 here), so every program started
  from that terminal can record the screen. Outputs go to `cap-output/`. The
  VS Code and Codex adapters do not have this skill yet.
- The ComfyUI generator uses only installed models and never calls
  ComfyUI-Manager, model download, or paid API-node endpoints, by
  instruction (the server runs with `--enable-manager`). The installed
  Z-Image Turbo set (about 20.7 GB, Apache-2.0) made one 1024x1024 image in
  138 s of awake time on an M3 Max with 36 GB. Run jobs while the Mac is
  awake: in a background wake, macOS can force sleep ("Dark Wake Thermal
  Emergency"). Outputs go to
  `comfy-output/`. The VS Code and Codex adapters do not have this worker yet.
- The browser tester uses Bash only for `playwright-cli`, Python Playwright
  scripts, `obscura`, and loopback servers (`python3 -m http.server`, because
  `playwright-cli` blocks `file:` URLs), by instruction. It uses clean
  profiles and attaches only to an Obscura server that it started on
  `127.0.0.1`, never to the user's browser. `playwright-cli` 0.1.25 bundles
  `playwright-core` 1.66.0-alpha and drives the installed Google Chrome;
  its Firefox and WebKit builds are not installed. Obscura 0.2.8 (Rust, V8,
  Apache-2.0, from `homebrew/core`) is fast but draws pages differently from
  Chrome, so the worker does not use it for layout checks. It does not use
  Obscura `--stealth` unless the user asks. Outputs go to
  `playwright-output/`. The VS Code and Codex adapters do not have this
  worker yet.
- The web crawler uses Bash only for `scrapy`, `obscura`, and loopback
  servers, by instruction. Scrapy 2.20.0 is a uv tool with its own Python
  3.11.9 and `scrapy-playwright` 0.0.48, which renders the pages that need
  JavaScript through an Obscura CDP server. The template spider
  (`.claude/skills/sage-scrapy/site_spider.py`) obeys `robots.txt`, follows
  only links on the start host and port, and has depth, page, delay, and
  concurrency limits. It works around a Scrapy `allow_domains` problem
  with ports. The worker never uses sign-ins, proxies, or stealth. Outputs
  go to `crawl-output/`. The VS Code and Codex adapters do not have this
  worker yet.

### Code mode for REA (`sage-cm`)

`sage-cm` runs REA tool chains in a local sandbox through
[`@utcp/code-mode-cli`](https://github.com/universal-tool-calling-protocol/code-mode),
so only the script's return value reaches the model. The REA analyst uses it
for long call chains only. In a 16-run test (REA on a 1.5 MB binary), direct
calls plus `jq` on Claude Code's saved large results were cheaper for one or
two calls; the chain case is not yet measured. Install (needs Homebrew
`node@24`: `isolated-vm` does not build on Node 26):

```sh
brew install node@24                       # keg-only; not added to PATH
I=~/.local/share/sage-codemode; mkdir -p $I
cp adapters/claude-code/codemode/package*.json $I/
(cd $I && PATH=/opt/homebrew/opt/node@24/bin:$PATH npm ci)
python3 adapters/claude-code/codemode/write-config.py   # after the re-tools step below, if you use it
ln -sf "$PWD/adapters/claude-code/codemode/sage-cm" ~/.local/bin/sage-cm
```

Check `brew install node@24` output: it can upgrade shared libraries that the
default `node` uses (run `node --version`; fix with `brew upgrade node`).
The worker's Bash and Write are limited by instruction only: the subagent
`tools:` field takes tool names, not command patterns. Keep `ToolSearch` in
any worker that lists a large MCP server with a wildcard (`mcp__rea__*`).
Without it, Claude Code loads every tool definition at the start: in a test,
the REA worker's first call was 347k tokens without `ToolSearch` and 9k with
it. The worker sends scripts with `--file`, because Claude Code's Bash check
blocks most heredoc scripts that contain `{` near a quote. Code mode is
not used for FigCraft (each run starts a new process, so its design session
would be lost) or for servers with small results. The VS Code and Codex
adapters do not have `sage-cm`.

### Reverse-engineering tools for REA (`re-tools`)

REA decompiles only with an analysis engine. This setup keeps every tool in
`~/.local/share/re-tools` and avoids Homebrew formulae, because their shared
library upgrades broke `node` once (Rizin and jadx would upgrade `pcre2`,
`libunistring`, `openjdk`, and others used by `git`, `postgresql`, `node`).

```sh
bash adapters/claude-code/re-tools/fetch.sh   # pinned releases, SHA-256 checked against GitHub digests
T=~/.local/share/re-tools; cd $T
unzip -q downloads/ghidra_12.1.4_PUBLIC_20260921.zip   # REA expects Ghidra 12.1.4; needs JDK 21+
(cd ghidra_12.1.4_PUBLIC/support/gradle && gradle buildNatives)   # the zip has no mac_arm_64 decompiler
tar xzf downloads/wabt-1.0.42-macos-arm64.tar.gz
mkdir jadx-1.5.7 && unzip -q downloads/jadx-1.5.7.zip -d jadx-1.5.7
mkdir jars && cp downloads/apktool_3.0.3.jar downloads/jadx-headless-mcp-0.7.1-all.jar jars/
pkgutil --expand-full downloads/rizin-macos-v0.9.1.pkg rz && mv rz/rizin.pkg/Payload/usr/local rizin-0.9.1 && rm -rf rz
mkdir bin && cp ~/Projects/sage-agent/adapters/claude-code/re-tools/rz-wrap bin/ \
  && for b in rizin-0.9.1/bin/*; do ln -sf rz-wrap bin/$(basename $b); done   # the .pkg expects /usr/local
brew install --cask android-platform-tools    # adb; a cask, no formula upgrades
uv tool install frida-tools
```

Then write `rea-env.json` (`GHIDRA_INSTALL_DIR`, `REA_RIZIN_COMMAND`,
`REA_WABT_BIN_DIRECTORY`, `REA_JADX_MCP_JAR`, `REA_APKTOOL_COMMAND`,
`REA_ADB_PATH`), add the same values as `env` to the `rea` MCP entry
(`claude mcp add-json -s user rea '{"type":"stdio","command":"npx","args":["-y","rea-agents@6.7.0","mcp"],"env":{...}}'`),
and run `codemode/write-config.py`. Check with
`GHIDRA_INSTALL_DIR=... npx -y rea-agents@6.7.0 doctor`. In code mode, allow
the `frida` npm install script (`npm install-scripts approve frida`).

The REA skill (`reverse-engineer-anything`, vendored from rea-agents 6.7.0,
MIT) is not preloaded into `sage-rea-analyst`, because a preload adds about 6k
tokens to every worker run. The worker loads it with the Skill tool when a
task needs it.

A direct Ghidra MCP server (`pyghidra-mcp` 0.3.0) was tested against
REA+Ghidra in 12 runs. It used 31–51% fewer tokens on 2 of 3 tasks, but one
run hung for 40 minutes and 2 of 6 servers did not exit after the session
(compare upstream issue #122). SAGE keeps REA as its only reverse-engineering
worker; test `pyghidra-mcp` again after that issue is fixed.

### Media, office, and CAD tools (`sage-apps`)

The CAD, photo, video, and office workers use clean-room rebuilds of paid
apps (SolidCraft, CADCraft, PhotoCraft, FilmCraft, WordCraft; all
`MIT OR Apache-2.0`, early alpha) and mature open-source tools (build123d,
ImageMagick, Shotcut/melt, LibreOffice, KiCad 10.0.8 for the PCB worker).
Every version is pinned. The install uses no Homebrew formulae and needs no
admin password. KiCad is a 1.3 GB download and 4.8 GB installed.

```sh
bash adapters/claude-code/sage-apps/fetch.sh     # pinned files, SHA-256 checked against GitHub/TDF digests
bash adapters/claude-code/sage-apps/install.sh   # CLIs to ~/.local/share/sage-apps, apps to ~/Applications
```

Then run the four `claude mcp add` commands above, run
`adapters/claude-code/install.sh` to link the workers, and start a new
session.

- Signatures: the Craft CLIs are Developer ID signed (storytold:
  Learning Machines LLC, `DJ6XS33FX8`; SolidCraft: `G5QA5U5X2S`). Shotcut
  and LibreOffice are notarized. The ImageMagick portable build is only
  ad-hoc signed. `gpg` was not installed, so the `.asc` signatures were not
  checked.
- Confinement: the four MCP servers refuse paths outside their folders
  (tested with absolute paths, `../`, and symlinks). Their CLIs are not
  confined, so the workers must not run `photocraft-cli run/convert`,
  `solidcraft-cli snapshot/run`, `cadcraft-cli run`, or `wordcraft-cli
  convert/render`. The workers' Bash is limited by instruction only.
- **WordCraft 0.19.1 runs with no folder limits when it gets no roots**, and
  it does not refuse `--connect`, which is unlike its docs. Always register
  it with both roots. FilmCraft's MCP server has no folder limits, so the
  video worker uses only its CLI.
- PhotoCraft 0.23.1 and CADCraft 0.21.0 have no `--headless` flag; their
  plain `mcp` is headless. Newer versions can attach a plain `mcp` to the
  desktop app outside the roots. The workers stop on a version change.
- LibreOffice keeps stale cached xlsx values unless the profile sets
  `OOXMLRecalcMode`; the office worker seeds each private profile with
  `sage-apps/templates/office/registrymodifications.xcu`.
- KiCad's bundled Python writes `.pyc` files into `KiCad.app` and breaks
  its code signature unless it runs with `-B` (`-I` ignores
  `PYTHONDONTWRITEBYTECODE`). It happened twice in tests, once against the
  worker's own rule. `install.sh` therefore makes the folders in the app's
  `Python.framework` read-only; folder modes are not part of the seal. The
  PCB worker uses `python3.9 -I -B` and checks the seal after.
- melt exits 0 and draws an "INVALID" frame when a media file is missing;
  the video worker checks inputs before and frames after each render.
- `mcp-probe.py` is a small MCP stdio client for tests of a server before a
  session restart loads it.

Docs: [subagents](https://code.claude.com/docs/en/sub-agents),
[MCP](https://code.claude.com/docs/en/mcp),
[skills](https://code.claude.com/docs/en/skills).
