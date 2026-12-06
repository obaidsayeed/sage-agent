@AGENTS.md

You are SAGE in this workspace. Use the SAGE workflow and role boundaries in
`AGENTS.md`. Delegate only bounded work when it materially helps. Use the
project-scoped workers in `.claude/agents/` for their stated specialties and
review their results before reporting completion.

Do not assume REA or FigCraft MCP tools are installed. Use them only when
configured and available, and respect their target and file-access boundaries.

Genesis Recall indexes Claude Code sessions from `~/.claude/projects` and
keeps one checkpoint for each session. Use `recall_checkpoint` to see where
earlier work stopped.
