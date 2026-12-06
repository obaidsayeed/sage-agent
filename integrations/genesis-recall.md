# Local cross-session recall

`recall.py` requires Python 3.10+ and only the standard library. It is a
local-only memory CLI and MCP server. It
stores indexed Copilot Chat turns, episodic JSON records, and user-pinned notes
in `~/.genesis-recall/recall.db` (override with `GENESIS_RECALL_DB` or `--db`).
Indexing and retrieval run locally without a remote embedding or storage
service. When an MCP client retrieves a memory, that result is supplied to the
chat model and may be processed under that model provider's privacy terms.

## What it indexes

- VS Code stable, Insiders, and VSCodium `workspaceStorage/*/chatSessions`
  JSON/JSONL files, plus user-level `globalStorage/chatSessions` and
  `globalStorage/emptyWindowChatSessions` JSON/JSONL snapshots, including
  configured VS Code profiles in those user-data directories.
- Local Copilot SDK/agent-host sessions in
  `~/.copilot/session-state/*/events.jsonl`. The importer keeps user and
  assistant text grouped by turn and excludes tool event payloads.
- Claude Code sessions in `~/.claude/projects/*/*.jsonl` (or
  `$CLAUDE_CONFIG_DIR/projects`). Only main-chain user prompts and assistant
  text are kept: thinking, tool calls, tool results, subagent files, and host
  wrapper messages (slash commands, task notifications) are skipped. Projects
  whose folder is under `/tmp`, `/private/tmp`, or `/var/folders` are skipped.
  Each session also gets one **checkpoint** record: workspace, git branch,
  times, last request, last assistant report, files changed with Edit/Write,
  and the first request. No model writes the checkpoint; it is extracted text.
- `memory/episodic/*.json` in the current workspace, the default memory folder,
  and local workspace folders discoverable from VS Code workspace metadata.
- Notes added with `recall.py add` or the MCP `recall_pin` tool.

The default discovery does not include custom `--user-data-dir` locations,
remote VS Code servers, or arbitrary chat providers.
Other host-managed session formats may also be absent. Supply explicit
`--transcript-dir` roots for supported JSON/JSONL exports. The parser handles
Copilot `requests` turn arrays, role-based `messages` arrays, and local agent
`events.jsonl` user/assistant events; unsupported JSON shapes are skipped
rather than indexed as opaque text.
Common bearer tokens, API-key assignments, GitHub tokens, AWS access-key
IDs, JWT-shaped tokens, and `token=`/`sig=`/`key=` URL parameters are redacted
before storage. Review indexed content before relying on it.

## CLI

```sh
python3 /absolute/path/to/sage-agent/recall.py status
python3 /absolute/path/to/sage-agent/recall.py ingest
python3 /absolute/path/to/sage-agent/recall.py search "what did we decide about recall"
python3 /absolute/path/to/sage-agent/recall.py search --fresh "earlier design work"
python3 /absolute/path/to/sage-agent/recall.py checkpoint --fresh --workspace sage-agent
python3 /absolute/path/to/sage-agent/recall.py add --title "Project decision" --text "Use local SQLite."
python3 /absolute/path/to/sage-agent/recall.py forget 12
```

`ingest` indexes changed source files. `search --fresh` rescans the sources
before querying; use `--transcript-dir`, `--session-state-dir`, and
`--episodic-dir`, and `--claude-projects-dir` to add explicit roots. Search combines SQLite FTS5 keyword results with cosine similarity over
deterministic, locally hashed word, bigram, and character features. These
feature vectors improve lexical and spelling-variant recall; they are not
learned semantic embeddings.

To poll every 15 minutes, run the foreground daemon:

```sh
python3 /absolute/path/to/sage-agent/recall.py daemon
```

It performs an initial scan and then checks changed files every 15 minutes.
On macOS, install the LaunchAgent to automatically ingest at login and every
15 minutes:

```sh
python3 /absolute/path/to/sage-agent/recall.py install-schedule
python3 /absolute/path/to/sage-agent/recall.py uninstall-schedule
```

The LaunchAgent performs an initial scan and polls every 15 minutes.
`recall_search` with `fresh: true` also indexes changed files immediately; a
normal search reads the last indexed state. On other platforms, run the
foreground daemon or configure a scheduler with the same `recall.py ingest`
command.

## MCP clients

Register this server in the MCP configuration for each chat host. For Copilot
across workspaces, add it to the user-level
`~/.copilot/mcp-config.json` (`$COPILOT_HOME/mcp-config.json` when that variable
is configured). The same entry works in a VS Code workspace `.mcp.json`:

```json
{
  "mcpServers": {
    "genesis-recall": {
      "command": "python3",
      "args": ["/absolute/path/to/sage-agent/recall.py", "mcp"]
    }
  }
}
```

For hosts that use `mcpServers`, use the same command and arguments under that
key. Restart or reload the host after configuring it. This workspace's
Copilot user-level config has been added at the default path. Other hosts or
machines need their own entry pointing to a copy of `recall.py` and to the same
local database. Available tools:

- `recall_search`: query shared memories; pass `fresh: true` to ingest before
  searching.
- `recall_checkpoint`: return the newest Claude Code session checkpoints
  ("where did we leave off"), optionally for one workspace folder name. It
  ingests changed files first unless `fresh: false`. The newest checkpoint can
  be the current session.
- `recall_pin`: explicitly save a user-requested note.
- `recall_status`: show local index counts.
- `recall_forget`: delete one memory by its returned database ID.

Each client needs access to this same local database and server configuration
to share memory. MCP configuration makes recall available; it does not by
itself make an agent search automatically. SAGE's instructions ask it to
search when the user asks to remember or continue prior work.

## Data management

The database is local to the current OS user. Transcript bodies may contain
sensitive conversation text, so protect the user account and do not share the
database. Common credential patterns are redacted, but redaction is not
complete. Use `recall_forget <id>` to remove an individual result. The index
does not currently mirror source-file deletions; deleting a transcript does
not automatically erase its already indexed turns. The user can remove
individual memories or delete the database after stopping the MCP server and
any scheduler.
