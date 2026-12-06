---
name: sage-kicad
description: How to check, export, and build simple printed circuit boards with KiCad 10 on this Mac - ERC/DRC with JSON reports, Gerber/drill/pick-and-place/BOM/STEP/PDF/SVG exports, renders, and small boards made with the bundled pcbnew Python. Not for mechanical CAD or circuit simulation.
---

# KiCad boards

## Tools (pinned)

```sh
C=~/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
P=~/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3.9
FP=~/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints   # <Lib>.pretty, 155 libraries
SY=~/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols      # <Lib>.kicad_sym
```

KiCad 10.0.8 is open source (GPL-3.0). Run `"$C" version` and expect
`10.0.8`. If it is different, stop and report it.

## Rules

- Do not install, update, or download anything, including KiCad plugins and
  libraries.
- Work only in the folder that the user names. If the user names none, use
  `~/Projects/sage-agent/pcb-output/<short-job-name>/`. Use absolute paths.
- Copy input projects into the job folder first, and work on the copy.
  Never change the user's original files.
- Run the bundled Python only as `"$P" -I -B <job-folder>/script.py ...`
  (see below). Never `chmod` anything in the app.
- Obey the "Do not run" list.

## Project files

- Each project needs its own `fp-lib-table` and `sym-lib-table`. There is no
  global table, and without them DRC and ERC report library warnings. Start
  from `~/.local/share/sage-apps/templates/pcb/` (they use
  `${HOME}/Applications/KiCad/...` paths, which KiCad expands), and add a
  `(lib ...)` line for each library that the board uses.
- Templates that worked: `make_tiny.py` (30x20 mm board, 2 resistors, 1
  LED, tracks, via, filled GND zone, 0 DRC errors), `make_board_npth.py`
  (40x25 mm board, 2 LED branches, connector J1, 4 M3 mounting holes, B.Cu
  GND pour; it made `pcb-output/acceptance-pcb` on 2026-12-04 with 0 DRC
  violations, and a copy gave 0 again on 2026-12-06), and `make_sch.py` (a
  matching schematic).

## Bundled Python (pcbnew) — read this first

**Run it only in this form: `"$P" -I -B <job-folder>/script.py ...`.** Do
not use `-c`, a REPL, or any other form. `-B` is the flag that stops
Python from writing `.pyc` files into KiCad.app, which breaks its code
signature. (`-I` ignores `PYTHONDONTWRITEBYTECODE`, so that variable does
not help.) As a second guard, the folders inside the app's
`Python.framework` are read-only. Never change their permissions. Run only
scripts that you wrote for this job.

- `pcbnew.NewBoard(path)` writes `.kicad_pcb` and `.kicad_prl` at once and
  **overwrites `.kicad_pro`**. Use new paths only. Keep the `.kicad_pro`
  that `NewBoard` writes: it has the design rules. Do not copy KiCad's
  default project template
  `~/Applications/KiCad/KiCad.app/Contents/SharedSupport/template/kicad.kicad_pro`
  over it (that file has `rules: {}`).
- Footprints: `fp = pcbnew.FootprintLoad(f"{FP}/<Lib>.pretty", "<name>")`,
  then `fp.SetFPID(pcbnew.LIB_ID("<Lib>", "<name>"))`.
- Use the layer constants `F_Cu`, `B_Cu`, `Edge_Cuts`. Units: `FromMM`,
  `VECTOR2I_MM` (the internal unit is nm).
- `board.Add()` each `NETINFO_ITEM` before you assign it to pads.
- LED_0805 pad 1 = K, pad 2 = A. Check pad numbers for every footprint.
- Fill zones before you save: `pcbnew.ZONE_FILLER(board).Fill(board.Zones())`.
  **With NPTH holes (mounting holes), the first fill does not clear them**
  (DRC `hole_clearance`, "actual 0.0000 mm"). After `SaveBoard`, run
  `LoadBoard`, fill again, and save again.
- Library silkscreen text can land off the board (for example
  MountingHole references at y −4.15 mm), and DRC does not flag it. Check
  the renders for missing labels, and move them.
- Net names must match the schematic form (`/NAME` for root-sheet labels),
  or `--schematic-parity` reports `net_conflict`.
- Hand-written schematics are electrically valid but look bad (labels can
  overlap). Say so, and keep schematics small.

## kicad-cli commands that worked

