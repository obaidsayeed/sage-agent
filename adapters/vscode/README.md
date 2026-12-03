# VS Code adapter

1. Copy `AGENTS.md` from the SAGE project to the target workspace root.
2. Copy this adapter's `.github/agents/` and `.github/skills/` directories into
   the target workspace's `.github/` directory. Merge existing directories
   without overwriting unrelated files. Copy `resume-profile-schema.md` to the
   target workspace root.
3. If you want REA or workspace-local recall, copy `.mcp.json.example` to the
   workspace root as `.mcp.json`, update the Genesis Recall script path, then
   review the server commands before accepting the MCP servers. For recall
   across all Copilot workspaces, configure the user-level MCP entry described
   in `../../integrations/genesis-recall.md`. Add FigCraft separately as
   described in `../../integrations/figcraft.md`. The optional local Reactive
   Resume entry requires the setup in
   [local Reactive Resume](../../integrations/reactive-resume/README.md).
4. Reload the VS Code window and check the agent picker. The worker agents are
   non-user-invocable and are intended to be called by SAGE.

The REA and FigCraft tool wildcards in the orchestrator and specialist files
assume servers with those names are configured. Remove a wildcard and the
associated worker if that server is not installed.

SAGE Resume & Job Analyst uses VS Code's built-in `web` tool for public web
search and page retrieval. The `sage-job-application` skill guides one-job
packages and uses a separately configured local Reactive Resume MCP server.
The browser and MCP tool references require host support and must be verified
in the intended session. Search results should link to the original posting
and note when the posting could not be verified as current. Its OKF-style candidate bundle and
confirmation/update workflow are specified in
[resume-profile-schema.md](./resume-profile-schema.md). The bundle is intended
for the current user's home directory, not the workspace. Actual persistence
depends on the host granting the worker access to that location; the worker
must report when it cannot save or verify the private bundle.

VS Code documentation: [custom agents](https://code.visualstudio.com/docs/copilot/customization/custom-agents)
and [MCP servers](https://code.visualstudio.com/docs/copilot/customization/mcp-servers).
