"""Labelled layout figure from the routed board: tracks, pads and vias by net, axes and wire colours.

Usage: "<KiCad 8>\\bin\\python.exe" hardware/v1/sensor-head/tools/layout_figure.py     writes board/layout.svg and crops board/schematic.svg
"""
import re
import sys
from pathlib import Path

import pcbnew

HEAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HEAD / 'tools'))
import params as P  # noqa: E402

K, CX, CY = 56, 500, 510
INK, SOFT = '#1c2733', '#4a5866'
NETS = [('SCK', '#1f7a3d'), ('MOSI', '#7a5cc4'), ('CS', '#8a4b22'), ('MISO', '#5b6b7a'), ('3V3', '#c2407a'), ('VS', '#d9822b'), ('GND', '#2b6cb0'), ('HEAD', '#0f8a8a')]
ALIAS = {'SPC': 'SCK', 'SDI': 'MOSI', 'SDO': 'MISO'}     # sensor side of the series resistors
colour = lambda net: next((c for k, c in NETS if k in ALIAS.get(net.replace('/', ''), net.replace('/', ''))), '#98a3ad')  # noqa: E731
mm = lambda v: (v.x / 1e6 - 100, v.y / 1e6 - 100)  # noqa: E731
X, Y = lambda x: CX + x * K, lambda y: CY + y * K  # noqa: E731


