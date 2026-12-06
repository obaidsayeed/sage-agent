---
name: sage-solidcraft
description: How to build parametric CAD parts with the SolidCraft 0.54.1 MCP server (a clean-room Fusion-style CAD) - feature history (.sc), named parameters, STEP/STL export, shaded previews - and verify them with build123d. Use for parametric parts with a feature history. Not for faceted meshes or PCBs.
---

# SolidCraft parts (MCP)

SolidCraft 0.54.1 is a clean-room rebuild. Its makers say that it uses no
proprietary code. It is 2 months old: check every part with build123d (see
the `sage-build123d` skill). Check the version with `solidcraft-cli --version`
→ `solidcraft-cli 0.54.1`. If the version is different, stop and report it.

## Allowed tools and folders

Use only these tools and folders, also when you use this skill directly.

- MCP tools: `mcp__solidcraft__version`, `mcp__solidcraft__find_commands`,
  `mcp__solidcraft__describe_command`, `mcp__solidcraft__call_command`,
  `mcp__solidcraft__batch`, `mcp__solidcraft__inspect_design`,
  `mcp__solidcraft__measure`, `mcp__solidcraft__body_topology`,
  `mcp__solidcraft__set_parameter`, `mcp__solidcraft__check_parameters`,
  `mcp__solidcraft__screenshot`, `mcp__solidcraft__compare_picture`,
  `mcp__solidcraft__export`, `mcp__solidcraft__new_design`,
  `mcp__solidcraft__open`, `mcp__solidcraft__save`, `mcp__solidcraft__undo`,
  `mcp__solidcraft__redo`, `mcp__solidcraft__pending`,
  `mcp__solidcraft__cancel`, `mcp__solidcraft__skill_reference`.
- Inputs: `~/Projects/sage-agent/cad-input/`. Outputs:
  `~/Projects/sage-agent/cad-output/<short-job-name>/`.

## Rules

- Create the job folder with `mkdir -p` first: SolidCraft does not create
  folders.
- If the user names input files elsewhere, copy them with `cp` into
  `cad-input/<job>/`. Do not change the originals.
- SolidCraft (`--allow-path`) refuses paths outside these folders. Use
  absolute paths for SolidCraft.
- Do not run `solidcraft-cli snapshot`, `run`, or `mcp`: the CLI is not
  confined. Do not start the desktop app.
- Do not install, update, download, or build anything.
- If the `mcp__solidcraft__*` tools are missing, report that the session
  must restart. Continue with build123d for parts.

## Commands

- Run modelling as one `batch` of `{command, params}` steps, with an `expect`
  block (`volume_mm3`, `tol`, `bodies`, `bbox`). A batch rolls back fully on
  the first error.
- Steps that worked: `sketch.create {plane:"XY", offset:"10"}`,
  `sketch.draw.dimensioned` with `sketch.rectangle.center`, `sketch.finish`,
  `solid.extrude {distance}` (cut: `operation:"cut", direction:"negative"`),
  `solid.fillet {edges:[[x,y,z],...], radius}` (points snap to the nearest
  edge; check the face count after it), `solid.hole {position:[x,y,top_z], diameter}`
  (through all), and `export {path, format:"step"|"stl"}` and
  `save {path}` as batch steps. The full test is in
  `~/.local/share/sage-apps/templates/cad/sc_calls_core.json`.
- Preview: `screenshot {view:"iso", width:800, height:600, grid:false, axes:false}`.
  Read the image.
- Use STL quality "standard" (17k triangles for a small part); "fine" is
  very large.
- Use `find_commands` and `describe_command` to find commands.
  `list_commands` is not in the allowed tools. Without a filter, it returns
  the whole catalog (about 350 KB).
- **Do not run** through `call_command` or `batch`: `plugin.*`,
  `file.send_to_slicer`, `file.open_in_easyprint`, `file.trash`, `file.move`,
  `drawing.print`, `render.result.copy`, `render.preflight.copy`.

## Checks

1. In the batch reply, `expectation.ok` is true and `expectation.mismatch`
   is empty. `expect` measures the design after the last step of the
   batch. After a stage that is not in a batch with `expect`, use
   `measure {summary: true}` and compare the volume and bounding box with
   your numbers.
2. Re-import the STEP with build123d
   (`PY=~/.local/share/sage-apps/build123d-0.13.0/bin/python`, `$PY -I`) and
   compare the volume.
3. STEP: `grep -c` for `ADVANCED_FACE`, `CYLINDRICAL_SURFACE`, and
   `MANIFOLD_SOLID_BREP`; expect no `FACETED_BREP` or `TRIANGULATED`.
4. Read every preview image.
5. Fix and run again. Stop after 6 runs for one part and report.

## Known behavior

- **A cut that misses reports success**. Only a volume check catches it:
  `expect` in the batch, or `measure`. The step of a missed cut also shows
  `changed_bodies: []`. (Test on 2026-12-06, 0.54.1: a cut box outside the
  part gave `ok: true`; `expect` reported "measured 4000, expected 3875".)
- The XZ plane maps sketch y to −Z.
- State in the report that SolidCraft made the file, and that SolidCraft is
  young.
