#!/usr/bin/env python3
"""Minimal MCP stdio client for smoke tests (no dependencies).

Usage:
  mcp-probe.py --list -- <server command...>
  mcp-probe.py --calls calls.json [--out results.json] -- <server command...>

calls.json is a list of {"name": "...", "arguments": {...}}.
Image content is saved next to --out as PNG files instead of printed.
"""
import base64, json, os, subprocess, sys, threading, time

def main():
    argv = sys.argv[1:]
    if "--" not in argv:
        sys.exit(__doc__)
    i = argv.index("--")
    opts, cmd = argv[:i], argv[i + 1:]
    list_only = "--list" in opts
    calls = []
    if "--calls" in opts:
        calls = json.load(open(opts[opts.index("--calls") + 1]))
    out = opts[opts.index("--out") + 1] if "--out" in opts else None
    timeout = float(opts[opts.index("--timeout") + 1]) if "--timeout" in opts else 120

    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, bufsize=1)
    err_lines = []
    threading.Thread(target=lambda: err_lines.extend(p.stderr), daemon=True).start()
    nid = [0]

    def rpc(method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            nid[0] += 1
            msg["id"] = nid[0]
        p.stdin.write(json.dumps(msg) + "\n"); p.stdin.flush()
        if notify:
            return None
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("server closed stdout; stderr tail: " + "".join(err_lines[-10:]))
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if m.get("id") == msg["id"]:
                return m
        raise TimeoutError(method)

    init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "sage-probe", "version": "0"}})
    rpc("notifications/initialized", notify=True)
    info = init.get("result", {}).get("serverInfo", {})
    print("server:", json.dumps(info))
    tools = rpc("tools/list", {}).get("result", {}).get("tools", [])
    print(f"tools ({len(tools)}):", ", ".join(t["name"] for t in tools))
    results = []
    if not list_only:
        imgdir = os.path.dirname(os.path.abspath(out)) if out else "."
        for k, c in enumerate(calls):
            r = rpc("tools/call", {"name": c["name"], "arguments": c.get("arguments", {})})
            res = r.get("result") or {}
            for j, item in enumerate(res.get("content", [])):
                if item.get("type") == "image":
                    path = os.path.join(imgdir, f"probe-{k}-{j}.png")
                    open(path, "wb").write(base64.b64decode(item["data"]))
                    item["data"] = f"<saved {path}>"
            entry = {"call": c["name"], "isError": res.get("isError", "error" in r),
                     "result": res if res else r.get("error")}
            results.append(entry)
            text = json.dumps(entry["result"])[:600]
            print(f"[{k}] {c['name']} isError={entry['isError']}: {text}")
    if out:
        json.dump({"server": info, "tools": tools, "results": results}, open(out, "w"), indent=1)
    p.stdin.close()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()

if __name__ == "__main__":
    main()
