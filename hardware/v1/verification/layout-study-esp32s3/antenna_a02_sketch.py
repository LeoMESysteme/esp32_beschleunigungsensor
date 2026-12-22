"""Cross-sections of the A-02 antenna placements (standard library only).

Reads antenna_a02.json (freecadcmd antenna_a02_fit.py) and antenna_a02_diag.json (freecadcmd antenna_a02_diag.py)
and writes antenna-a02.svg: one y-z section per placement (case, lid on the machine, carrier, XIAO, radiator) and
the result table. Changes no other file.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIT = json.loads((HERE / 'antenna_a02.json').read_text(encoding='utf8'))
DIAG = json.loads((HERE / 'antenna_a02_diag.json').read_text(encoding='utf8'))
FONT = 'font-family="Segoe UI, Arial, sans-serif"'
C = dict(case='#d9d9d9', line='#7a7a7a', board='#d8ecd2', board_line='#3b7a2a', xiao='#cfe0f5', xiao_line='#2b5d9c',
         ant='#6a3d9a', red='#c62828', ok='#2e7d32', dim='#333', steel='#555')
T = 0.3


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def arc(c, r, a0, a1, n=10):
    return [(c[0] + r * math.cos(a0 + (a1 - a0) * i / n), c[1] + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def panel(o, ox, oy, k, title, verdict, ok, mids, notes, cut=False, end=False):
    """y-z section (or x-z for end=True) with the radiator mid-lines in mids."""
    def P(u, z):
        return ox + (u + 3.0) * k, oy + (17.5 - z) * k

    def rect(u0, u1, z0, z1, fill, line, extra=''):
        a, b = P(u0, z1)
        c, d = P(u1, z0)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s" stroke-width="0.8" %s/>' % (a, b, c - a, d - b, fill, line, extra))
    span = 40.0 if end else 30.08
    # machine steel above the lid
    a, b = P(-3.0, 15.8)
    c, _ = P(span + 2.5, 15.8)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.25"/>' % (a, b - 1.2 * k, c - a, 1.2 * k, C['steel']))
    o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2"/>' % (a, b, c, b, C['steel']))
    # case section
    w0, w1 = -0.29, (span - 0.29) if not end else 39.71
    rect(w0 - 2.22, w0, -6.2, 10.7, C['case'], C['line'])
    if not end:
        rect(w1, w1 + 2.22, -6.2, 10.7, C['case'], C['line'])
    rect(w0 - 2.22, w1 + (0 if end else 2.22), -6.2, -4.0, C['case'], C['line'])
    rect(w0 - 2.22, w1 + (0 if end else 2.22), 13.3, 15.8, C['case'], C['line'])
    rect(w0, w0 + 2.0, 9.8, 13.3, C['case'], C['line'])
    if not end:
        rect(w1 - 2.0, w1, 9.8, 13.3, C['case'], C['line'])
        for yb in (4.75, 24.75):
            rect(yb - 2.39, yb + 2.39, -4.0, 0.0, '#ececec', C['line'], 'stroke-dasharray="3 2"')
    # carrier and XIAO
    if end:
        rect(7.0, w1 + 0.3, 0, 1.6, C['board'], C['board_line'])
        rect(-0.29 - 2.22 - 2.0, 6.5, 2.9 - 4.0, 2.9 + 4.0, '#b0b0b0', '#555', 'fill-opacity="0.8"')
        o.append('<text x="%.1f" y="%.1f" font-size="9" fill="%s">M8 socket</text>' % (P(0.5, 7.4)[0], P(0.5, 7.4)[1], C['red']))
    else:
        rect(0.0, 28.9 if cut else 29.5, 0, 1.6, C['board'], C['board_line'])
        rect(5.86, 23.64, 1.6, 2.85, C['xiao'], C['xiao_line'])
        rect(8.45, 21.05, 2.85, 4.85, C['xiao'], C['xiao_line'], 'fill-opacity="0.6"')
    for mid in mids:
        d = 'M' + ' L'.join('%.1f,%.1f' % P(*q) for q in mid)
        o.append('<path d="%s" stroke="%s" stroke-width="%.1f" fill="none" stroke-linejoin="round"/>' % (d, C['ant'], max(2.0, T * k)))
    o.append('<text x="%.1f" y="%.1f" font-size="12" font-weight="700" fill="%s">%s</text>' % (ox, oy - 8, C['dim'], esc(title)))
    o.append('<text x="%.1f" y="%.1f" font-size="11" font-weight="700" fill="%s">%s</text>' % (ox, oy + 25.5 * k, C['ok'] if ok else C['red'], esc(verdict)))
    for i, n in enumerate(notes):
        o.append('<text x="%.1f" y="%.1f" font-size="10" fill="%s">%s</text>' % (ox, oy + 25.5 * k + 15 + 13 * i, C['dim'], esc(n)))


def main():
    k = 9.0
    o = ['<text x="20" y="26" font-size="16" font-weight="700" fill="%s">Seeed A-02 FPC antenna (37.4 x 17.5 mm, 65 mm cable) in the 1551WHFL: placements, sections across the case</text>' % C['dim'],
         '<text x="20" y="45" font-size="11" fill="%s">Lid on the machine (grey band = steel at z 15.8). FreeCAD against the case, lid, gasket and screws (antenna_a02_fit.py, antenna_a02_diag.py). Radiator 0.3 mm, bends R3.</text>' % C['dim']]
    fl = FIT['flat']
    zb = -4.0 + 0.15 + T / 2
    Rm = 3.0 + T / 2
    th = math.radians(88)
    s = 17.5 - 2 * Rm * th
    chan = arc((14.75 - s / 2, zb + Rm), Rm, math.pi + (math.pi / 2 - th), 1.5 * math.pi) + arc((14.75 + s / 2, zb + Rm), Rm, 1.5 * math.pi, 2 * math.pi - (math.pi / 2 - th))
    yw, zf = 29.79 - 0.3 - T / 2, 9.8 - 0.1 - T / 2
    lw = [(yw, -3.4)] + arc((yw - Rm, zf - Rm), Rm, 0.0, 0.5 * math.pi)
    lw.append((lw[-1][0] - 2.76, zf))
    xw = 0.6 + T / 2
    ew = [(xw, -3.4)] + arc((xw + Rm, zf - Rm), Rm, math.pi, 0.5 * math.pi)
    ew.append((ew[-1][0] + 22.7, zf))
    mid_flat = [(15.5 - 8.75, 8.45), (15.5 + 8.75, 8.45)]
    lid = [(14.75 - 8.75, 13.14), (14.75 + 8.75, 13.14)]
    floor_flat = [(14.75 - 8.75, -3.84), (14.75 + 8.75, -3.84)]
    uu = [(0.0, -0.5)] + arc((0.0 + Rm, zb + Rm), Rm, math.pi, 1.5 * math.pi) + arc((29.5 - Rm, zb + Rm), Rm, 1.5 * math.pi, 2 * math.pi) + [(29.5, -0.5)]
    dg = DIAG
    panels = [
        ('1 Long-wall L at the y = 29.79 wall (recommended)', 'FITS with 0.3 mm to the wall and the carrier edge cut back 0.6 mm', True, [lw],
         ['radiator x 8.5-45.9; vertical leg z -3.4..6.4, flap 2.76 mm under the lid lip at z 9.55',
          'case 0.19, lid 1.28, gasket/screws 2.45; carrier edge 0.5 (edge-on), XIAO 5.3',
          'machine 6.1 (flap) to 19 (bottom); cable about 36 of 63 mm'], True, False),
        ('2 Floor channel between the boss rows', 'FITS if raised 0.15 mm over the 0.1 mm floor marks', True, [chan],
         ['edges bent up (R3): plan 14.4 wide, 3.2 high; any x0 0.4-16 along x',
          'carrier underside 0.78 above: radiator under the ground plane, no underside parts',
          'machine 16.6; XIAO 2.4; cable about 30 of 63 via a 3.5 x 2.6 slot'], False, False),
        ('3 Flat on spacers at mid height (z 8.45)', 'FITS: margin %.2f mm at (%.1f, %.1f), %.0f deg' % (fl['mid height on spacers above the parts']['best_margin'], *fl['mid height on spacers above the parts']['centre'], fl['mid height on spacers above the parts']['angle']), True, [mid_flat],
         ['needs a holder (standoffs or a foam block from the lid)',
          '6.85 above the carrier copper, 3.6 above the XIAO shield',
          'machine 7.2 (whole radiator parallel to the steel); cable about 25 of 63'], False, False),
        ('4 Flat under the lid (old position)', 'FITS geometrically, but 2.5 mm from the steel: unusable', False, [lid],
         ['margin %.2f mm; cable 52 of 63 (antenna.json)' % fl['under the lid (old position)']['best_margin'],
          'with the lid on the machine the radiator is detuned and shorted out', ''], False, False),
        ('5 Flat on the floor, on spacers, or on the carrier underside', 'DOES NOT FIT: bosses (best %.2f / %.2f / %.2f mm)' % (dg['flat floor']['fine'][0], dg['flat spacers']['fine'][0], dg['flat carrier underside']['fine'][0]), False, [floor_flat],
         ['all angles and centres; the bosses leave 30.2 x 15.2 mm, only 33.7 x 15.7 fits',
          'diagonal does not help (best angle 27 deg, still about -1.0 mm)', ''], False, False),
        ('6 U across the floor, up both long walls', 'Needs both long carrier edges notched; overlap 2.2 mm3 not resolved', False, [uu],
         ['17.5 along x at x 12.5-30; legs 2.05 up each wall to z 1.37',
          'collides with the carrier edges (1.9 mm3) unless cut back 0.6 mm on both sides',
          'radiator under the ground plane like 2; not pursued'], False, False),
        ('7 End-wall L at x = 0 (opposite USB-C), x-z section', 'FITS geometrically (0.003 mm3), but the M8 socket uses this wall', False, [ew],
         ['standing 0.9 mm off the end wall, flap 22.7 mm along x at z 9.55',
          'works only if the M8 moves to the y = 29.79 long wall; then 1 is lost', 'lid 0.1, gasket 0.88, carrier needs x > 1.6'], False, True),
        ('8 Flat on a wall, or folded at the wall-floor corner', 'DOES NOT FIT', False, [],
         ['walls: 17.5 > 13.8 mm floor-to-lid-lip height; end wall 15.66 between the column fillets',
          'corner fold = case 2 with one leg (long-wall L from the floor): same as 1 without the flap',
          'plate leaning on the long wall: fits only with its top 2.55 mm from the steel'], False, False),
    ]
    cols, pw, ph = 2, 44 * k + 40, 25.5 * k + 100
    for i, (t, v, ok, mids, notes, cut, end) in enumerate(panels):
        ox = 30 + (i % cols) * pw
        oy = 90 + (i // cols) * ph
        panel(o, ox, oy, k, t, v, ok, mids, notes, cut, end)
    H = 90 + ((len(panels) + 1) // cols) * ph + 10
    W = 30 + cols * pw
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" %s>' % (W, H, W, H, FONT),
           '<title>Eight placements of the antenna A-02 in the case</title>',
           '<desc>Sections across the case with the lid on the machine. The long-wall L, the floor channel and the flat position at mid height fit. Flat on the floor the uncut radiator hits the screw bosses. Rev A later cut one corner and uses the floor.</desc>',
           '<rect width="100%" height="100%" fill="white"/>'] + o + ['</svg>']
    (HERE / 'antenna-a02.svg').write_text('\n'.join(out) + '\n', encoding='utf8', newline='\n')
    print('wrote antenna-a02.svg')


if __name__ == '__main__':
    main()
