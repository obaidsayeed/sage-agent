# Optional MCP integrations

SAGE's core instructions do not require MCP. Configure servers in the host
application using its current documentation and only after reviewing their
permissions. MCP server processes may execute code and access local files or
networks.

## REA

REA adds evidence-backed reverse-engineering tools. A workspace-level
`.mcp.json` example is provided in `rea.mcp.json`. It uses the `npx` package
runner, so installing or first starting it may download software. Review the
official project and pin a version you have reviewed before enabling it:
[morluto/rea](https://github.com/morluto/rea).

For hosts that do not accept workspace `.mcp.json`, register the same command
using their documented MCP setup. Give the SAGE REA Analyst only the REA tools
it needs where the host supports per-agent tool restrictions.

For Claude Code, use its MCP command/configuration documented at
[Claude Code MCP](https://code.claude.com/docs/en/mcp). For Codex, the
equivalent local server entry in `.codex/config.toml` is:

```toml
[mcp_servers.rea]
command = "npx"
args = ["-y", "rea-agents@6.7.0", "mcp"]
```

For LM Studio, add the server entry under `mcpServers` in its `mcp.json` using
the same JSON shape as `rea.mcp.json`.

## FigCraft

FigCraft provides editable design and prototyping tools. Install its CLI
separately from the official [storytold/figcraft](https://github.com/storytold/figcraft)
release or build it from source. Register the CLI's absolute path with
`mcp` arguments, for example:

```json
{
  "mcpServers": {
    "figcraft": {
      "command": "/absolute/path/to/figcraft-cli",
      "args": [
        "mcp",
        "--automation-read-root",
        "/absolute/path/to/workspace/design-input",
        "--automation-write-root",
        "/absolute/path/to/workspace/design-output"
      ]
    }
  }
}
```

Create both root directories before starting the server. Use project-specific
paths and only the roots required for the task. Do not copy the example path
literally. Attached-app mode requires configuring the desktop app's own control
server and file roots as described by FigCraft; do not assume the MCP CLI can
confine an already-running app.

## Genesis Recall

`../recall.py` provides a local-only CLI and MCP server for searchable
cross-session memories. It indexes supported VS Code Copilot Chat transcript
JSON files, `memory/episodic/*.json`, and notes explicitly pinned by the user.
The default database is `~/.genesis-recall/recall.db`; setup, host config, and
privacy details are in [`genesis-recall.md`](genesis-recall.md).

## Reactive Resume

The VS Code job application skill can use a self-hosted Reactive Resume MCP
server for local resume editing and PDF export. Setup, authentication,
font-mirror requirements, and privacy caveats are in
[`reactive-resume/README.md`](reactive-resume/README.md).
