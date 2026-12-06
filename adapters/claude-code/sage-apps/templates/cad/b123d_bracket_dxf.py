"""Acceptance bracket: L-shaped mounting bracket. Units mm, Z up.
Base leg 50 (X) x 30 (Y) x 4 (Z) on Z=0, X centered on 0, Y from 0 (front) to 30.
Upright leg 50 x 4 (Y 26..30) x 40 tall. Inner bend fillet R4.
2x D5.5 through-holes in base at X=+-15, Y=12.
Slot (obround) 20 long (X) x 6 wide (Z) in upright, center X=0, Z=25, through.
Also writes a 2D DXF (ezdxf) of the base leg outline, top view."""
import math, sys
from pathlib import Path
from build123d import (BuildPart, BuildSketch, Box, SlotOverall, Locations, Hole,
                       Mode, Axis, Align, Plane, fillet, extrude, export_step,
                       export_stl, import_step, ExportSVG, LineType, Unit)
import ezdxf
from ezdxf.enums import TextEntityAlignment

OUT = Path(sys.argv[1]).resolve()
L, D, T, H = 50.0, 30.0, 4.0, 40.0      # width X, base depth Y, thickness, height
R_FIL, D_HOLE, HOLE_X, HOLE_Y = 4.0, 5.5, 15.0, 12.0
SLOT_L, SLOT_W, SLOT_Z = 20.0, 6.0, 25.0

with BuildPart() as br:
    Box(L, D, T, align=(Align.CENTER, Align.MIN, Align.MIN))                    # base
    with Locations((0, D - T, 0)):
        Box(L, T, H, align=(Align.CENTER, Align.MIN, Align.MIN))                # upright
    inner = br.edges().filter_by(Axis.X).filter_by(
        lambda e: abs(e.center().Y - (D - T)) < 1e-6 and abs(e.center().Z - T) < 1e-6)
    assert len(inner) == 1, f"inner edge count {len(inner)}"
    fillet(inner, radius=R_FIL)
    with Locations(Plane.XY.offset(T)):
        with Locations((-HOLE_X, HOLE_Y), (HOLE_X, HOLE_Y)):
            Hole(radius=D_HOLE / 2, depth=T)
    slot_plane = Plane(origin=(0, D - T / 2, SLOT_Z), x_dir=(1, 0, 0), z_dir=(0, 1, 0))
    with BuildSketch(slot_plane):
        SlotOverall(SLOT_L, SLOT_W)
    extrude(amount=T, both=True, mode=Mode.SUBTRACT)

part = br.part
union = L * D * T + L * T * H - L * T * T
fil_add = (R_FIL**2 - math.pi * R_FIL**2 / 4) * L
holes = 2 * math.pi * (D_HOLE / 2) ** 2 * T
slot = ((SLOT_L - SLOT_W) * SLOT_W + math.pi * (SLOT_W / 2) ** 2) * T
expected = union + fil_add - holes - slot
vol = part.volume
bb = part.bounding_box()
print(f"is_valid={part.is_valid} solids={len(part.solids())} faces={len(part.faces())} edges={len(part.edges())}")
print(f"volume={vol:.4f} expected={expected:.4f} rel_err={(vol-expected)/expected:.2e}")
print(f"  terms: union={union} fillet_add={fil_add:.4f} holes={holes:.4f} slot={slot:.4f}")
print(f"bbox min={tuple(round(v,4) for v in bb.min)} max={tuple(round(v,4) for v in bb.max)}")
gt = {}
for f in part.faces():
    gt[f.geom_type.name] = gt.get(f.geom_type.name, 0) + 1
print("face geom types:", dict(sorted(gt.items())))

step, stl = OUT / "bracket.step", OUT / "bracket.stl"
assert export_step(part, str(step)), "STEP export failed"
assert export_stl(part, str(stl), tolerance=0.01, angular_tolerance=0.1), "STL export failed"
re = import_step(str(step))
print(f"reimport volume={re.volume:.4f} rel_diff={(re.volume-vol)/vol:.2e} valid={re.is_valid} solids={len(re.solids())}")

