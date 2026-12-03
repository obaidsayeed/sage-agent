# Codex adapter

1. Copy this adapter's `AGENTS.md` to the target workspace root. It contains
   the SAGE core for Codex.
2. Copy `.codex/agents/` into the target workspace's `.codex/agents/`
   directory, merging existing files.
3. Start Codex in the target workspace and ask it to delegate bounded tasks to
   `sage_scout`, `sage_implementer`, `sage_verifier`,
   `sage_rea_analyst`, or `sage_figcraft_designer`.
4. Configure required MCP servers in the parent Codex session. Custom agents
   inherit its MCP configuration and permissions; see
   `../../integrations/README.md`.

Codex custom agents cannot override the parent session's sandbox, approval
policy, or MCP server configuration. Enforce permissions in the parent session
and server configuration; agent instructions alone are not a security sandbox.

Codex documentation: [subagents](https://developers.openai.com/codex/subagents/)
and [MCP](https://developers.openai.com/codex/mcp/).
