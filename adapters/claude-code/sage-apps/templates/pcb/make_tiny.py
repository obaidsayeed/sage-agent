"""Build a tiny 30x20 mm 2-layer board with KiCad 10 pcbnew.

Circuit: VIN -> R1 -> D1 (LED, A->K) -> R2 -> GND. GND via to a B.Cu pour.
Run:  PYTHONDONTWRITEBYTECODE=1 <kicad python3.9> -I -B make_tiny.py <out.kicad_pcb>
"""
import os
import sys

import pcbnew as p

out = os.path.abspath(sys.argv[1])
FPDIR = os.path.expanduser(
    "~/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
MM = p.FromMM
X0, Y0, W, H = 100.0, 100.0, 30.0, 20.0  # board origin and size in mm

board = p.NewBoard(out)

# 1. Board outline on Edge.Cuts (rectangle).
edge = p.PCB_SHAPE(board)
edge.SetShape(p.SHAPE_T_RECT)
edge.SetStart(p.VECTOR2I_MM(X0, Y0))
edge.SetEnd(p.VECTOR2I_MM(X0 + W, Y0 + H))
edge.SetLayer(p.Edge_Cuts)
edge.SetWidth(MM(0.1))
board.Add(edge)

# 2. Nets: create and add to the board BEFORE assigning them.
nets = {}
for name in ("VIN", "N_LED_A", "N_LED_K", "GND"):
    # Schematic local labels on the root sheet become "/NAME" nets.
    ni = p.NETINFO_ITEM(board, "/" + name)
    board.Add(ni)
    nets[name] = ni


def place(lib, fpname, ref, val, x, y, rot=0.0):
    fp = p.FootprintLoad(os.path.join(FPDIR, lib + ".pretty"), fpname)
    if fp is None:
        raise SystemExit("footprint not found: %s:%s" % (lib, fpname))
    fp.SetFPID(p.LIB_ID(lib, fpname))  # keep lib nickname for DRC lib checks
    fp.SetReference(ref)
    fp.SetValue(val)
    fp.SetPosition(p.VECTOR2I_MM(x, y))
    fp.SetOrientationDegrees(rot)
    board.Add(fp)
    return fp


ym = Y0 + 7.0
r1 = place("Resistor_SMD", "R_0805_2012Metric", "R1", "1k", X0 + 7, ym)
d1 = place("LED_SMD", "LED_0805_2012Metric", "D1", "LED", X0 + 15, ym, 180)
r2 = place("Resistor_SMD", "R_0805_2012Metric", "R2", "1k", X0 + 23, ym)

# LED_0805: pad 1 = K, pad 2 = A. Rotated 180 deg so A faces R1.
# FOOTPRINT objects are not hashable: use a list, not a dict.
assign = [(r1, "1", "VIN"), (r1, "2", "N_LED_A"), (d1, "2", "N_LED_A"),
          (d1, "1", "N_LED_K"), (r2, "1", "N_LED_K"), (r2, "2", "GND")]
for fp, pad, net in assign:
    fp.FindPadByNumber(pad).SetNet(nets[net])


def pad_pos(fp, n):
    return fp.FindPadByNumber(n).GetPosition()


def track(a, b, net, layer=p.F_Cu, width=0.25):
    t = p.PCB_TRACK(board)
    t.SetStart(a)
    t.SetEnd(b)
    t.SetWidth(MM(width))
    t.SetLayer(layer)
    t.SetNet(nets[net])
    board.Add(t)


track(pad_pos(r1, "2"), pad_pos(d1, "2"), "N_LED_A")
track(pad_pos(d1, "1"), pad_pos(r2, "1"), "N_LED_K")

# GND: short track from R2 pad 2 down to a through via, which reaches B.Cu.
r2p2 = pad_pos(r2, "2")
via_pos = p.VECTOR2I(r2p2.x, r2p2.y + MM(3.0))
track(r2p2, via_pos, "GND")
via = p.PCB_VIA(board)
via.SetPosition(via_pos)
via.SetViaType(p.VIATYPE_THROUGH)
via.SetLayerPair(p.F_Cu, p.B_Cu)
via.SetDrill(MM(0.4))
via.SetWidth(MM(0.8))
via.SetNet(nets["GND"])
board.Add(via)

# 3. GND copper pour on B.Cu, inset 0.5 mm from the board edge.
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

filler = p.ZONE_FILLER(board)
ok_fill = filler.Fill(board.Zones())

ok_save = p.SaveBoard(out, board)
print("fill:", ok_fill, "save:", ok_save, "->", out)
print("footprints:", [f.GetReference() + "=" + f.GetFPIDAsString() for f in board.GetFootprints()])
print("tracks:", len(board.GetTracks()), "zones:", len(board.Zones()),
      "nets:", board.GetNetCount())
