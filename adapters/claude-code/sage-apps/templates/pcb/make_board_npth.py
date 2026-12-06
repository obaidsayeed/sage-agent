"""Build a 40x25 mm 2-layer LED board with KiCad 10 pcbnew (from make_tiny.py).

Circuit: J1 pin 1 = VIN, pin 2 = GND.
  Branch 1: VIN -> R1 -> D1 (A->K) -> GND
  Branch 2: VIN -> R2 -> D2 (A->K) -> GND
LED cathodes reach the B.Cu GND pour through vias. J1 pin 2 (THT) joins it directly.
4x M3 mounting holes at 3.5 mm from each corner.
Run:  PYTHONDONTWRITEBYTECODE=1 <kicad python3.9> -I -B make_board.py <out.kicad_pcb>
"""
import os
import sys

import pcbnew as p

out = os.path.abspath(sys.argv[1])
FPDIR = os.path.expanduser(
    "~/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
MM = p.FromMM
X0, Y0, W, H = 100.0, 100.0, 40.0, 25.0  # board origin and size in mm
TW = 0.3  # track width, mm

board = p.NewBoard(out)

# 1. Board outline on Edge.Cuts.
edge = p.PCB_SHAPE(board)
edge.SetShape(p.SHAPE_T_RECT)
edge.SetStart(p.VECTOR2I_MM(X0, Y0))
edge.SetEnd(p.VECTOR2I_MM(X0 + W, Y0 + H))
edge.SetLayer(p.Edge_Cuts)
edge.SetWidth(MM(0.1))
board.Add(edge)

# 2. Nets (added to the board before assignment).
nets = {}
for name in ("VIN", "N_D1_A", "N_D2_A", "GND"):
    ni = p.NETINFO_ITEM(board, "/" + name)
    board.Add(ni)
    nets[name] = ni


def place(lib, fpname, ref, val, x, y, rot=0.0):
    fp = p.FootprintLoad(os.path.join(FPDIR, lib + ".pretty"), fpname)
    if fp is None:
        raise SystemExit("footprint not found: %s:%s" % (lib, fpname))
    fp.SetFPID(p.LIB_ID(lib, fpname))
    fp.SetReference(ref)
    fp.SetValue(val)
    fp.SetPosition(p.VECTOR2I_MM(x, y))
    fp.SetOrientationDegrees(rot)
    board.Add(fp)
    return fp


yb1, yb2 = Y0 + 9.0, Y0 + 16.0  # branch rows
j1 = place("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical",
           "J1", "VIN/GND", X0 + 10.0, Y0 + 11.23)
r1 = place("Resistor_SMD", "R_0805_2012Metric", "R1", "1k", X0 + 18, yb1)
d1 = place("LED_SMD", "LED_0805_2012Metric", "D1", "LED", X0 + 25, yb1, 180)
r2 = place("Resistor_SMD", "R_0805_2012Metric", "R2", "1k", X0 + 18, yb2)
d2 = place("LED_SMD", "LED_0805_2012Metric", "D2", "LED", X0 + 25, yb2, 180)

holes = []
for i, (hx, hy) in enumerate(((X0 + 3.5, Y0 + 3.5), (X0 + W - 3.5, Y0 + 3.5),
                              (X0 + W - 3.5, Y0 + H - 3.5), (X0 + 3.5, Y0 + H - 3.5))):
    holes.append(place("MountingHole", "MountingHole_3.2mm_M3",
                       "H%d" % (i + 1), "MountingHole", hx, hy))
    if hy < Y0 + H / 2:
        # The library puts the F.SilkS reference 4.15 mm above the hole.
        # For the top row that is outside the board: move it below the hole.
        holes[-1].Reference().SetPosition(p.VECTOR2I_MM(hx, hy + 4.15))

# LED_0805: pad 1 = K, pad 2 = A. Rotated 180 deg so A faces the resistor.
assign = [(j1, "1", "VIN"), (j1, "2", "GND"),
          (r1, "1", "VIN"), (r1, "2", "N_D1_A"), (d1, "2", "N_D1_A"), (d1, "1", "GND"),
          (r2, "1", "VIN"), (r2, "2", "N_D2_A"), (d2, "2", "N_D2_A"), (d2, "1", "GND")]
for fp, pad, net in assign:
    fp.FindPadByNumber(pad).SetNet(nets[net])


def pp(fp, n):
    return fp.FindPadByNumber(n).GetPosition()


def track(a, b, net, layer=p.F_Cu, width=TW):
    t = p.PCB_TRACK(board)
    t.SetStart(a)
    t.SetEnd(b)
    t.SetWidth(MM(width))
    t.SetLayer(layer)
    t.SetNet(nets[net])
    board.Add(t)


def via(pos, net):
    v = p.PCB_VIA(board)
    v.SetPosition(pos)
    v.SetViaType(p.VIATYPE_THROUGH)
    v.SetLayerPair(p.F_Cu, p.B_Cu)
    v.SetDrill(MM(0.4))
    v.SetWidth(MM(0.8))
    v.SetNet(nets[net])
    board.Add(v)


# VIN: J1 pin 1 -> vertical bus at x = X0 + 14 -> R1 pad 1 and R2 pad 1.
j1p1 = pp(j1, "1")
bus_x = MM(X0 + 14.0)
r1p1, r2p1 = pp(r1, "1"), pp(r2, "1")
k_mid = p.VECTOR2I(bus_x, j1p1.y)
k_top = p.VECTOR2I(bus_x, r1p1.y)
k_bot = p.VECTOR2I(bus_x, r2p1.y)
track(j1p1, k_mid, "VIN")
track(k_mid, k_top, "VIN")
track(k_top, r1p1, "VIN")
track(k_mid, k_bot, "VIN")
track(k_bot, r2p1, "VIN")

# Resistor -> LED anode.
track(pp(r1, "2"), pp(d1, "2"), "N_D1_A")
track(pp(r2, "2"), pp(d2, "2"), "N_D2_A")

# LED cathode -> via -> B.Cu GND pour.
for d in (d1, d2):
    k = pp(d, "1")
    vpos = p.VECTOR2I(k.x + MM(3.0), k.y)
    track(k, vpos, "GND")
    via(vpos, "GND")

# 3. GND pour on B.Cu, inset 0.5 mm from the board edge.
zone = p.ZONE(board)
zone.SetLayer(p.B_Cu)
zone.SetNet(nets["GND"])
ol = zone.Outline()
ol.NewOutline()
ins = 0.5
for x, y in ((X0 + ins, Y0 + ins), (X0 + W - ins, Y0 + ins),
             (X0 + W - ins, Y0 + H - ins), (X0 + ins, Y0 + H - ins)):
    ol.Append(MM(x), MM(y))
zone.SetLocalClearance(MM(0.3))
zone.SetMinThickness(MM(0.25))
board.Add(zone)

ok_fill = p.ZONE_FILLER(board).Fill(board.Zones())
ok_save = p.SaveBoard(out, board)
# A fill on the in-memory NewBoard() does not knock out the NPTH mounting
# holes (DRC: hole_clearance, actual 0.0000 mm). Reload the saved board and
# fill again; that fill keeps the pour 0.25 mm from the holes.
board = p.LoadBoard(out)
ok_fill = p.ZONE_FILLER(board).Fill(board.Zones())
ok_save = ok_save and p.SaveBoard(out, board)
fill = board.Zones()[0].GetFilledPolysList(p.B_Cu)
print("hole centres inside GND fill:",
      [fill.Contains(f.GetPosition()) for f in board.GetFootprints()
       if f.GetReference().startswith("H")])
print("fill:", ok_fill, "save:", ok_save, "->", out)
for f in board.GetFootprints():
    pads = ["%s:%s@(%.3f,%.3f)" % (pd.GetNumber() or '""', pd.GetNetname() or "-",
                                   p.ToMM(pd.GetPosition().x), p.ToMM(pd.GetPosition().y))
            for pd in f.Pads()]
    print(f.GetReference(), f.GetFPIDAsString(), "rot=%g" % f.GetOrientationDegrees(), pads)
print("hole refs:", [(f.GetReference(), round(p.ToMM(f.Reference().GetPosition().y), 2))
                     for f in board.GetFootprints() if f.GetReference().startswith("H")])
print("tracks+vias:", len(board.GetTracks()),
      "track widths(mm):", sorted({round(p.ToMM(t.GetWidth()), 3) for t in board.GetTracks()
                                  if t.Type() == p.PCB_TRACE_T}),
      "zones:", len(board.Zones()), "nets:", board.GetNetCount())
