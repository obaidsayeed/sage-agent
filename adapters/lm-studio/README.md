# LM Studio adapter

LM Studio documents support for MCP servers, but not this project's
project-scoped subagent orchestration. Use SAGE as a single instructed agent:

1. Open `SYSTEM_PROMPT.md` and paste its contents into the system instructions
   for the chat/preset you use in LM Studio.
2. Add only the MCP servers you trust in LM Studio's `mcp.json`; see
   `../../integrations/README.md`.
3. Confirm that the selected model supports tool calling before relying on MCP
   tools. The model, context window, permissions, and MCP tool availability are
   provided by LM Studio, not this SAGE project.

SAGE can use connected tools directly, but must not claim it delegated work to
Scout, Implementer, Verifier, REA Analyst, or FigCraft Designer as separate
agents in this adapter.

LM Studio documentation: [MCP servers](https://lmstudio.ai/docs/app/mcp).
