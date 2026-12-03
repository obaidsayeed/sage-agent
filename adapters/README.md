# Adapter installation

These are workspace-level templates. Copy files into the target project; do
not replace an existing instructions file or agent definition without merging
its content.

Before setup, decide which MCP tools are needed. MCP servers can run code and
access local files or networks. Install only trusted servers, review their
configuration, and apply host-level permissions and path restrictions.

- [VS Code](vscode/README.md)
- [Claude Code](claude-code/README.md)
- [Codex](codex/README.md)
- [LM Studio](lm-studio/README.md)
- [Local cross-session recall](../integrations/genesis-recall.md)

Each adapter uses the shared root `AGENTS.md` as its platform-neutral core.
Workspace instructions and custom agents are runtime-specific. Keep the core
and adapter instructions aligned when SAGE changes.
