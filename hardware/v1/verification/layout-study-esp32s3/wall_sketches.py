"""Sketches for the owner feedback of 2026-12-21 (standard library only).

Writes, next to this script:
- xiao-wall-top.svg   top-down zoom of the XIAO between the USB-end columns: at +1.80 mm (model clearance) and with
                      the PCB end 0.1 mm from the inner wall (physical test); column sections at PCB height and at
                      component height from xiao_wall_top.json (FreeCAD, xiao_wall_top_fit.py);
- usb-confirmed.svg   section and face view of the confirmed USB-C setup (XIAO at the wall, 9 x 3.4 mm cut);
- external-sensor.svg external IIS3DWB head and the carrier connector block;
- wio-stack.svg       why the Wio-SX1262 cannot stack on a XIAO that is soldered flat on the carrier.
Prints the per-side model overlap of the XIAO PCB with the columns. Changes no other file.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = json.loads((HERE / 'xiao_wall_top.json').read_text(encoding='utf8'))
WI, WO, YC, ZC = 54.79, 57.01, 14.75, 4.45
CUT = (9.0, 3.4)
FONT = 'font-family="Segoe UI, Arial, sans-serif"'
C = dict(case='#d9d9d9', case_line='#7a7a7a', board='#d8ecd2', board_line='#3b7a2a', xiao='#cfe0f5', xiao_line='#2b5d9c',
         usb='#f3f3f3', usb_line='#555', cut='#c62828', dim='#333', note='#8a5a00', plug='#5b5b5b', red='#c62828',
         cable='#6a3d9a', ok='#2e7d32')
DX_MODEL, DX_WALL = 1.80, round(WI - 0.1 - 51.178, 3)


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def text(o, x, y, s, size=11, anchor='start', col=C['dim'], weight='normal'):
    o.append('<text x="%.1f" y="%.1f" font-size="%s" text-anchor="%s" fill="%s" font-weight="%s">%s</text>'
             % (x, y, size, anchor, col, weight, esc(s)))


def svg(w, h, body, path, title, desc):
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" %s>' % (w, h, w, h, FONT),
           '<title>%s</title>' % esc(title), '<desc>%s</desc>' % esc(desc),
           '<rect width="100%" height="100%" fill="white"/>'] + body + ['</svg>']
    path.write_text('\n'.join(out) + '\n', encoding='utf8', newline='\n')


# ----------------------------------------------------------------------------- top-down zoom
def flank_overlap(dx, z_key):
    """Per-side overlap of the XIAO PCB outline (shifted by dx) with the case section (model): positive = overlap."""
    pts = [p for e in D['slices'][z_key] for p in e]
    xo = [(p[0] + dx, p[1]) for e in D['xiao_pcb_outline'] for p in e]
    res = {}
    for side in ('upper', 'lower'):
        worst = -9.0
        for x, y in xo:
            if x < 50.0:
                continue
            if side == 'upper' and y < YC:
                obst = [q[1] for q in pts if abs(q[0] - x) < 0.03 and q[1] < y + 2 and q[1] < YC and q[1] > -0.5]
                if obst:
                    worst = max(worst, max(obst) - y)
            if side == 'lower' and y > YC:
                obst = [q[1] for q in pts if abs(q[0] - x) < 0.03 and q[1] > y - 2 and q[1] > YC and q[1] < 30.0]
                if obst:
                    worst = max(worst, y - min(obst))
        res[side] = round(worst, 3)
    return res


def top_panel(o, ox, oy, k, dx, title, sub):
    X0, X1, Y0, Y1 = 44.0, 58.5, 2.0, 27.5

    def P(x, y):
        return ox + (x - X0) * k, oy + (y - Y0) * k
    w, h = (X1 - X0) * k, (Y1 - Y0) * k
    o.append('<clipPath id="cp%d"><rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/></clipPath>' % (int(ox), ox, oy, w, h))
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="#bbb"/>' % (ox, oy, w, h))
    text(o, ox, oy - 26, title, 13, weight='bold')
    text(o, ox, oy - 10, sub, 10.5)
    o.append('<g clip-path="url(#cp%d)">' % int(ox))
    # case at PCB height: draw the sections as filled-ish dots (polylines with thick stroke) and outlines
    for key, style in (('A@%.2f' % D['z_pcb'], 'stroke="%s" stroke-width="1.6" fill="none"' % C['case_line']),
                       ('A@4.85', 'stroke="%s" stroke-width="1.0" stroke-dasharray="4 3" fill="none"' % C['red'])):
        for e in D['slices'][key]:
            d = ' '.join('%s%.1f,%.1f' % ('M' if i == 0 else 'L', *P(*p)) for i, p in enumerate(e))
            o.append('<path d="%s" %s/>' % (d, style))
    # wall body hatch (outer face)
    x0, y0 = P(WI, Y0)
    x1, _ = P(WO, Y0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.35"/>' % (x0, oy, x1 - x0, h, C['case']))
    # carrier F2W tab end
    bx0, by0 = P(44.0, 6.5)
    bx1, by1 = P(54.5, 23.0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.5" stroke="%s" stroke-dasharray="5 3"/>'
             % (bx0, by0, bx1 - bx0, by1 - by0, C['board'], C['board_line']))
    # XIAO PCB outline
    for e in D['xiao_pcb_outline']:
        d = ' '.join('%s%.1f,%.1f' % ('M' if i == 0 else 'L', *P(p[0] + dx, p[1])) for i, p in enumerate(e))
        o.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.8"/>' % (d, C['xiao_line']))
    # receptacle
    ux0, uy0 = P(45.41 + dx, 10.27)
    ux1, uy1 = P(52.71 + dx, 19.21)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.7" stroke="%s"/>' % (ux0, uy0, ux1 - ux0, uy1 - uy0, C['usb'], C['usb_line']))
    o.append('</g>')
    # cut in the wall (face projection marks)
    cx0, cy0 = P(WI, YC - CUT[0] / 2)
    cx1, cy1 = P(WO, YC + CUT[0] / 2)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-width="1.6"/>' % (cx0, cy0, cx1 - cx0, cy1 - cy0, C['cut']))
    text(o, cx1 + 4, (cy0 + cy1) / 2 + 4, '9 x 3.4 cut', 10, col=C['cut'])
    # inner wall label
    xw, _ = P(WI, Y0)
    o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.2"/>' % (xw, oy, xw, oy + h, C['case_line']))
    text(o, xw - 3, oy + 12, 'inner wall x 54.79', 9.5, 'end')
    xo_, _ = P(WO, Y0)
    text(o, xo_ + 3, oy + 12, 'outer 57.01', 9.5)
    # numbers
    zp = 'A@%.2f' % D['z_pcb']
    ov = flank_overlap(dx, zp)
    ov2 = flank_overlap(dx, 'A@4.85')
    pe = 51.178 + dx
    xa, ya = P(pe, 4.0)
    text(o, ox + 6, oy + h + 18, 'PCB end x %.2f (%.2f from the inner wall)' % (pe, WI - pe), 10.5)
    text(o, ox + 6, oy + h + 34, 'Receptacle front x %.2f (%s)' %
         (52.705 + dx, '%.2f inside the wall' % (52.705 + dx - WI) if 52.705 + dx > WI else '%.2f behind the wall' % (WI - 52.705 - dx)), 10.5)
    def gap_txt(v):
        return ('gap %.2f' % -v) if v < 0 else ('overlap %.2f' % v)
    text(o, ox + 6, oy + h + 50, 'Model, PCB height z %.2f: upper %s, lower %s' % (D['z_pcb'], gap_txt(ov['upper']), gap_txt(ov['lower'])), 10.5)
    text(o, ox + 6, oy + h + 66, 'Model, z 4.85 (red dashed): upper %s, lower %s' % (gap_txt(ov2['upper']), gap_txt(ov2['lower'])), 10.5)
    return ov


def write_top():
    k = 26
    o = []
    text(o, 20, 26, 'XIAO ESP32S3 between the USB-end corner columns, top view, scale %d px/mm' % k, 15, weight='bold')
    text(o, 20, 44, 'Grey: case section at PCB height (z %.2f); red dashed: at component height (z 4.85, shows the 9 x 3.4 cut); blue: XIAO PCB; light: USB-C receptacle; green dashed: carrier tab end (F2W, x 54.5).' % D['z_pcb'], 10.5)
    ov1 = top_panel(o, 30, 100, k, DX_MODEL, '1  XIAO at +1.80 mm (earlier model recommendation)', 'PCB end 1.81 mm from the wall, receptacle 0.28 mm behind it')
    ov2 = top_panel(o, 30 + 14.5 * k + 60, 100, k, DX_WALL, '2  XIAO at the wall (owner\'s physical test, confirmed)', 'PCB end 0.10 mm from the wall, receptacle in the cut')
    yb = 100 + 25.5 * k + 100
    text(o, 20, yb, 'Physical test (owner, 2026-12-21): a real XIAO pushed against the inner end wall of a real 1551WHFL fits between the columns, the receptacle sits in the milled cut and a', 11, col=C['ok'])
    text(o, 20, yb + 16, 'standard cable plugs in fully, with play. The STEP model therefore draws the columns at least %.2f mm (upper) and %.2f mm (lower) too far inward at PCB height.' % (max(ov2['upper'], 0), max(ov2['lower'], 0)), 11, col=C['ok'])
    text(o, 20, yb + 32, 'Columns are not milled; the column-relief and wall-pocket variants are dropped.', 11, col=C['ok'])
    svg(int(30 + 2 * 14.5 * k + 120), int(yb + 50), o, HERE / 'xiao-wall-top.svg',
        'XIAO ESP32S3 between the corner columns at the USB end',
        'Two top views of the case model. At +1.80 mm the XIAO board has 0.28 mm to the columns. At the wall the model shows 0.02 mm overlap per side, but a real XIAO fits a real case.')
    return ov1, ov2


# ----------------------------------------------------------------------------- confirmed USB setup
def write_usb():
    k = 16
    o = []
    text(o, 20, 26, 'USB-C: confirmed setup (option A, shell-only cut)', 15, weight='bold')
    text(o, 20, 44, 'XIAO PCB end 0.1 mm from the inner wall; 9 x 3.4 mm cut from the machining drawing (confirmed by physical test, size to be measured). Silicone dust cap shown dashed.', 10.5)
    # section x-z
    X0, X1, Z0, Z1 = 38.0, 76.0, -7.0, 17.0
    ox, oy = 30, 70

    def P(x, z):
        return ox + (x - X0) * k, oy + (Z1 - z) * k
    def rect(x0, x1, z0, z1, fill, line, extra=''):
        a, b = P(x0, z1)
        c, d = P(x1, z0)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s" %s/>' % (a, b, c - a, d - b, fill, line, extra))
    # case: floor, end wall with cut, lid
    rect(38, WI, -6.2, -4.0, C['case'], C['case_line'])
    rect(WI, WO, -6.2, ZC - CUT[1] / 2, C['case'], C['case_line'])
    rect(WI, WO, ZC + CUT[1] / 2, 10.7, C['case'], C['case_line'])
    rect(38, 68.09, 13.3, 15.8, C['case'], C['case_line'])
    rect(WO - 2.2, WO + 0.0, 9.8, 13.3, C['case'], C['case_line'])
    text(o, P(62, 15.8)[0], P(62, 15.8)[1] - 6, 'lid flange (bolted to the machine), z 13.3-15.8', 10)
    a, b = P(38, 15.8)
    c, _ = P(76, 15.8)
    o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#444" stroke-width="3"/>' % (a, b - 2, c, b - 2))
    text(o, a + 4, b - 8, 'machine surface (lid side)', 10, col='#444')
    # carrier and XIAO
    rect(38, 54.5, 0, 1.6, C['board'], C['board_line'])
    dx = DX_WALL
    rect(38, 51.178 + dx, 1.6, 2.85, C['xiao'], C['xiao_line'])
    rect(45.41 + dx, 52.705 + dx, ZC - 1.63, ZC + 1.63, C['usb'], C['usb_line'])
    # plug: shell 6.65 in front of the overmold; mated, overmold face at the outer wall face
    front = 52.705 + dx
    rect(front - 6.2, WO + 0.0, ZC - 1.2, ZC + 1.2, '#9e9e9e', '#444', 'fill-opacity="0.6"')
    rect(WO, WO + 14.0, ZC - 3.25, ZC + 3.25, C['plug'], '#222', 'fill-opacity="0.85"')
    text(o, P(WO + 7, ZC)[0], P(WO + 7, ZC)[1] + 4, 'plug overmold', 10, 'middle', 'white')
    # dust cap dashed
    rect(WO, WO + 1.6, ZC - 3.2, ZC + 3.2, 'none', C['note'], 'stroke-dasharray="4 3"')
    text(o, P(38.5, 1.6)[0], P(38.5, 1.6)[1] + 14, 'carrier', 10, col=C['board_line'])
    text(o, P(40, 2.85)[0], P(40, 2.85)[1] - 4, 'XIAO PCB', 10, col=C['xiao_line'])
    # dims
    yy = P(0, -9)[1]
    for x, lab in ((WI, 'inner 54.79'), (WO, 'outer 57.01'), (front, 'receptacle front %.2f' % front), (51.178 + dx, 'PCB end %.2f' % (51.178 + dx))):
        a, b = P(x, -6.2)
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#999" stroke-dasharray="2 2"/>' % (a, b, a, yy - 10))
    text(o, P(WI, 0)[0] - 4, yy + 4, 'inner wall 54.79', 9.5, 'end')
    text(o, P(WO, 0)[0] + 4, yy + 4, 'outer 57.01', 9.5)
    text(o, P(front, 0)[0], yy + 18, 'receptacle front %.2f: %.2f in the wall, %.2f behind the outer face' % (front, front - WI, WO - front), 9.5, 'middle')
    text(o, P(51.178 + dx, 0)[0] - 4, yy + 32, 'PCB end %.2f, 0.10 from the wall' % (51.178 + dx), 9.5, 'end')
    # face view
    fx, fy, kf = 30 + (X1 - X0) * k + 60, 70, 14
    Y0f, Y1f = 2.0, 27.5

    def F(y, z):
        return fx + (y - Y0f) * kf, fy + (Z1 - z) * kf
    a, b = F(Y0f, 10.7)
    c, d = F(Y1f, -6.2)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s"/>' % (a, b, c - a, d - b, C['case'], C['case_line']))
    a, b = F(YC - CUT[0] / 2, ZC + CUT[1] / 2)
    c, d = F(YC + CUT[0] / 2, ZC - CUT[1] / 2)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="white" stroke="%s" stroke-width="1.6"/>' % (a, b, c - a, d - b, kf * 0.8, C['cut']))
    a, b = F(YC - 4.47, ZC + 1.63)
    c, d = F(YC + 4.47, ZC - 1.63)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" stroke="%s"/>' % (a, b, c - a, d - b, kf * 1.4, C['usb'], C['usb_line']))
    a, b = F(YC - 6.0, ZC + 3.2)
    c, d = F(YC + 6.0, ZC - 3.2)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="none" stroke="%s" stroke-dasharray="4 3"/>' % (a, b, c - a, d - b, kf * 1.5, C['note']))
    a, b = F(Y0f, 13.3)
    c, _ = F(Y1f, 13.3)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s"/>' % (a, b, c - a, 2.5 * kf, C['case'], C['case_line']))
    text(o, fx, fy - 12, 'Face view of the end wall from outside', 11, weight='bold')
    text(o, F(YC, -6.2)[0], F(YC, -6.2)[1] + 18, '9 x 3.4 cut at y 14.75, z 4.45; receptacle 8.94 x 3.26: 0.03 / 0.07 mm per side', 9.5, 'middle')
    text(o, F(YC, -6.2)[0], F(YC, -6.2)[1] + 32, 'dashed: silicone dust cap flange (about 12 x 6.4) for the renders', 9.5, 'middle', C['note'])
    yb = yy + 56
    notes = [
        'Physical test: a standard cable mates fully, with play. The model estimate (plug shell 6.65 mm in front of the overmold, full mating only with the overmold',
        'within 0.3 mm of the receptacle front) said the plug stops 0.49 mm short with a shell-only cut. That estimate was at least 0.49 mm too pessimistic.',
        'Assembly: the receptacle enters the wall by 1.43 mm, so the carrier goes in tilted, USB end first, then drops onto the bosses (as in the physical test).',
        'Open: measure the real cut (width, height, corner radius, position) and the play of the plug; add the values to the machining drawing.',
    ]
    for i, s in enumerate(notes):
        text(o, 20, yb + 16 * i, s, 10.5)
    svg(int(fx + (Y1f - Y0f) * kf + 30), int(yb + 16 * len(notes) + 10), o, HERE / 'usb-confirmed.svg',
        'Chosen USB-C setup with a shell-only cut',
        'Section and outside view. The XIAO board ends 0.10 mm from the inner wall, the receptacle front lies 1.43 mm inside the wall and 0.79 mm behind the outer face.')


# ----------------------------------------------------------------------------- external sensor head and connector block
def write_external():
    o = []
    text(o, 20, 26, 'External IIS3DWB head on the machine and the carrier connector block (sketch, not to one scale)', 15, weight='bold')
    k = 9
    # left: case top view with M8 on the end wall opposite USB
    ox, oy = 30, 70

    def P(x, y):
        return ox + (x + 14) * k, oy + (y + 4) * k
    def rect(x0, x1, y0, y1, fill, line, extra=''):
        a, b = P(x0, y0)
        c, d = P(x1, y1)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s" %s/>' % (a, b, c - a, d - b, fill, line, extra))
    text(o, ox, oy - 14, 'Case, top view (scale %d px/mm)' % k, 12, weight='bold')
    rect(-2.5, 57.0, -2.5, 32.0, C['case'], C['case_line'])
    rect(-0.29, 54.79, -0.29, 29.79, 'white', C['case_line'])
    # carrier (F2W) with notch
    rect(7.0, 54.5, 0.0, 29.5, C['board'], C['board_line'], 'fill-opacity="0.6"')
    # M8 socket: outside front thread 8.5, flange, inside body
    rect(-2.5 - 8.5, -2.5, YC - 4.0, YC + 4.0, '#b0b0b0', '#555')
    rect(-2.5 - 2.0, -2.22 - 0.29 + 0.0, YC - 5.75, YC + 5.75, '#8d8d8d', '#444')
    rect(-0.29, 3.0, YC - 4.0, YC + 4.0, '#b0b0b0', '#555')
    rect(-0.29, 2.2, YC - 5.75, YC + 5.75, 'none', '#444', 'stroke-dasharray="2 2"')
    text(o, P(-6.5, YC)[0], P(-6.5, YC)[1] - 70, 'M8 6-pin flange socket', 10, 'middle')
    text(o, P(-6.5, YC)[0], P(-6.5, YC)[1] - 57, 'Binder 76 6018 0111 00006-0200', 9.5, 'middle')
    text(o, P(13.0, 7.6)[0], P(13.0, 7.6)[1], 'left board tab removed (x < 7)', 9.5)
    # 6 wires to a PicoBlade 6-pin header
    rect(8.5, 14.1, 9.0, 21.85, '#fff3cd', '#9a7b12')
    text(o, P(14.4, 15.0)[0] + 2, P(14.4, 15.0)[1], 'P4: PicoBlade 6-pin', 9.5)
    text(o, P(14.4, 16.5)[0] + 2, P(14.4, 16.5)[1], '(53398-0671) or 6 solder pads', 9.5)
    for i in range(6):
        a, b = P(3.0, YC - 2.5 + i)
        c, d = P(8.5, 10.0 + 2.0 * i)
        o.append('<path d="M%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f" stroke="%s" fill="none" stroke-width="1.2"/>' % (a, b, a + 20, b, c - 20, d, c, d, ['#8d6e63', '#bbb', '#1565c0', '#222', '#9e9e9e', '#f48fb1'][i]))
    # bosses, holes on long wall y=0
    for c_ in ((9.75, 4.75), (9.75, 24.75), (44.75, 4.75), (44.75, 24.75)):
        a, b = P(*c_)
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#eee" stroke="#777"/>' % (a, b, 2.39 * k))
    for i, (x, lab) in enumerate(((9.70, 'speed'), (21.40, 'battery'), (33.10, 'load J2'), (44.80, 'vent / plug'))):
        a, b = P(x - 2.45, -2.5)
        c, d = P(x + 2.45, -0.29)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="white" stroke="%s"/>' % (a, b, c - a, d - b, C['red'] if lab.startswith('vent') else '#333'))
        text(o, (a + c) / 2, b - 5, 'hole %d: %s' % (i + 1, lab), 9.5, 'middle', C['red'] if lab.startswith('vent') else C['dim'])
    # XIAO
    rect(33.73, 54.69, 5.86, 23.64, C['xiao'], C['xiao_line'])
    text(o, P(44, 14.75)[0], P(44, 14.75)[1] + 4, 'XIAO (at the wall)', 10, 'middle', C['xiao_line'])
    # head
    hx, hy = ox + 72 * k + 40, 90
    text(o, hx, hy - 34, 'Sensor head (scale 6 px/mm)', 12, weight='bold')
    s = 6
    # side section: puck 20 dia x 16, stud M6 below, PCB 14 dia
    cx = hx + 100
    def H(x, z):
        return cx + x * s, hy + 120 - z * s
    a, b = H(-10, 16)
    c, d = H(10, 0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#cfd8dc" stroke="#455a64" rx="4"/>' % (a, b, c - a, d - b))
    a, b = H(-3, 0)
    c, d = H(3, -8)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#90a4ae" stroke="#455a64"/>' % (a, b, c - a, d - b))
    text(o, H(4, -5)[0], H(4, -5)[1], 'M6 stud (or 1/4-28), into a spot-faced tapped hole', 9.5)
    a, b = H(-7, 4.0)
    c, d = H(7, 3.0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s"/>' % (a, b, c - a, d - b, C['board'], C['board_line']))
    a, b = H(-1.25, 4.83)
    c, d = H(1.25, 4.0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#333"/>' % (a, b, c - a, d - b))
    text(o, H(10.5, 4)[0] + 4, H(10.5, 4)[1], 'PCB dia 14 x 1.0, IIS3DWB centred on the stud axis', 9.5)
    a, b = H(-9, 14.5)
    c, d = H(9, 4.0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#f5f5dc" fill-opacity="0.6" stroke="none"/>' % (a, b, c - a, d - b))
    text(o, H(0, 10)[0], H(0, 10)[1], 'rigid epoxy potting', 9.5, 'middle')
    a, b = H(10, 11)
    c, d = H(26, 7)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#424242" stroke="#000"/>' % (a, b, c - a, d - b))
    text(o, H(18, 11)[0], H(18, 11)[1] - 6, 'cable, radial exit, strain relief', 9.5, 'middle')
    text(o, H(-10, 16)[0], H(-10, 16)[1] - 8, 'Aluminium or 316L puck dia 20-22 x 16, hex 19', 9.5)
    a, b = H(-14, 0)
    c, _ = H(30, 0)
    o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#444" stroke-width="3"/>' % (a, b + 2, c, b + 2))
    text(o, c, b + 16, 'machine surface (bearing housing)', 9.5, 'end', '#444')
    # head contents list
    yy = hy + 190
    for i, sline in enumerate([
            'Head PCB: IIS3DWB (LGA-14, 2.5 x 3 x 0.83), 100 nF on VDD and VDD_IO, 10 uF, 22 R or ferrite in VDD,',
            '33-100 R in SCK/SDIO/CS (100 R shared with GSV-6pico costs ~10 ns at 5 MHz), 10 k pull-up on CS,',
            'TVS array TPD4E05U06 (0.5 pF) at the wire pads; cable soldered and potted (no connector at the head).',
            'Mounting: stud > 6 kHz usable; thin rigid adhesive 2.5-5 kHz; magnet about 2 kHz (trials only).']):
        text(o, hx, yy + 15 * i, sline, 9.5)
    # pinouts
    yy = oy + 38 * k + 40
    text(o, 20, yy, 'Link options (30 cm max.)', 12, weight='bold')
    rows = [
        ('M8 6-pin + 6 x 0.25 mm2 shielded (recommended, reuses GSV-pico parts)', '4-wire SPI, no firmware change. M8: 1 MOSI, 2 CS, 3 SCK, 4 GND, 5 MISO, 6 VDD (pairs SCK-GND, MISO-VDD, MOSI-CS); shield on the plug housing, bond the socket housing to GND.'),
        ('Alternative: PicoBlade 5-pin + Tensility 30-01129 (5 x AWG30, shielded) through a Ø4.9 hole with a gland (needs a free hole or a fifth one)', '3-wire SPI (SIM bit): 1 VDD, 2 SCK, 3 GND, 4 SDIO, 5 CS; shield to a GND pad at the node only. Firmware: SPI_DEVICE_3WIRE | HALFDUPLEX, write CTRL3_C SIM first.'),
        ('Clock', '5 MHz: read-timing margin about +26 ns (+11 pessimistic) with 33 R; 4 MHz with the 100 R of the GSV-6pico. 8 MHz fails. Duty 30 % at 5 MHz.'),
    ]
    for i, (a_, b_) in enumerate(rows):
        text(o, 20, yy + 20 + 34 * i, a_, 10.5, weight='bold')
        text(o, 30, yy + 36 + 34 * i, b_, 10)
    svg(1240, int(yy + 20 + 34 * len(rows) + 10), o, HERE / 'external-sensor.svg',
        'External IIS3DWB head and its connector on the carrier',
        'Left the case from above with the M8 socket opposite USB-C and the wires to P4. Right a section of the proposed sensor head with stud, board and potting. Proposal of 2026-12-21.')


# ----------------------------------------------------------------------------- Wio stack
def write_wio():
    o = []
    k = 14
    text(o, 20, 26, 'Wio-SX1262 on the XIAO B2B socket: side section at the USB end (scale %d px/mm)' % k, 15, weight='bold')
    text(o, 20, 44, 'The XIAO B2B socket (Hirose DF40, J3) sits on the XIAO underside; the Wio board mates from below with its 3.5 mm connector and its SX1262 module facing away.', 10.5)
    ox, oy = 40, 80
    X0, Z1 = 28.0, 17.0

    def P(x, z):
        return ox + (x - X0) * k, oy + (Z1 - z) * k
    def rect(x0, x1, z0, z1, fill, line, extra=''):
        a, b = P(x0, z1)
        c, d = P(x1, z0)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s" %s/>' % (a, b, c - a, d - b, fill, line, extra))
    for col, (zb, lab) in enumerate(((1.6, 'XIAO soldered flat (main variant)'), (1.6 + 7.3 + 0.3, 'XIAO raised on headers over the Wio'))):
        bx = col * 44.0
        def Q(x0, x1, z0, z1, fill, line, extra=''):
            rect(x0 + bx, x1 + bx, z0, z1, fill, line, extra)
        Q(28, WI, -6.2, -4.0, C['case'], C['case_line'])
        Q(WI, WO, -6.2, 10.7, C['case'], C['case_line'])
        Q(28, WO, 13.3, 15.8, C['case'], C['case_line'])
        Q(WI - 2.2, WI, 9.8, 13.3, C['case'], C['case_line'])
        Q(28, 54.5, 0, 1.6, C['board'], C['board_line'])
        Q(33.73, 54.69, zb, zb + 1.25, C['xiao'], C['xiao_line'])
        Q(45.41 + 3.51, 52.705 + 3.51, zb + 0.26, zb + 4.46, C['usb'], C['usb_line'])
        Q(37.0, 45.6, zb - 3.5, zb, '#ffe0b2', '#e65100')
        Q(33.5, 54.94, zb - 5.1, zb - 3.5, '#ffe0b2', '#e65100')
        Q(38.0, 49.0, zb - 7.3, zb - 5.1, '#ffcc80', '#e65100')
        a, b = P(28 + bx, 17.5)
        text(o, a, b - 10, lab, 11, weight='bold')
    text(o, P(30, -8.5)[0], P(30, -8.5)[1], 'Left: Wio PCB at z -3.5 .. -1.9, module down to z -5.7: 1.7 mm into the floor (top z -4.0) and', 10, col=C['red'])
    text(o, P(30, -8.5)[0], P(30, -8.5)[1] + 14, 'through a full XIAO-size hole in the carrier, which leaves the castellated pads no land. Does not fit.', 10, col=C['red'])
    text(o, P(74, -8.5)[0], P(74, -8.5)[1], 'Right: XIAO underside at z 9.2: receptacle centre at z 11.9, above the rim (10.7) and', 10, col=C['red'])
    text(o, P(74, -8.5)[0], P(74, -8.5)[1] + 14, 'the lid lip (9.8); receptacle top 13.7 hits the lid plate (13.3). Does not fit.', 10, col=C['red'])
    svg(int(ox + 88 * k + 40), int(P(0, -8.5)[1] + 40), o, HERE / 'wio-stack.svg',
        'Why the Wio-SX1262 cannot be stacked on the XIAO',
        'Two sections. With the XIAO soldered flat the radio module reaches 1.7 mm into the case floor. With the XIAO raised on headers the USB receptacle hits the lid.')


def main():
    ov1, ov2 = write_top()
    print('model overlap per side (positive = overlap) at +1.80:', ov1, 'at the wall:', ov2)
    write_usb()
    write_external()
    write_wio()
    print('wrote xiao-wall-top.svg, usb-confirmed.svg, external-sensor.svg, wio-stack.svg')


if __name__ == '__main__':
    main()
