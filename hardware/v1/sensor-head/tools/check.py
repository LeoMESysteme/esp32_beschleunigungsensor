"""Independent checks of the generated sensor head board. Runs under the KiCad 8.0.9 Python.

It reads the saved board, the net list exported by kicad-cli and the carrier board file, not board.py.
Expected values are typed here from the data sheets. Writes verification/check.json, exits 1 on a failure.
Usage: python check.py <netlist.xml>
"""
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew

HEAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HEAD / 'tools'))
import params as P  # noqa: E402    only for the press tool
V1 = HEAD.parent
mm = pcbnew.ToMM
rows, bad = [], []


def check(name, ok, detail):
    rows.append({'check': name, 'ok': bool(ok), 'detail': detail})
    if not ok:
        bad.append(name)
    print('ok  ' if ok else 'FAIL', name, '-', detail)


b = pcbnew.LoadBoard(str(HEAD / 'board/sensor-head.kicad_pcb'))
fps = {f.GetReference(): f for f in b.GetFootprints()}
origin = b.GetDesignSettings().GetAuxOrigin()
rel = lambda p: (mm(p.x - origin.x), mm(p.y - origin.y))  # noqa: E731
pads = {(r, p.GetNumber()): p for r, f in fps.items() for p in f.Pads() if p.GetNumber()}
holes = {r: next(iter(f.Pads())) for r, f in fps.items() if r.startswith('H')}
net = {k: p.GetNetname().lstrip('/') for k, p in pads.items()}

# 1. Net list from the schematic equals the pad nets of the board.
xml = {(n.get('ref'), n.get('pin')): e.get('name').lstrip('/') for e in ET.parse(sys.argv[1]).findall('.//nets/net') for n in e}
diff = {k: (xml.get(k), net.get(k)) for k in set(xml) | set(net) if xml.get(k) != net.get(k)}
check('schematic net list = board pads', not diff, f'{len(net)} pads, {len(diff)} differences {diff or ""}')

# 2. IIS3DWB pins: DS12569 Rev 8, table 1 page 3 and table 2 page 4.
want = {'1': 'SDO', '2': 'GND', '3': 'GND', '4': None, '5': 'VS', '6': 'GND', '7': 'GND', '8': 'VS', '9': None, '10': None, '11': None, '12': 'CS_U', '13': 'SPC', '14': 'SDI'}
wrong = {k: net['U1', k] for k, v in want.items() if (net['U1', k] != v if v else not net['U1', k].startswith('unconnected-'))}
check('U1 pins against the data sheet', not wrong, f'14 pins, wrong: {wrong or "none"}')

# 3. Contact by contact: carrier P4 -> cable contact -> head pad -> series part -> sensor pin.
carrier = pcbnew.LoadBoard(str(V1 / 'carrier/carrier.kicad_pcb'))
p4 = {p.GetNumber(): p.GetNetname().lstrip('/') for f in carrier.GetFootprints() if f.GetReference() == 'P4' for p in f.Pads()}
cnet = {(f.GetReference(), p.GetNumber()): p.GetNetname().lstrip('/') for f in carrier.GetFootprints() for p in f.Pads()}


def across(ref, n):   # far side of a two-pad part on the carrier
    a, z = cnet[ref, '1'], cnet[ref, '2']
    return z if a == n else a if z == n else None


host = {'1': across('R30', p4['1']), '2': across('R15', p4['2']), '3': across('R29', p4['3']), '4': p4['4'], '5': across('R14', p4['5']), '6': across('R36', p4['6'])}
role = {'1': ('MOSI', 'MOSI', '14'), '2': ('HEAD_CS', 'CS', '12'), '3': ('SCK', 'SCK', '13'), '4': ('GND', 'GND', '6'), '5': ('MISO', 'MISO', '1'), '6': ('HEAD_3V3', '3V3', '8')}
array = {'1': '8', '2': '7', '3': '6', '4': '5'}


def sensor_side(n):
    if n == '3V3':
        return net['R1', '2']
    for a, z in array.items():
        if net['RN1', a] == n:
            return net['RN1', z]
    return n


