# Claude Code adapter

1. Copy the SAGE project's `AGENTS.md` to the target workspace root.
2. Copy this adapter's `CLAUDE.md` to the target workspace root. It imports
   `AGENTS.md`.
3. Copy this adapter's `.claude/agents/` directory into the target workspace's
   `.claude/agents/` directory, merging existing files.
4. Configure MCP servers separately using Claude Code's documented MCP setup.
   See `../../integrations/README.md`.

Project-scoped subagents live in `.claude/agents/`. Their instructions define
behavioral boundaries; host permissions and MCP tool names are managed by
Claude Code and the workspace configuration.

Claude Code documentation: [subagents](https://code.claude.com/docs/en/sub-agents)
and [MCP](https://code.claude.com/docs/en/mcp).
