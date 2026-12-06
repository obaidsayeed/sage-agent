---
name: sage-build123d
description: How to build and verify exact B-rep CAD parts with build123d 0.13.0 (Python, OpenCascade) on this Mac - true STEP, STL, SVG/PNG previews - and make or check DXF drawings with ezdxf. Use for exact solid parts and STEP files. Not for faceted meshes or PCBs.
---

# build123d parts

build123d 0.13.0 (Python, OpenCascade kernel) is the default tool for an
exact solid part and a STEP file for manufacturing. ezdxf 1.4.5 is in the
same Python. Check it:

```sh
PY=~/.local/share/sage-apps/build123d-0.13.0/bin/python
$PY -I -c "import build123d"
```

## Rules

- Read inputs only from `~/Projects/sage-agent/cad-input/`. If the user
  names input files elsewhere, copy them with `cp` into `cad-input/<job>/`.
  Do not change the originals.
- Write outputs only to `~/Projects/sage-agent/cad-output/<short-job-name>/`.
  Create the job folder with `mkdir -p` first.
- Use Bash only for `mkdir -p`, `cp` as above, `$PY -I <script>`, `magick`
  (SVG to PNG), `ls`, `grep`, and `head` on outputs, and `--version` checks.
  Use absolute paths; do not `cd`.
- Do not install, update, download, or build anything.

## Commands

Write `cad-output/<job>/part.py`, take the output folder as `sys.argv[1]`,
and run `$PY -I <abs-job-folder>/part.py <abs-job-folder>`. Units are mm,
Z up. Pattern that worked:

```python
with BuildPart() as plate:
    Box(60, 40, 10, align=(Align.CENTER, Align.CENTER, Align.MIN))   # bottom at Z=0
    fillet(plate.edges().filter_by(Axis.Z), radius=3)                 # fillet before holes
    with Locations(plate.faces().sort_by(Axis.Z)[-1]):
        with Locations((-24, -14), (24, -14), (-24, 14), (24, 14)):
            Hole(radius=2.5)                                          # through all
    with BuildSketch(plate.faces().sort_by(Axis.Z)[-1]):
        Rectangle(20, 10)
    extrude(amount=-3, mode=Mode.SUBTRACT)                            # pocket
export_step(plate.part, f"{out}/part.step")
export_stl(plate.part, f"{out}/part.stl", tolerance=0.01, angular_tolerance=0.1)
```

Full scripts that worked, in `~/.local/share/sage-apps/templates/cad/`:
`b123d_plate.py` (plate, holes, pocket) and `b123d_bracket_dxf.py` (L
bracket, selected-edge fillet, slot on a vertical plane, ezdxf drawing).

- Select one edge by position, and check the count before a fillet:
  ```python
  inner = part.edges().filter_by(Axis.X).filter_by(
      lambda e: abs(e.center().Y - 26) < 1e-6 and abs(e.center().Z - 4) < 1e-6)
  assert len(inner) == 1
  fillet(inner, radius=4)
  ```
- Sketch on a vertical plane and cut through:
  `with BuildSketch(Plane(origin=(0, 28, 25), x_dir=(1, 0, 0), z_dir=(0, 1, 0))): SlotOverall(20, 6)`,
  then `extrude(amount=4, both=True, mode=Mode.SUBTRACT)`.
- Preview: `visible, hidden = part.project_to_viewport((100, -120, 90))`.
  Write **only `visible`** with `ExportSVG`. Then run
  `magick -background white -density 200 x.svg -flatten x.png`, and Read
  the PNG.
- DXF with ezdxf: create with `ezdxf.new("R2018", setup=True)` and set
  `$INSUNITS` to 4 (mm). Pass `override={"dimlfac": 1.0}` to
  `add_linear_dim`, call `render()`, and check the shown text, not only
  `get_measurement()`.

## Checks

Do all checks for every part:

1. `is_valid` true, one solid, bounding box and volume against a hand
   calculation, and a STEP re-import with the same volume (relative
   difference ≤ 1e-6).
2. STEP: `grep -c` for `ADVANCED_FACE`, `CYLINDRICAL_SURFACE`, and
   `MANIFOLD_SOLID_BREP`; expect no `FACETED_BREP` or `TRIANGULATED`.
   STL: read the triangle count and the signed volume with `struct` in
   `$PY -I`; expect the volume within about 1e-4 of the solid (faceting).
3. DXF drawings: check with ezdxf (`$PY -I`): `audit()`, layers, entity
   counts, and the shown dimension text.
4. Read every preview image.
5. Fix and run again. Stop after 6 runs for one part and report.

## Known behavior

- Fillet before holes (see the pattern).
- `SlotOverall` length is end to end.
- Hidden lines from `project_to_viewport` show as solid grey after `magick`,
  and then through-holes look like raised posts. Write only `visible`.
- The `EZDXF` dimstyle has `dimlfac=100`, so a 50 mm dimension shows
  "5000".
