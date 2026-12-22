"""Variant A after the owner feedback of 2026-12-21: block plan of the carrier (top and underside).

Standard library only. Reuses the outline, keepout and case helpers of layout_study.py (which reuses
../outline-study/study.py). Changes no other file. Writes A-v11-top.svg, A-v11-underside.svg and
variant_a_v11.json next to this script and prints the checks.

Decisions folded in (see layout-study.md, sections 0 and 12-16):
- XIAO PCB end 0.10 mm from the inner USB end wall (physical test), 9 x 3.4 mm shell-only cut, F2W outline;
- IIS3DWB off the carrier: external head on the machine, M8 6-pin flange socket in the end wall opposite USB-C;
  the left board tab is removed for the socket body and nut;
- wall holes (y = 0 wall): 1 speed (P1), 2 power (P2), 3 load J2 (P3), 4 vent or plug (boss behind it);
- power path: PMEG1020EH -> PTC (0 R option) -> TPS63031 -> XIAO 3V3 pad, XIAO BAT pad open; Vbat divider;
- J2: digital GSV-pico over I2C, or the ADS1234 bridge front end as an assembly option;
- speed inputs: Schmitt-trigger topology (74LVC1G17GW) of docs/todo/modular-sensor-pcb-v1.1-parts.md section 1;
- I/O expander TCA6408ARGTR replaces the TCA9536DGKR;
- SX1262 LoRa module as an underside assembly option (the Wio-SX1262 cannot stack, see wio-stack.svg).
"""
import json
import math
from pathlib import Path

import layout_study as L

HERE = Path(__file__).resolve().parent
os_ = L.os_
COL = L.COL

# ----------------------------------------------------------------------------- outline
XIAO_DX = 3.512                                   # owner's position, confirmed by the physical test
XIAO_PCB = L._sx(L.XIAO_V1['pcb'], XIAO_DX)       # 33.73-54.69 x 5.86-23.64
XIAO_SHIELD = L._sx(L.XIAO_V1['shield'], XIAO_DX)
XIAO_UFL = (L.XIAO_V1['ufl'][0] + XIAO_DX, L.XIAO_V1['ufl'][1])
LEFT_CUT_X = 7.0                                  # left tab removed: M8 body (dia 8) and nut (about AF10) at y 14.75


ANT_CUT = (8.0, 46.4, 28.9)                       # antenna A-02 as a long-wall L: carrier edge cut back to y 28.9
# A-02 long-wall L (antenna_a02_fit.py + diagnosis): radiator x 8.5-45.9, vertical leg 0.3 mm off the y = 29.79 wall
# from z -3.4 to about 6.4, R3 bend, 2.76 mm flap inward under the lid lip at z 9.55 (plan y 26.4-29.64).
ANT_L = [(8.5, 26.4), (45.9, 26.4), (45.9, 29.64), (8.5, 29.64)]


def f2w_m8():
    """F2W with the left tab (x 0-7, y 7-22.5) removed for the M8 socket body and nut, and the lower long edge cut
    back by 0.6 mm (y 29.5 -> 28.9) over x 8.0-46.4 for the A-02 long-wall L antenna."""
    i_end = next(i for i, p in enumerate(L.F2W) if abs(p[0] - 7.0) < 1e-6 and abs(p[1] - 29.5) < 1e-6)
    pts = L.F2W[:i_end + 1]
    x0, x1, yc = ANT_CUT
    out = []
    for p in pts:
        if abs(p[1] - 29.5) < 1e-6 and x0 < p[0] < x1:
            continue
        out.append(p)
    # insert the notch between the last point with x > x1 on y 29.5 and the first with x < x0
    i = next(i for i, p in enumerate(out) if abs(p[1] - 29.5) < 1e-6 and p[0] <= x0)
    return out[:i] + [(x1, 29.5), (x1, yc), (x0, yc), (x0, 29.5)] + out[i:]


OUT = f2w_m8()
OUTLINE = os_.Outline('F2W-M8', OUT)

# M8 socket (Binder 76 6018 0111 00006-0200): flange outside, thread through the 2.22 mm wall, nut inside.
M8 = dict(y=14.75, z=2.9, thread_d=8.0, flange_d=11.5, nut_af=10.0, inner_end=-0.29 + 6.8)