table = []
for c, (h, s, pin) in role.items():
    ok = host[c] == h and net['J1', c] == s and sensor_side(s) == net['U1', pin]
    table.append({'contact': c, 'carrier net': p4[c], 'host net': host[c], 'head pad': net['J1', c], 'sensor pin': pin, 'sensor net': net['U1', pin], 'ok': ok})
check('carrier P4 to sensor, contact by contact', all(t['ok'] for t in table), f'{sum(t["ok"] for t in table)} of 6 contacts')

# 4. Silkscreen: number beside each pad, legend = number + cable colour (Binder 77 3505 0000 50706-0500, page 1).
colour = {'1': 'WH', '2': 'BN', '3': 'GN', '4': 'YE', '5': 'GY', '6': 'PK'}
texts = [(d.GetText(), rel(d.GetPosition())) for d in b.GetDrawings() if d.GetClass() == 'PCB_TEXT']
legend = {t for t, _ in texts}
near = {c: min((math.dist(rel(pads['J1', c].GetPosition()), q), t) for t, q in texts if t in colour)[1] for c in colour}
check('silkscreen numbers and colours', {w for t in legend for w in t.split()} >= {c + k for c, k in colour.items()} and all(near[c] == c for c in colour), f'nearest number to each pad: {near}')

# 5. LGA land pattern in the sensor's own frame: pin 1 top left, X along 3.0 mm, Y towards pins 12-14.
u = fps['U1']
ang = math.radians(u.GetOrientationDegrees())
exp = {str(i + 1): p for i, p in enumerate(
    [(-1.1625, y) for y in (.75, .25, -.25, -.75)] + [(x, -.9125) for x in (-.5, 0, .5)] + [(1.1625, y) for y in (-.75, -.25, .25, .75)] + [(x, .9125) for x in (.5, 0, -.5)])}
err = 0
for n, (ex, ey) in exp.items():
    x, y = rel(pads['U1', n].GetPosition())
    x, y = x, -y                                   # y up
    lx, ly = x * math.cos(-ang) - y * math.sin(-ang), x * math.sin(-ang) + y * math.cos(-ang)
    err = max(err, math.dist((lx, ly), (ex, ey)))
size = {tuple(sorted((round(mm(p.GetSize().x), 3), round(mm(p.GetSize().y), 3)))) for (r, _), p in pads.items() if r == 'U1'}
check('LGA-14 land positions and pin 1', err < .001, f'largest deviation {err * 1000:.1f} um from the centres of DS12569 figure 22')
check('LGA-14 land size (TN0018 3.7: pad + 0.1 mm)', size == {(.35, .575)}, f'{size}')
cx, cy = rel(u.GetPosition())
check('sensor on the stud axis', math.hypot(cx, cy) < .001, f'offset {math.hypot(cx, cy):.3f} mm')
xaxis = (round(math.cos(ang), 3), round(math.sin(ang), 3))   # y up
check('axes on the silkscreen', xaxis == (0, 1), f'X points to {xaxis} (y up), so Y points to (-1, 0), away from the cable')

# 6. Nothing under the sensor on the top layer, no signal on the bottom layer, no part below.
tracks = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK']
vias = [t for t in b.GetTracks() if t.GetClass() == 'PCB_VIA']
inner = [t for t in tracks if any(abs(x) < .6 and abs(y) < .84 for k in range(21) for x, y in [rel(pcbnew.VECTOR2I(
    int(t.GetStart().x + (t.GetEnd().x - t.GetStart().x) * k / 20), int(t.GetStart().y + (t.GetEnd().y - t.GetStart().y) * k / 20)))])]
under = [v for v in vias if abs(rel(v.GetPosition())[0]) < 1.55 and abs(rel(v.GetPosition())[1]) < 1.8]
check('no track or via under the sensor (TN0018 3.1, 3.9)', not inner and not under, f'{len(inner)} tracks, {len(under)} vias')
check('bottom side: GND only, no parts', all(t.GetLayer() == pcbnew.F_Cu for t in tracks) and {v.GetNetname() for v in vias} == {'GND'} and all(f.GetLayer() == pcbnew.F_Cu for f in fps.values()) and all(z.GetNetname() == 'GND' for z in b.Zones() if not z.GetIsRuleArea()),
      f'{len(tracks)} track pieces on top, {len(vias)} GND vias')