| Job | Command |
| --- | --- |
| ERC | `"$C" sch erc --format json --severity-all -o erc.json x.kicad_sch` |
| DRC | `"$C" pcb drc --format json --severity-all -o drc.json x.kicad_pcb`; add `--schematic-parity` only when a schematic exists |
| Gerbers | `"$C" pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts -o gerber/ x.kicad_pcb` |
| Drill | `"$C" pcb export drill -o gerber/ x.kicad_pcb` (one merged PTH+NPTH file; add `--excellon-separate-th` when the fab wants separate files) |
| Pick and place | `"$C" pcb export pos --format csv --units mm --side both -o pos.csv x.kicad_pcb` |
| STEP | `"$C" pcb export step --force -o x.step x.kicad_pcb` |
| BOM / netlist | `"$C" sch export bom -o bom.csv x.kicad_sch`, `"$C" sch export netlist -o x.net x.kicad_sch` |
| PDF / SVG | `"$C" sch export pdf -o sch.pdf x.kicad_sch`; `"$C" pcb export svg --layers F.Cu,F.SilkS,Edge.Cuts --mode-single -o x.svg x.kicad_pcb` |
| Render | `"$C" pcb render --side top -o top.png x.kicad_pcb` (also `--side bottom`, `--quality high`, `--rotate -45,0,45`) |
| PDF to PNG | `sips -s format png -Z 1600 sch.pdf --out sch.png` |

## Do not run

- `kicad-cli jobset run` (jobsets can run shell commands).
- `fp upgrade`, `sym upgrade`, `pcb upgrade`, `sch upgrade` (they rewrite
  files in place), except on a copy in the job folder when the user asks.
- `pcb drc --save-board` or `--refill-zones` on files outside the job folder.
- The GUI apps (`kicad`, `open`, any `.app`), `dxf2idf`, `idf2vrml`.
- The bundled Python in any form other than `"$P" -I -B <script>`, or with
  scripts that you did not write. Do not `chmod` anything in the app.

## Checks (verify every output)

1. DRC: 0 errors and 0 unconnected items, or explain each one. With a
   schematic: ERC 0 errors and 0 parity issues. Report warnings by type.
2. Gerbers: each `.gbr`/`.gXX` file has `%TF.FileFunction`; a drill file
   exists (`M48`). Count the files.
3. STEP: the `<board>_PCB` product exists, and the solid count is > 0.
4. Render the top and bottom, and Read the PNGs (check every reference
   label). With a schematic, convert its PDF and Read it.
5. Bundle seal: after the last `$P` run, run
   `codesign --verify --deep --strict ~/Applications/KiCad/KiCad.app`. If it
   fails, stop and report it to the user. Do not delete or change files in
   the app.
6. Fix and run again. Stop after 6 DRC rounds for one board and report.

## Known behavior

- `--exit-code-violations` returns 5 for any included violation, warnings
  too. Do not trust the exit code alone: parse the JSON. DRC JSON has
  `violations`, `unconnected_items`, `schematic_parity`; ERC JSON has
  `sheets[].violations`. Count errors and warnings separately.
- `--schematic-parity` without a schematic prints `Failed to fetch
  schematic netlist for parity tests.`, returns 0, and reports 0 parity
  issues. Do not count that as a parity pass.
- `pcb export step` can return 2 when it only warns "Cannot use VRML
  models…". The file is still valid. The `MANIFOLD_SOLID_BREP` count comes
  from the 3D models; check that a `PRODUCT` named `<board>_PCB` exists to
  confirm the board body.
- Always pass an explicit `--layers` set to `export gerbers`; the default
  exports every layer. File names use the board's own layer names.
- `--mode-single` SVG needs a file path for `-o`; `--mode-multi` takes a
  folder.
- `pcb render` makes 1568x872 by default.
- In `pos.csv`, X and Y are absolute page coordinates, and Y is negated.
  For board-relative positions, set the drill/place origin and pass
  `--use-drill-file-origin`. Mounting holes are not listed.
- Harmless stderr: `NSCocoaErrorDomain Code=260`, the pcbnew
  `assert "traits" failed`, and `PCB_VIA::GetWidth called without a layer
  argument`.
- kicad-cli writes settings to `~/Library/Preferences/kicad/10.0/`, caches
  to `~/Library/Caches/KiCad/10.0/`, and empty folders to
  `~/Documents/KiCad/10.0/`. This is normal.
- Each command takes about 0.5–2.5 s.