def main():
    b = pcbnew.LoadBoard(str(HEAD / 'board/sensor-head.kicad_pcb'))
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1240 960" font-family="Segoe UI, Arial, sans-serif">', '<rect width="1240" height="960" fill="#ffffff"/>']
    text = lambda x, y, t, z=14, c=INK, a='start', w=400: o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{z}" fill="{c}" text-anchor="{a}" font-weight="{w}">{t}</text>')  # noqa: E731
    text(40, 40, 'Sensor head board, front copper by net', 22, w=600)
    text(40, 64, f'Drawn from the KiCad board. Ø{P.PCB_D:g} mm, two layers. The back is one ground plane, open only around the two pin holes.', 14, SOFT)
    o.append(f'<circle cx="{CX}" cy="{CY}" r="{P.PCB_D / 2 * K}" fill="#f1f5f2" stroke="{INK}" stroke-width="2"/>')
    used = set()
    for t in b.GetTracks():
        c = colour(t.GetNetname())
        used.add(c)
        (x1, y1), (x2, y2) = mm(t.GetStart()), mm(t.GetEnd())
        if t.GetClass() == 'PCB_VIA':
            continue
        o.append(f'<line x1="{X(x1):.1f}" y1="{Y(y1):.1f}" x2="{X(x2):.1f}" y2="{Y(y2):.1f}" stroke="{c}" stroke-width="{t.GetWidth() / 1e6 * K:.1f}" stroke-linecap="round" stroke-opacity=".62"/>')
    for t in b.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            x, y = mm(t.GetPosition())
            o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{t.GetWidth() / 2e6 * K:.1f}" fill="{colour(t.GetNetname())}"/><circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{t.GetDrillValue() / 2e6 * K:.1f}" fill="#ffffff"/>')
    for f in b.GetFootprints():
        ref = f.GetReference()
        for p in f.Pads():
            q = p.GetEffectivePolygon(pcbnew.F_Cu, pcbnew.ERROR_INSIDE) if p.GetEffectivePolygon.__doc__ and 'aLayer' in p.GetEffectivePolygon.__doc__ else p.GetEffectivePolygon()
            line = q.Outline(0)
            pts = ' '.join(f'{X(line.CPoint(i).x / 1e6 - 100):.1f},{Y(line.CPoint(i).y / 1e6 - 100):.1f}' for i in range(line.PointCount()))
            net = p.GetNetname()
            c = colour(net) if net and 'unconnected' not in net else '#b6bfc7'
            used.add(c)
            o.append(f'<polygon points="{pts}" fill="{c}"/>')
            x, y = mm(p.GetPosition())
            if p.GetDrillSize().x:
                w, h = p.GetDrillSize().x / 1e6 * K, p.GetDrillSize().y / 1e6 * K
                o.append(f'<rect x="{X(x) - w / 2:.1f}" y="{Y(y) - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h / 2:.1f}" fill="#ffffff" stroke="{SOFT}" stroke-width="1.2" '
                         f'transform="rotate({-p.GetOrientation().AsDegrees():.1f} {X(x):.1f} {Y(y):.1f})"/>')
            if ref in ('U1', 'D1', 'RN1'):
                text(X(x), Y(y) + 3.5, p.GetNumber(), 10, '#ffffff', 'middle', 600)
    # Body of the sensor and pin 1
    o.append(f'<rect x="{X(-1.25):.1f}" y="{Y(-1.5):.1f}" width="{2.5 * K}" height="{3 * K}" fill="none" stroke="{INK}" stroke-width="1.6" stroke-dasharray="6 4"/>')
    text(X(0), Y(0) - 2, 'U1', 15, INK, 'middle', 600), text(X(0), Y(0) + 14, 'IIS3DWB', 11, SOFT, 'middle')
    text(X(-1.5), Y(3.4), 'U1 sits centred', 13, SOFT), text(X(-1.5), Y(3.4) + 17, 'on the stud axis', 13, SOFT)
    for ref, dx, dy, a in (('D1', -1.5, .62, 'middle'), ('RN1', .1, 1.25, 'middle'), ('C1', .5, -.42, 'middle'), ('C2', 0, 1.02, 'middle'), ('C3', 0, -.7, 'middle'), ('R1', 0, -.68, 'middle'), ('D2', .5, .1, 'start'), ('D3', 0, .08, 'middle'), ('H1', 0, -.95, 'middle'), ('H2', -.85, .09, 'middle')):
        x, y = mm(b.FindFootprintByReference(ref).GetPosition())
        text(X(x + dx), Y(y + dy), ref, 14, INK, a, 600)
    # Wires
    for i, (x, y) in P.WIRE_PADS.items():
        sig, col = P.CONTACTS[i][:2]
        rgb = '#%02x%02x%02x' % tuple(round(255 * v) for v in P.WIRE_RGB[col])
        text(X(x), Y(y) + 6, str(i), 17, '#ffffff', 'middle', 700)
        ex, ey = 128, Y(y * 1.28)
        o.append(f'<line x1="{X(x - .8):.1f}" y1="{Y(y):.1f}" x2="{ex + 10}" y2="{ey:.1f}" stroke="{SOFT}" stroke-width="1"/>')
        o.append(f'<circle cx="{ex}" cy="{ey:.1f}" r="8" fill="{rgb}" stroke="{INK}" stroke-width="1"/>')
        text(ex - 16, ey - 2, sig, 15, INK, 'end', 600), text(ex - 16, ey + 15, col, 13, SOFT, 'end')
    # Axes of the sensor: X up, Y to the left, Z out of the board
    ax, ay, L = 1050, 330, 74
    text(950, 200, 'Measuring axes', 16, w=600)
    for dx, dy, n in ((0, -1, 'X'), (-1, 0, 'Y')):
        o.append(f'<line x1="{ax}" y1="{ay}" x2="{ax + dx * L}" y2="{ay + dy * L}" stroke="{INK}" stroke-width="3"/>')
        tx, ty = ax + dx * (L + 12), ay + dy * (L + 12)
        o.append(f'<path d="M{tx},{ty} L{tx - dx * 14 + dy * 6},{ty - dy * 14 + dx * 6} L{tx - dx * 14 - dy * 6},{ty - dy * 14 - dx * 6} Z" fill="{INK}"/>')
        text(tx + dx * 12 + (12 if dy else 0), ty + dy * 2 + (5 if dx else 6), n, 17, INK, 'end' if dx else 'start', 600)
    o.append(f'<circle cx="{ax}" cy="{ay}" r="10" fill="#ffffff" stroke="{INK}" stroke-width="3"/><circle cx="{ax}" cy="{ay}" r="3.4" fill="{INK}"/>')
    text(ax + 18, ay + 6, 'Z', 17, w=600)
    text(950, 370, 'Z points out of the board,', 13, SOFT), text(950, 388, 'away from the machine.', 13, SOFT), text(950, 406, 'The cable leaves to the right.', 13, SOFT)
    text(950, 470, 'Nets', 16, w=600)
    y = 498
    for n, c in [*NETS, ('not connected', '#b6bfc7')]:
        if c in used:
            o.append(f'<rect x="950" y="{y - 12}" width="22" height="14" rx="2" fill="{c}"/>')
            text(982, y, {'VS': 'VS, 3.3 V behind R1', '3V3': '3V3 from the cable', 'HEAD': 'HEAD, pin into the metal'}.get(n, n), 14)
            y += 26
    o.append(f'<rect x="{X(4.6):.1f}" y="{Y(-P.CABLE_D / 2):.1f}" width="{2.2 * K:.0f}" height="{P.CABLE_D * K:.0f}" fill="#1c2733" fill-opacity=".07" stroke="{SOFT}" stroke-width="1" stroke-dasharray="5 4"/>')
    text(X(5.7), Y(0) - 4, 'cable jacket', 13, SOFT, 'middle'), text(X(5.7), Y(0) + 14, 'above', 13, SOFT, 'middle')
    # Scale
    o.append(f'<line x1="950" y1="860" x2="{950 + 2 * K}" y2="860" stroke="{INK}" stroke-width="3"/>')
    text(950, 850, '2 mm', 14)
    (HEAD / 'board/layout.svg').write_text('\n'.join(o) + '\n</svg>\n', encoding='utf8', newline='\n')
    # KiCad exports the schematic on a full sheet: show the drawn part only
    sch = HEAD / 'board/schematic.svg'
    if sch.exists():
        t = sch.read_text(encoding='utf8')
        t = re.sub(r'width="[^"]*" height="[^"]*" viewBox="[^"]*"', 'viewBox="8 20 274 152"', t, count=1)
        sch.write_text(t, encoding='utf8', newline='\n')
    print('nets', sorted({p.GetNetname() for f in b.GetFootprints() for p in f.Pads()}))


main()