plane = next(z for z in b.Zones() if not z.GetIsRuleArea())
area = mm(mm(plane.GetFilledArea()))
check('bottom GND plane', area > 120, f'{area:.0f} mm2 filled of {math.pi * 49:.0f} mm2 board')

# 7. Manufacturing limits, compared with JLCPCB's published two-layer capabilities.
w_min = min(mm(t.GetWidth()) for t in tracks)
drill = min(mm(v.GetDrillValue()) for v in vias)
ring = min((mm(v.GetWidth()) - mm(v.GetDrillValue())) / 2 for v in vias)


def outline(p):
    """Copper outline of a pad relative to the board centre, also for turned pads."""
    q = p.GetEffectivePolygon().Outline(0)
    return [rel(q.CPoint(i)) for i in range(q.PointCount())]


rmax = max(math.hypot(*q) for p in pads.values() for q in outline(p))
# rectangle distances: exact for the parallel pads (rounded corners only add distance), on the safe side for D3
bb = {k: (p.GetBoundingBox(), p) for k, p in pads.items()}
gap, web = 9, 9
for i, (k1, (r1, p1)) in enumerate(bb.items()):
    for k2, (r2, p2) in list(bb.items())[i + 1:]:
        dx = max(0, mm(max(r1.GetLeft(), r2.GetLeft()) - min(r1.GetRight(), r2.GetRight())))
        dy = max(0, mm(max(r1.GetTop(), r2.GetTop()) - min(r1.GetBottom(), r2.GetBottom())))
        d = math.hypot(dx, dy)
        gap = min(gap, d)
        web = min(web, d - mm(p1.GetSolderMaskExpansion() + p2.GetSolderMaskExpansion()))
drilled = [(rel(v.GetPosition()), mm(v.GetDrillValue())) for v in vias] + [(rel(p.GetPosition()), mm(p.GetDrillSize().x)) for p in holes.values()]
h2h = min(math.dist(p1, p2) - (d1 + d2) / 2 for i, (p1, d1) in enumerate(drilled) for p2, d2 in drilled[i + 1:])
for name, val, lim in (('track width', w_min, .127), ('pad to pad gap', gap, .127), ('solder mask web', web, .10), ('via drill', drill, .20), ('via annular ring', ring, .125),
                       ('hole to hole', h2h, .50), ('copper to board edge', 7 - rmax, .20)):
    check(name, val >= lim - 5e-4, f'{val:.3f} mm, limit {lim} mm')
heights = [mm(d.GetTextHeight()) for d in b.GetDrawings() if d.GetClass() == 'PCB_TEXT']
check('silkscreen text height', min(heights) >= .8, f'{min(heights):.2f} mm, limit 0.8 mm')