# Preview: iso hidden-line SVG (PNG is made with magick afterwards)
visible, hidden = part.project_to_viewport((100, -120, 90))
svg = ExportSVG(unit=Unit.MM, scale=100 / max(*bb.size), line_weight=0.5)
svg.add_layer("Visible")
svg.add_layer("Hidden", line_color=(99, 99, 99), line_type=LineType.ISO_DOT)
svg.add_shape(visible, layer="Visible")
svg.add_shape(hidden, layer="Hidden")
svg.write(str(OUT / "bracket_iso.svg"))

# 2D DXF: base leg outline, top view, two holes, one dimension (overall 50)
doc = ezdxf.new("R2018", setup=True)
doc.units = ezdxf.units.MM
doc.header["$MEASUREMENT"] = 1
doc.layers.add("OUTLINE", color=7)
doc.layers.add("HOLES", color=1)
doc.layers.add("CENTER", color=3, linetype="CENTER")
doc.layers.add("DIMS", color=4)
doc.layers.add("TEXT", color=2)
msp = doc.modelspace()
x0, x1, y0, y1 = -L / 2, L / 2, 0.0, D
msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                   dxfattribs={"layer": "OUTLINE"})
for hx in (-HOLE_X, HOLE_X):
    msp.add_circle((hx, HOLE_Y), radius=D_HOLE / 2, dxfattribs={"layer": "HOLES"})
    msp.add_line((hx - 4, HOLE_Y), (hx + 4, HOLE_Y), dxfattribs={"layer": "CENTER"})
    msp.add_line((hx, HOLE_Y - 4), (hx, HOLE_Y + 4), dxfattribs={"layer": "CENTER"})
dim = msp.add_linear_dim(base=(0, -8), p1=(x0, y0), p2=(x1, y0), angle=0,
                         dimstyle="EZDXF", override={"dimtxt": 2.5, "dimasz": 2.5, "dimlfac": 1.0},  # EZDXF style default dimlfac=100 (m->cm) shows "5000"
                         dxfattribs={"layer": "DIMS"})
dim.render()
msp.add_text("BASE LEG, TOP VIEW - 2X D5.5 THRU, T=4, mm", height=2.5,
             dxfattribs={"layer": "TEXT"}).set_placement((x0, y1 + 4), align=TextEntityAlignment.LEFT)
dxf = OUT / "base_top.dxf"
doc.saveas(dxf)

# Re-open and check the DXF
d2 = ezdxf.readfile(dxf)
m2 = d2.modelspace()
counts = {}
for e in m2:
    counts[(e.dxftype(), e.dxf.layer)] = counts.get((e.dxftype(), e.dxf.layer), 0) + 1
print("dxf entities:", dict(sorted(counts.items())))
print("dxf layers:", sorted(l.dxf.name for l in d2.layers))
print("dxf insunits:", d2.header.get("$INSUNITS"))
circ = m2.query("CIRCLE")
print("circles:", [(tuple(round(v, 3) for v in c.dxf.center)[:2], round(2 * c.dxf.radius, 3)) for c in circ])
for dm in m2.query("DIMENSION"):
    print("dim measurement:", round(dm.get_measurement(), 4))
    blk = d2.blocks.get(dm.dxf.geometry)
    print("dim shown text:", [t.text for t in blk.query("MTEXT")] + [t.dxf.text for t in blk.query("TEXT")])
bx = ezdxf.bbox.extents(m2.query("LWPOLYLINE"))
print("outline extents:", tuple(round(v, 3) for v in bx.extmin)[:2], tuple(round(v, 3) for v in bx.extmax)[:2])

# DXF preview as SVG (ezdxf drawing add-on, SVG backend)
from ezdxf.addons.drawing import Frontend, RenderContext, svg as dsvg, layout, config
backend = dsvg.SVGBackend()
cfg = config.Configuration(background_policy=config.BackgroundPolicy.WHITE,
                           color_policy=config.ColorPolicy.BLACK)
Frontend(RenderContext(d2), backend, config=cfg).draw_layout(m2)
page = layout.Page(120, 90, layout.Units.mm, margins=layout.Margins.all(5))
(OUT / "base_top_dxf.svg").write_text(backend.get_string(page))
print("done")