# ----------------------------------------------------------------------------- blocks
# (ref, label, kind, x0, x1, y0, y1, height, source)  source: GSV = part shared with the GSV-6pico / GSV-pico,
# NEW = part to buy, MIX = both
PB5 = (L.PB_W, L.PB_D)
TOP = [
    ('U1', 'XIAO ESP32S3', 'module', *XIAO_PCB, 3.2, 'existing'),
    ('P1', 'P1 speed (5-pin)', 'conn', 7.3, 18.9, 7.75, 13.35, 5.2, 'GSV'),
    ('P2', 'P2 battery (5-pin)', 'conn', 15.6, 27.2, 0.25, 5.85, 5.2, 'GSV'),
    ('P3', 'P3 load J2 (5-pin)', 'conn', 27.3, 38.9, 0.25, 5.85, 5.2, 'GSV'),
    ('P4', 'P4 sensor (6-pin, M8 leads)', 'conn', 7.3, 20.2, 14.0, 19.6, 5.2, 'NEW'),
    ('HEAD', 'head I/F: TPD4E05U06, 4x33R, TPS22919', 'support', 12.7, 20.2, 19.9, 24.6, 1.0, 'MIX'),
    ('PROT', 'PMEG1020EH, PTC/0R, TVS dnp, 100uF', 'power', 19.2, 29.6, 6.1, 8.9, 2.0, 'MIX'),
    ('BB', 'TPS63031 + L1 1.5uH + C, Vbat 2x1M', 'power', 34.0, 43.4, 23.9, 28.6, 1.2, 'GSV'),
    ('ADC', 'J2 bridge option: ADS1234, filters, REF, TPS22919', 'option', 20.5, 33.4, 17.6, 28.6, 1.2, 'GSV'),
    ('U5o', 'IIS3DWB option (DNP)', 'option', 16.4, 20.0, 25.0, 28.3, 0.83, 'V1'),
    ('IOX', 'TCA6408A I/O expander', 'support', 26.8, 31.6, 12.9, 17.3, 1.0, 'NEW'),
    ('J2B', 'J2 I2C buffer TCA9517 (D5)', 'support', 26.8, 33.4, 9.3, 12.6, 1.1, 'NEW'),
    ('DBG', 'UART0 / boot test pads', 'support', 19.5, 26.4, 9.3, 13.7, 0.1, 'none'),
]
BOTTOM = [
    ('FE', 'speed inputs x2: 74LVC1G17GW, TSD36DYFR, BZX384-C5V1, Rs/Rb, 100p, 100n', 'zone', 7.6, 20.4, 8.0, 16.3, 1.5, 'NEW'),
    ('U6', 'SD NAND 6x8 (0.8 mm)', 'sd', 21.0, 28.2, 15.6, 24.6, 0.8, 'NEW'),
    ('U7', 'SD load switch, pull-ups', 'support', 21.0, 27.0, 10.2, 14.8, 1.0, 'GSV'),
    ('LORA', 'LoRa option: SX1262 module + U.FL', 'option', 35.0, 47.6, 8.6, 21.0, 2.2, 'NEW'),
]
BOSS_CONTACT_R = 2.39 + 0.5


def check(blocks, side):
    res = dict(edge={}, overlaps=[], keepout=[])
    for b in blocks:
        ref, bx = b[0], b[3:7]
        if ref != 'U1':
            res['edge'][ref] = round(L.edge_clearance(OUTLINE, bx), 2)
        if side == 'top':
            for name, c, rad in L.keepouts():
                d = L.rect_point_dist(bx, c) - rad
                if d < 0.2:
                    res['keepout'].append((ref, name, round(d, 2)))
        else:
            for c in (L.H1, L.H2, L.RB1, L.RB2):
                d = L.rect_point_dist(bx, c) - BOSS_CONTACT_R
                if d < 0.2:
                    res['keepout'].append((ref, 'boss contact %s' % (c,), round(d, 2)))
    for i, a in enumerate(blocks):
        for b in blocks[i + 1:]:
            g = L.rect_gap(a[3:7], b[3:7])
            if g < 0.15:
                res['overlaps'].append((a[0], b[0], round(g, 2)))
    return res


def area(blocks):
    return sum((b[4] - b[3]) * (b[6] - b[5]) for b in blocks)


# ----------------------------------------------------------------------------- drawing
STYLE = dict(module=(COL['module'], COL['module_line']), conn=(COL['conn'], COL['conn_line']),
             power=(COL['power'], COL['power_line']), support=(COL['support'], COL['support_line']),
             sd=(COL['sd'], COL['sd_line']), zone=(COL['zone'], COL['dim']), option=('#e3f2fd', '#1565c0'))