# Alignment pins 1 m6 (1.002 to 1.008). Holes +-0.08, their place +-0.05, bores in the head +-0.02. H2 is a slot along the line to H1.
(x1, y1), (x2, y2) = (rel(holes[h].GetPosition()) for h in ('H1', 'H2'))
span = math.hypot(x2 - x1, y2 - y1)
d1, d2 = mm(holes['H1'].GetDrillSize().x), mm(holes['H2'].GetDrillSize().y)
long = mm(holes['H2'].GetDrillSize().x)
a = holes['H2'].GetOrientation().AsRadians()
aim = abs((x1 - x2) * math.sin(a) + (y1 - y2) * math.cos(a)) / span
check('slot H2 points at H1', aim < .01, f'off by {math.degrees(math.asin(aim)):.2f} degrees')
loose, reach = min(d1, d2) - .08 - 1.008, (long - .08 - 1.008) / 2
check('board drops over both pins', loose > 0 and reach >= .12, f'smallest play {loose:.3f} mm in H1 and across the slot, +-{reach:.2f} mm along the slot against 0.12 mm of position error')
play = (d1 + .08 - 1.002) / 2 + (d2 + .08 - 1.002) / 2 + 2 * .05 + 2 * .02
turn = math.degrees(math.atan(play / span))
check('rotation of the board on its two pins', turn < 2, f'pins {span:.2f} mm apart, worst case {turn:.1f} degrees = {100 * math.sin(math.radians(turn)):.1f} % cross-axis error')
# Feet of the press tool: no pad under a foot, even when tool and board lie off centre against each other
slack = math.degrees(P.TOOL_PLAY / P.TOOL_RI)
free = 9.
for (ref, n), p in pads.items():
    for x, y in outline(p):
        w = math.degrees(math.atan2(-y, x)) % 360
        if any(lo - slack <= w <= hi + slack for lo, hi in P.TOOL_FEET):
            free = min(free, P.TOOL_RI - P.TOOL_PLAY - math.hypot(x, y))
check('press tool clear of all pads', free >= 0, f'{free:.2f} mm left with {P.TOOL_PLAY} mm of play')
# 0.4 mm on the top and 0.5 mm in the plane between GND copper and everything that touches the head
gndtop = min(math.dist(rel(v.GetPosition()), rel(p.GetPosition())) - mm(v.GetWidth()) / 2 - mm(p.GetSize().x) / 2 for v in vias for p in holes.values())
h1 = holes['H1']
j4 = pads['J1', '4'].GetBoundingBox()
left = rel(h1.GetPosition())[0] - mm(h1.GetSize().x) / 2 - (mm(j4.GetRight()) - mm(origin.x))
c3 = pads['C3', '2'].GetBoundingBox()
hx, hy = rel(holes['H2'].GetPosition())
q = rel(c3.GetCenter())
gndpad = math.hypot(max(0, abs(hx - q[0]) - mm(c3.GetWidth()) / 2), max(0, abs(hy - q[1]) - mm(c3.GetHeight()) / 2)) - mm(holes['H2'].GetSize().y) / 2
check('GND copper to the head pins', min(gndtop, gndpad, left) >= .25, f'via {gndtop:.2f} mm, C3 {gndpad:.2f} mm, solder pad 4 {left:.2f} mm, plane 0.5 mm')
check('ESD path', net['D3', '1'] == 'GND' and net['D3', '2'] == net['H1', '1'] == 'HEAD' and sum(v == 'HEAD' for v in net.values()) == 2, 'GND - D3 - HEAD - pin H1, nothing else on HEAD')

# 8. Copper lengths and decoupling distances.
length = {}
for t in tracks:
    length[t.GetNetname().lstrip('/')] = length.get(t.GetNetname().lstrip('/'), 0) + mm(t.GetLength())
dist = lambda a, z: math.dist(rel(pads[a].GetPosition()), rel(pads[z].GetPosition()))  # noqa: E731
near = {'C1 to VDD pin 8': round(dist(('C1', '1'), ('U1', '8')), 2), 'C2 to VDD_IO pin 5': round(dist(('C2', '1'), ('U1', '5')), 2), 'C2 to GND pin 6': round(dist(('C2', '2'), ('U1', '6')), 2)}
check('decoupling within 1.6 mm of its pin', max(near.values()) <= 1.6, str(near))
(HEAD / 'verification').mkdir(exist_ok=True)
(HEAD / 'verification/check.json').write_text(json.dumps({'checks': rows, 'contacts': table, 'copper_mm': {k: round(v, 2) for k, v in sorted(length.items())}}, indent=1) + '\n', encoding='utf8', newline='\n')

# 9. Links of the page.
page = HEAD / 'README.md'
if page.exists():
    dead = [p for p in re.findall(r'\]\(([^)#]+)[^)]*\)', page.read_text('utf8')) if not p.startswith('http') and not (HEAD / p).exists()]
    print('dead links:', dead or 'none')
    if dead:
        bad.append('links')
sys.exit(bool(bad))
