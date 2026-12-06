"""Test part: 60x40x10 plate, 4x D5 corner through-holes at 6 mm from edges,
R3 outer vertical edges, 20x10x3 pocket in top center. Units: mm. Z up, bottom at Z=0."""
import math, sys, time
from pathlib import Path
from build123d import (BuildPart, BuildSketch, Box, Rectangle, Locations, Hole,
                       Mode, Axis, Align, fillet, extrude, export_step, export_stl,
                       import_step, ExportSVG, LineType, Unit)

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "out").resolve()
OUT.mkdir(parents=True, exist_ok=True)
L, W, H = 60.0, 40.0, 10.0
t0 = time.time()

with BuildPart() as plate:
    Box(L, W, H, align=(Align.CENTER, Align.CENTER, Align.MIN))       # z 0..10
    fillet(plate.edges().filter_by(Axis.Z), radius=3)                    # 4 outer vertical edges
    with Locations(plate.faces().sort_by(Axis.Z)[-1]):                   # top face, z=10
        with Locations((-L/2+6, -W/2+6), (L/2-6, -W/2+6), (-L/2+6, W/2-6), (L/2-6, W/2-6)):
            Hole(radius=2.5)                                             # through-all by default
    with BuildSketch(plate.faces().sort_by(Axis.Z)[-1]):
        Rectangle(20, 10)
    extrude(amount=-3, mode=Mode.SUBTRACT)                               # pocket 3 deep

part = plate.part
expected = L*W*H - 4*math.pi*2.5**2*H - 4*(3**2 - math.pi*3**2/4)*H - 20*10*3
vol = part.volume
bb = part.bounding_box()
print(f"build_s={time.time()-t0:.2f}")
print(f"is_valid={part.is_valid} solids={len(part.solids())} faces={len(part.faces())}")
print(f"volume={vol:.4f} expected={expected:.4f} rel_err={(vol-expected)/expected:.2e}")
print(f"bbox min={tuple(round(v,4) for v in bb.min)} max={tuple(round(v,4) for v in bb.max)}")
print("face geom types:", sorted({f.geom_type.name if hasattr(f.geom_type,'name') else str(f.geom_type) for f in part.faces()}))

step = OUT / "plate_b123d.step"
stl = OUT / "plate_b123d.stl"
assert export_step(part, str(step)), "STEP export failed"
assert export_stl(part, str(stl), tolerance=0.01, angular_tolerance=0.1), "STL export failed"
re = import_step(str(step))
rv = re.volume
print(f"reimport volume={rv:.4f} rel_diff={(rv-vol)/vol:.2e} valid={re.is_valid}")

# Preview: isometric hidden-line SVG projection
view_port_origin = (100, -120, 90)
visible, hidden = part.project_to_viewport(view_port_origin)
max_dim = max(*bb.size)
svg = ExportSVG(unit=Unit.MM, scale=100/max_dim, line_weight=0.5)
svg.add_layer("Visible")
svg.add_layer("Hidden", line_color=(99, 99, 99), line_type=LineType.ISO_DOT)
svg.add_shape(visible, layer="Visible")
svg.add_shape(hidden, layer="Hidden")
svg.write(str(OUT / "plate_b123d_iso.svg"))
# Top view (looking down -Z)
v2, h2 = part.project_to_viewport((0, 0, 100), viewport_up=(0, 1, 0))
svg2 = ExportSVG(unit=Unit.MM, scale=100/max_dim, line_weight=0.5)
svg2.add_layer("Visible"); svg2.add_layer("Hidden", line_color=(99, 99, 99), line_type=LineType.ISO_DOT)
svg2.add_shape(v2, layer="Visible"); svg2.add_shape(h2, layer="Hidden")
svg2.write(str(OUT / "plate_b123d_top.svg"))
print(f"total_s={time.time()-t0:.2f}")
