---
name: sage-cadcraft
description: How to make 2D drawings (DXF/DWG with layers, dimensions, text) with the CADCraft 0.21.0 MCP server (a clean-room AutoCAD-style drafting tool) and check them with ezdxf. Use for 2D CAD drawings. Not for 3D parts or PCBs.
---

# CADCraft drawings (MCP)

CADCraft 0.21.0 is a clean-room rebuild in early development. Its makers say
that it uses no proprietary code. Check the version with
`cadcraft-cli --version`; it must start with `cadcraft-cli 0.21.0`. Newer
CADCraft can attach a plain `mcp` to the desktop app outside the roots. If
the version is different, stop and report it.

## Allowed tools and folders

Use only these tools and folders, also when you use this skill directly.

- MCP tools: `mcp__cadcraft__new_drawing`, `mcp__cadcraft__open`,
  `mcp__cadcraft__save`, `mcp__cadcraft__execute`,
  `mcp__cadcraft__command_line`, `mcp__cadcraft__script`,
  `mcp__cadcraft__list_commands`, `mcp__cadcraft__inspect_drawing`,
  `mcp__cadcraft__query_entities`, `mcp__cadcraft__find_text`,
  `mcp__cadcraft__render`, `mcp__cadcraft__cancel`.
- Inputs: `~/Projects/sage-agent/cad-input/`. Outputs:
  `~/Projects/sage-agent/cad-output/<short-job-name>/`.

## Rules

- Create the job folder with `mkdir -p` first: CADCraft cannot write into
  the root itself.
- If the user names input files elsewhere, copy them with `cp` into
  `cad-input/<job>/`. Do not change the originals.
- CADCraft (read and write roots) refuses paths outside these folders.
- Do not run `cadcraft-cli run` or `mcp`: the CLI is not confined. Do not
  start the desktop app.
- Do not install, update, download, or build anything.
- If the `mcp__cadcraft__*` tools are missing, report that the session must
  restart. Make DXF drawings with ezdxf (see the `sage-build123d` skill). Say
  that DWG output and the CADCraft reopen check were not possible.

## Commands

- `new_drawing {metric:true}` (the default is imperial).
- Commands that worked through `execute {command, params}`:
  `layer.new {name, color, current}`, `layer.current {name}`,
  `rectang {p1, p2}`, `circle {center, diameter}`, `dimlinear {p1, p2, at}`,
  `text {at, text, height}`. The full test is in
  `~/.local/share/sage-apps/templates/cad/cc_calls.json`.
- Save with the `save` tool: `<job>/x.dxf` or `<job>/x.dwg` (version 2018).
  `command_line saveas` does not work.
- `render {background:"white", width, height, path}`; the default is dark,
  1600x1000.

## Checks

1. Reopen the DXF in a new step (`open`, `inspect_drawing`).
2. Always check it with ezdxf
   (`PY=~/.local/share/sage-apps/build123d-0.13.0/bin/python`, `$PY -I`):
   `audit()`, layers, entity counts, and the shown dimension text.
3. Read every preview image.
4. Fix and run again. Stop after 6 runs for one drawing and report.

## Known behavior

- `execute layer.*` returns `null` on success. Check with `inspect_drawing`
  or `query_entities`.
- **`command_line` errors never set `isError`.** Read its `error` and
  `output` fields. LISP file access outside the roots returns nil silently.
- `-WBLOCK` deletes the selected objects from the drawing by default.
- DWG output is checked only by CADCraft itself. Say this in the report, and
  state that CADCraft made the file.
