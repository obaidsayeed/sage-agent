"""Write a minimal KiCad 10 schematic for VIN-R1-D1-R2-GND using labels on pin ends.

Run with any python3 (no pcbnew needed):  python3 -I make_sch.py <out.kicad_sch>
"""
import os
import re
import sys
import uuid

out = sys.argv[1]
LIB = os.path.expanduser(
    "~/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/Device.kicad_sym")
src = open(LIB, encoding="utf-8").read()


def extract(name):
    """Return the balanced (symbol "name" ...) block from the library."""
    m = re.search(r'\n\t\(symbol "%s"\n' % re.escape(name), src)
    i, depth, j = m.start() + 1, 0, m.start() + 1
    in_str = False
    while True:
        c = src[j]
        if c == '"' and src[j - 1] != "\\":
            in_str = not in_str
        elif not in_str:
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
        j += 1
    blk = src[i:j + 1]
    return blk.replace('(symbol "%s"' % name, '(symbol "Device:%s"' % name, 1)


U = lambda: str(uuid.uuid4())
root = U()
parts = []
# (lib, ref, value, footprint, x, y, rot, [(pin, dx, dy_lib)])
# Lib coordinates are Y-up; sheet coordinates are Y-down -> sheet_y = y - dy_lib.
R_PINS = [("1", 0, 3.81), ("2", 0, -3.81)]
LED_PINS = [("1", -3.81, 0), ("2", 3.81, 0)]  # 1 = K, 2 = A
comps = [
    ("R", "R1", "1k", "Resistor_SMD:R_0805_2012Metric", 50.8, 50.8, 0, R_PINS),
    ("LED", "D1", "LED", "LED_SMD:LED_0805_2012Metric", 63.5, 50.8, 0, LED_PINS),
    ("R", "R2", "1k", "Resistor_SMD:R_0805_2012Metric", 76.2, 50.8, 0, R_PINS),
]
net_of = {("R1", "1"): "VIN", ("R1", "2"): "N_LED_A", ("D1", "2"): "N_LED_A",
          ("D1", "1"): "N_LED_K", ("R2", "1"): "N_LED_K", ("R2", "2"): "GND"}

body = []
for lib, ref, val, fp, x, y, rot, pins in comps:
    pin_s = "".join('\n\t\t(pin "%s" (uuid "%s"))' % (p, U()) for p, _, _ in pins)
    body.append('''\t(symbol (lib_id "Device:%s") (at %g %g %d) (unit 1)
\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
\t\t(uuid "%s")
\t\t(property "Reference" "%s" (at %g %g 0) (effects (font (size 1.27 1.27))))
\t\t(property "Value" "%s" (at %g %g 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "%s" (at %g %g 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(property "Datasheet" "~" (at %g %g 0) (effects (font (size 1.27 1.27)) (hide yes)))%s
\t\t(instances (project "tiny" (path "/%s" (reference "%s") (unit 1))))
\t)''' % (lib, x, y, rot, U(), ref, x + 2.54, y - 6, val, x + 2.54, y + 6,
          fp, x, y, x, y, pin_s, root, ref))
    for p, dx, dy in pins:
        px, py = x + dx, y - dy
        net = net_of[(ref, p)]
        body.append('\t(label "%s" (at %g %g 0) (effects (font (size 1.27 1.27)) '
                    '(justify left bottom)) (uuid "%s"))' % (net, px, py, U()))

sch = '''(kicad_sch (version 20250114) (generator "eeschema") (generator_version "10.0")
\t(uuid "%s")
\t(paper "A4")
\t(lib_symbols
%s
%s
\t)
%s
\t(sheet_instances (path "/" (page "1")))
)
''' % (root, extract("R"), extract("LED"), "\n".join(body))
open(out, "w", encoding="utf-8").write(sch)
print("wrote", out)