def esc(s):
    return os_.esc(s)


def draw(side, data, ant=None):
    k = 13.0
    o = []
    ox, oy = 30 + 14 * k, 92 + 4.5 * k

    def P(x, y):
        return ox + k * x, oy + k * y

    def rect(b, fill, stroke, op=1.0, dash='', sw=1.0):
        a, c = P(b[0], b[2]), P(b[1], b[3])
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="%.2f" stroke="%s" stroke-width="%.1f"%s/>'
                 % (a[0], a[1], c[0] - a[0], c[1] - a[1], fill, op, stroke, sw, da))

    def text(x, y, s, size=10, col=COL['text'], anchor='middle', bold=False, px=False):
        if not px:
            x, y = P(x, y)
        o.append('<text x="%.1f" y="%.1f" font-size="%s" text-anchor="%s" fill="%s"%s>%s</text>'
                 % (x, y, size, anchor, col, ' font-weight="700"' if bold else '', esc(s)))

    title = {'top': 'Variant A after the 2026-12-21 feedback: carrier top (block plan, scale %d px/mm)' % k,
             'bottom': 'Variant A after the 2026-12-21 feedback: carrier underside, seen through the board from above'}[side]
    text(10, 24, title, 16, anchor='start', bold=True, px=True)
    text(10, 44, 'XIAO PCB end 0.10 mm from the USB end wall (physical test), 9 x 3.4 cut; IIS3DWB on an external head via an M8 socket in the '
         'opposite end wall; left board tab removed for the socket.', 11, COL['dim'], 'start', px=True)
    text(10, 60, 'Lid faces the machine; the case floor faces away. Blocks are courtyards, not routed parts. '
         'Blue = assembly option (J2 bridge ADC on top, LoRa module below).', 11, COL['dim'], 'start', px=True)
    # case
    x0, y0 = P(-2.5, -2.5)
    x1, y1 = P(57.0, 32.0)
    i0, j0 = P(-0.29, -0.29)
    i1, j1 = P(54.79, 29.79)
    o.append('<path d="M%.1f,%.1f H%.1f V%.1f H%.1f Z M%.1f,%.1f V%.1f H%.1f V%.1f Z" fill="%s" fill-rule="evenodd" stroke="%s"/>'
             % (x0, y0, x1, y1, x0, i0, j0, j1, i1, j0, COL['case'], COL['case_line']))
    for c, cp in os_.column_polys(data).items():
        o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (os_.path_d(cp, k, ox, oy), COL['column'], COL['case_line']))
    # USB cut and wall holes
    a = P(54.79, 14.75 - 4.5)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="white" stroke="%s"/>' % (a[0], a[1], k * 2.22, k * 9.0, '#c62828'))
    if side == 'top':
        text(58.6, 14.75, '9 x 3.4 cut', 8.5, '#c62828')
    for i, (hx, lab) in enumerate(zip(L.HOLES, ('speed P1', 'battery P2', 'load J2 P3', 'vent / plug'))):
        a, c = P(hx - L.HOLE_D / 2, -2.5), P(hx + L.HOLE_D / 2, -0.29)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="white" stroke="%s"/>' % (a[0], a[1], c[0] - a[0], c[1] - a[1], COL['conn_line']))
        if side == 'top':
            text(hx, -3.0, 'hole %d: %s' % (i + 1, lab), 8.5, COL['conn_line'])
    # M8 socket in the left end wall
    yc = M8['y']
    rect((-2.51 - 8.5 + 2.5 - 2.0, -2.51, yc - 4.0, yc + 4.0), '#b0b0b0', '#555')
    rect((-2.51 - 2.0, -2.51, yc - 5.75, yc + 5.75), '#8d8d8d', '#444')
    rect((-2.51, M8['inner_end'], yc - 4.0, yc + 4.0), '#b0b0b0', '#555', 0.9)
    rect((-0.29, -0.29 + 3.2, yc - 5.8, yc + 5.8), 'none', '#444', 0, '2 2')
    if side == 'top':
        text(-6.0, yc - 7.0, 'M8 6-pin socket', 9, anchor='middle')
        text(-6.0, yc + 8.2, 'nut AF10 inside', 8.5, COL['dim'])
        wires = []
        for i in range(6):
            a = P(M8['inner_end'], yc - 2.5 + i)
            c = P(7.6 + 2.15 * i + 0.6, 14.3)
            wires.append('<path d="M%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f" stroke="%s" fill="none" stroke-width="1.1"/>'
                     % (a[0], a[1], a[0] + 18, a[1], c[0], c[1] - 18, c[0], c[1], ['#8d6e63', '#bbb', '#1565c0', '#222', '#9e9e9e', '#f48fb1'][i]))
    # board
    o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (os_.path_d(OUT, k, ox, oy), COL['board'], COL['board_line']))
    o.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.9" stroke-dasharray="3 2"/>' % (os_.path_d(L.F2, k, ox, oy), COL['removed']))
    # bosses and keepouts
    for c in (L.H1, L.H2, L.RB1, L.RB2):
        cx, cy = P(*c)
        if side == 'top':
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-dasharray="3 2"/>' % (cx, cy, k * 2.39, COL['dim']))
        else:
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" fill-opacity="0.3" stroke="%s" stroke-dasharray="3 2"/>' % (cx, cy, k * BOSS_CONTACT_R, COL['warn'], COL['warn']))
    if side == 'top':
        for name, c, rad in L.keepouts():
            cx, cy = P(*c)
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-dasharray="1.5 2"/>' % (cx, cy, k * rad, COL['dim']))
    for c in (L.H1, L.H2):
        cx, cy = P(*c)
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="white" stroke="%s"/>' % (cx, cy, k * 1.3, COL['text']))
    blocks = TOP if side == 'top' else BOTTOM
    if side == 'bottom':
        for b in TOP:
            if b[0] in ('U1', 'P1', 'P2', 'P3', 'P4'):
                rect(b[3:7], 'none', COL['dim'], 0, '2 2', 0.7)
                text((b[3] + b[4]) / 2, b[6] - 0.5, b[0] + ' (top)', 8, COL['dim'])
    for b in blocks:
        f, s = STYLE[b[2]]
        rect(b[3:7], f, s, 0.55 if b[2] in ('zone', 'option') else 0.9, '4 3' if b[2] in ('zone', 'option') else '', 1.2)
        cx, cy = (b[3] + b[4]) / 2, (b[5] + b[6]) / 2
        lab = b[1]
        size = 11 if b[2] == 'module' else 8.6
        w = (b[4] - b[3]) * k
        words, lines, cur = lab.split(' '), [], ''
        for wd in words:
            if len(cur + ' ' + wd) * size * 0.55 > w - 4 and cur:
                lines.append(cur)
                cur = wd
            else:
                cur = (cur + ' ' + wd).strip()
        lines.append(cur)
        for i, ln in enumerate(lines):
            text(cx, cy + (i - (len(lines) - 1) / 2) * (size + 2) / k + 0.25, ln, size, s, bold=b[2] == 'module')
    if side == 'top':
        rect(XIAO_SHIELD, 'none', COL['module_line'], 0, '2 2', 0.7)
        cx, cy = P(*XIAO_UFL)
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (cx, cy, k * 0.8, COL['ant']))
        text(XIAO_UFL[0] + 1.2, XIAO_UFL[1] + 0.35, 'U.FL', 8.5, COL['ant'], 'start')
        # 3V3 pad of the XIAO (pad 12, third from the USB end on the 5V/GND/3V3 side)
        p3 = (XIAO_PCB[1] - 1.1 - 2 * 2.54, XIAO_PCB[3])
        cx, cy = P(*p3)
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (cx, cy, k * 0.6, COL['power_line']))
        text(p3[0], p3[1] - 0.9, '3V3 pad', 8, COL['power_line'])
    if side == 'top':
        o.extend(wires)
    if ant:
        for poly in ant:
            d = 'M' + ' L'.join('%.1f,%.1f' % P(*q) for q in poly) + ' Z'
            o.append('<path d="%s" fill="%s" fill-opacity="0.12" stroke="%s" stroke-width="1.4" stroke-dasharray="6 3"/>' % (d, COL['ant'], COL['ant']))
        text(27.2, 31.3 if side == 'top' else 31.3, 'A-02 antenna, long-wall L (plan): vertical leg at the wall, flap under the lid lip; carrier edge cut to y 28.9', 8.5, COL['ant'])
    return o, P, k


