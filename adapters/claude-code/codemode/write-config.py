"""Write ~/.local/share/sage-codemode/.utcp_config.json for sage-cm.

The MCP SDK replaces the whole environment of the REA process, so the config
must carry PATH and HOME as well as the REA tool paths from
~/.local/share/re-tools/rea-env.json (if present). REA's first Ghidra call
takes about 30 s, longer than UTCP's default 30 s timeout, so set 900 s.
"""
import json, os
H = os.path.expanduser("~"); I = f"{H}/.local/share/sage-codemode"; envf = f"{H}/.local/share/re-tools/rea-env.json"
env = json.load(open(envf)) if os.path.exists(envf) else {}
env.update(HOME=H, USER=os.environ.get("USER", ""), TMPDIR=os.environ.get("TMPDIR", "/tmp"),
           PATH="/opt/homebrew/opt/node@24/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin")
cfg = {"manual_call_templates": [{"name": "rea", "call_template_type": "mcp", "config": {"mcpServers": {"rea": {
    "transport": "stdio", "command": f"{I}/node_modules/.bin/rea-agents", "args": ["mcp"], "env": env, "timeout": 900}}}}]}
json.dump(cfg, open(f"{I}/.utcp_config.json", "w")); print(f"wrote {I}/.utcp_config.json ({len(env)} env vars)")