def main():
    data, feats, wallpts = os_.load_case()
    top, bot = check(TOP, 'top'), check(BOTTOM, 'bottom')
    board = os_.area(OUT)
    out = dict(outline_area=round(board, 1), f2w_area=round(os_.area(L.F2W), 1), removed_area=round(os_.area(L.F2W) - board, 1),
               xiao_dx=XIAO_DX, xiao_pcb=XIAO_PCB, xiao_ufl=XIAO_UFL,
               top=dict(blocks=TOP, checks=top, area=round(area(TOP), 1)),
               bottom=dict(blocks=BOTTOM, checks=bot, area=round(area(BOTTOM), 1)))
    print('outline F2W-M8 %.1f mm2 (F2W %.1f, removed %.1f: left tab 121.5, antenna edge cut 0.6 x 38.4)' % (board, out['f2w_area'], out['removed_area']))
    for side, r, bl in (('top', top, TOP), ('bottom', bot, BOTTOM)):
        print('== %s: blocks %.0f mm2' % (side, area(bl)))
        print('  edge clearance:', r['edge'])
        print('  overlaps (<0.15):', r['overlaps'] or 'none')
        print('  keepouts (<0.2):', r['keepout'] or 'none')
    (HERE / 'variant_a_v11.json').write_text(json.dumps(out, indent=1), encoding='utf8', newline='\n')
    for side, fn in (('top', 'A-v11-top.svg'), ('bottom', 'A-v11-underside.svg')):
        o, P, k = draw(side, data, [ANT_L])
        ty = P(0, 33.5)[1] + 10
        r = top if side == 'top' else bot
        lines = ['Board %.0f mm2 (F2W %.0f minus %.0f mm2: left tab for the M8, 0.6 mm edge cut for the antenna). Blocks on this side %.0f mm2. Courtyard overlaps: %s. Keepout hits: %s.'
                 % (board, out['f2w_area'], out['removed_area'], area(TOP if side == 'top' else BOTTOM),
                    ', '.join('%s/%s %.2f' % x for x in r['overlaps']) or 'none', ', '.join('%s %.2f' % (x[0], x[2]) for x in r['keepout']) or 'none')]
        if side == 'top':
            lines += ['Power: P2 -> PMEG1020EH (reverse polarity) -> PTC 1206L110 or 0 R -> TPS63031 (3.3 V) -> XIAO 3V3 pad; XIAO BAT pad open (charger stays unused).',
                      'Sensor: M8 leads (6 x AWG26, shortened) crimped into a PicoBlade 6-pin housing on P4, or soldered to six pads; 33 R and TPD4E05U06 at P4.',
                      'J2: P3 serves the digital GSV-pico (I2C through the TCA9517) or, with the ADC block fitted, a full bridge (ADS1234 SCLK/DOUT on GPIO39/40).',
                      'TCA6408A ports: P0 EN_M, P1 EN_E, P2 SD power, P3 head supply, P4 A0, P5 A1, P6 PDWN, P7 EXC_EN (ADS1234). Free: about 6 x 3 mm at x 20.5-26.4, y 14.0-17.3.']
        else:
            lines += ['Underside: 4.0 mm free to the floor; parts up to 3.0 mm. The LoRa module needs its own sub-GHz antenna; see layout-study.md section 18.',
                      'The case floor faces away from the machine: an antenna on the floor is the farthest from the steel but sits under the carrier copper.']
        first = lines[0].split(' Blocks on this side ')
        lines = [first[0], 'Blocks on this side ' + first[1]] + lines[1:]
        if side == 'top':
            lines.append('The antenna flap (plan y 26.4-29.6) lies at z 9.55, about 8 mm above the parts below it; only the 0.6 mm edge cut and a copper-free edge strip touch the layout.')
        for i, ln in enumerate(lines):
            o.append('<text x="10" y="%.1f" font-size="11.5" fill="%s">%s</text>' % (ty + 17 * i, COL['text'], esc(ln)))
        W = int(P(58.5, 0)[0] + 30)
        (HERE / fn).write_text(os_.svg_doc('\n'.join(o), W, ty + 17 * len(lines) + 10, 'Block plan of variant A after the feedback, ' + ('top' if side == 'top' else 'underside'),
            'Courtyard blocks on the 1310 mm2 outline, %.0f mm2 used on this side. Plan of 2026-12-21, before Rev A; P3, the bus buffer and the long-wall antenna were dropped later.' % area(TOP if side == 'top' else BOTTOM)), encoding='utf8', newline='\n')
    print('wrote A-v11-top.svg, A-v11-underside.svg, variant_a_v11.json')


if __name__ == '__main__':
    main()
