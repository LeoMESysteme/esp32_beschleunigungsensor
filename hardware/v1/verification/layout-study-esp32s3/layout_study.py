"""Layout study for a V1 carrier rework without the Wio-SX1262: ESP32-S3 variants, IIS3DWB and SD NAND on
the carrier, PicoBlade cable entries, USB-C cutout and the 2.4 GHz antenna path.

Read-only study. Nothing in hardware/v1/tools, the KiCad files or the renders is changed. It reuses the helpers of
../outline-study/study.py (outline from pcb.py, V1 parts from carrier.kicad_pcb, case columns from columns.json)
and adds block placements for three variants. Standard library only.

    python layout_study.py              # numbers to stdout, placement.json, SVG sketches
    freecadcmd antenna_fit.py           # antenna and cable fit in the case model -> antenna.json
    python layout_study.py              # again, to draw the antenna result into antenna.svg

The V1 parts and the F2 outline come from the revision before Rev A. Set PCB_V1_OUTPUT to a copy of it:

    git archive 8a80281 hardware/v1/tools hardware/v1/carrier | tar -x -C <dir>
    PCB_V1_OUTPUT=<dir>/hardware/v1 python layout_study.py

Coordinates: carrier frame in mm, origin at the upper left bounding corner in top view, x right (USB-C end at +x),
y down, z = 0 at the boss seat (carrier underside), carrier top at z = 1.6.
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('ostudy', HERE.parent / 'outline-study' / 'study.py')
os_ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(os_)
COL = dict(os_.COL)
COL.update(module='#dde7f3', module_line='#3b5b8c', sensor='#f29e4c', sensor_line='#a35a12', sd='#c9e3c3',
           sd_line='#2f6b3a', conn='#efe6f7', conn_line='#7a4fa3', power='#fde2e2', power_line='#b23b3b',
           usb='#e8e8e8', support='#fff6d5', support_line='#9a7b12', ant='#6a3d9a', cable='#6a3d9a',
           zone='#f4f4f4', blocked='#c62828')

# ----------------------------------------------------------------------------- fixed geometry
F2 = os_.today()                         # F2 outline from pcb.py (all corners 90 degrees)


def _arc(c, r, a0, a1, n=40):
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def f2_wall():
    """F2 with the USB end re-cut for a module against the end wall: the tab runs to x = 54.5 (0.29 mm from the
    inner wall face, like the other sides) and the notches follow the right corner columns (R4.42 about
    (53, 1.5) and (53, 28)) at 0.30 mm. Left part unchanged."""
    i0 = next(i for i, p in enumerate(F2) if p == (47.5, 0))
    i1 = next(i for i, p in enumerate(F2) if abs(p[0] - 47.5) < 1e-6 and abs(p[1] - 29.5) < 1e-6)
    r = 4.42 + 0.30
    right = [(53 - math.sqrt(r * r - 1.5 * 1.5), 0.0)] + _arc((53, 1.5), r, 180 + math.degrees(math.asin(1.5 / r)), 90)[1:]
    right += [(54.5, 6.5), (54.5, 23.0)]
    right += _arc((53, 28.0), r, 270, 180 - math.degrees(math.asin(1.5 / r)))
    right[-1] = (53 - math.sqrt(r * r - 1.5 * 1.5), 29.5)
    return F2[:i0 + 1] + right + F2[i1:]


F2W = f2_wall()
BOARD_T = 1.6
H1, H2 = (9.75, 4.75), (9.75, 24.75)     # screwed bosses (Hammond 1551WH)
RB1, RB2 = (44.75, 4.75), (44.75, 24.75)  # right bosses, pressed by the lid (decision D2)
SCREW_HEAD_R = 2.75                      # keepout for an M2.5 pan head with washer (assumption)
SPACER_R = 1.0                           # lid press spacer at the right bosses: <= 2.2 mm dia. to clear the XIAO edge
CENTRE = (26.3, 14.75)                   # board centre (bounding box)

# Machining drawing of the case (1551WHFL, handwritten): four 4.9 mm holes in one long wall at 11.7 mm pitch,
# 10.7 / 22.4 / 34.1 / 45.8 mm from the 56.48 mm bottom-face edge, i.e. symmetric about the case centre
# x = 27.25. Assumed wall: y = 0 (see layout-study.md, the drawing views disagree). Hole centre about 4.5 mm
# below the box rim (z = 10.7) -> z = 6.2.
CASE_CX = 27.25
HOLES = [CASE_CX + d for d in (-17.55, -5.85, 5.85, 17.55)]
HOLE_D, HOLE_Z, HOLE_WALL_Y = 4.9, 6.2, 0.0

# Molex PicoBlade 53398-0571, vertical SMD, 5 circuits: land pattern 11.4 mm (F), body 11.0 x 4.7 mm,
# mated height 5.2 mm (53047 product page). Courtyard 11.6 x 5.6 mm (0.1 mm margin, see layout-study.md).
PB_W, PB_D, PB_MATED = 11.6, 5.6, 5.2

# XIAO in V1: footprint centre (40.70, 14.75), PCB x 30.22-51.18, receptacle front 52.70 (fit.md).
# Owner correction 2026-12-21: the XIAO PCB end goes against the inner face of the USB end wall and the receptacle
# into the 9 x 3.4 mm hole. XIAO_DX is the shift in +x used for variant A (see xiao_wall_fit.py / xiao_wall.json).
XIAO_V1 = dict(pcb=(30.22, 51.18, 5.86, 23.64), shield=(33.86, 44.47, 8.45, 21.05), ufl=(31.95, 10.02),
               usb=(45.41, 52.71, 10.27, 19.21), centre=(40.70, 14.75))
INNER_WALL, OUTER_WALL = 54.79, 57.01
XIAO_GAP = 0.10                            # owner's position: assumed gap between XIAO PCB end and inner wall face
XIAO_DX_OWNER = round(INNER_WALL - XIAO_GAP - XIAO_V1['pcb'][1], 2)   # 3.51: collides with the corner columns
# Recommended shift (xiao_wall.json): about 0.25 mm per side to the columns in the model (about 0.15 mm real), receptacle
# front 0.28 mm behind the inner wall face, so the carrier still drops in vertically with the screw-hole play of the
# board; the plug mates through a 13 x 7 mm through-cut with the overmold 2.2 mm inside the cut.
XIAO_DX = 1.8


def _sx(b, dx=XIAO_DX):
    return (b[0] + dx, b[1] + dx) + tuple(b[2:])


XIAO_PCB = _sx(XIAO_V1['pcb'])
XIAO_SHIELD = _sx(XIAO_V1['shield'])       # shield can from the Seeed STEP (top at z = 4.85)
XIAO_UFL = (XIAO_V1['ufl'][0] + XIAO_DX, XIAO_V1['ufl'][1])  # U.FL receptacle centre, top side of the XIAO
UFL_PLUG_Z = 4.5                           # cable axis of the mated U.FL plug (XIAO top 2.85 + ~1.65)
XIAO_USB = _sx(XIAO_V1['usb'])
CAVITY = (-0.29, 54.79, -0.29, 29.79)      # case cavity at the boss seat

# ----------------------------------------------------------------------------- variants
# Blocks: (ref, label, kind, x0, x1, y0, y1, height above the carrier top).  Sizes are courtyards.


def box(cx, cy, w, h):
    return (cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2)


def pb(cx, cy):
    return box(cx, cy, PB_W, PB_D)


# Carrier-mounted mid-mount receptacle for B and C: front flush with the re-cut tab end (x 54.5), 7.35 mm long
CARRIER_USB = (54.5 - 7.35, 54.5, 14.75 - 4.47, 14.75 + 4.47)

COMMON = [
    ('U5', 'IIS3DWB', 'sensor', *box(14.4, 24.75, 3.6, 3.1), 0.83),
    ('C', 'C9 C10 R C', 'support', 16.4, 19.6, 23.0, 26.6, 0.9),
    ('U6', 'SD NAND', 'sd', *box(17.3, 18.1, 7.2, 9.0), 0.8),
    ('U7', 'U7 load sw. + R/C', 'support', 16.0, 21.9, 8.2, 12.8, 1.0),
    ('P1', 'P1 speed', 'conn', *pb(HOLES[0], 7.75 + PB_D / 2), PB_MATED),
    ('P2', 'P2 Vbat in', 'conn', *pb(HOLES[1], 0.25 + PB_D / 2), PB_MATED),
    ('P3', 'P3 I2C / bridge', 'conn', *pb(HOLES[2], 0.25 + PB_D / 2), PB_MATED),
    ('FE', 'speed front end (D3-D7, R16-R26)', 'zone', 0.6, 13.4, 13.6, 21.9, 1.0),
]
VARIANTS = {
    'A': dict(
        title='A  XIAO ESP32S3 without the Wio-SX1262 (main variant)',
        sub='XIAO moved +%.2f mm (PCB end %.2f mm from the inner end wall, 0.25 mm to the columns); F2 unchanged; USB cut 13 x 7' % (XIAO_DX, INNER_WALL - XIAO_PCB[1]),
        outline='F2', module='XIAO', ufl=XIAO_UFL, ufl_exit=(-1, 0),
        blocks=[('U1', 'XIAO ESP32S3', 'module', *XIAO_PCB, 3.2),
                ('USB', 'USB-C', 'usb', *XIAO_USB, 3.2),
                ('PWR', 'power in', 'power', 22.2, 29.8, 6.1, 9.6, 2.5)] + COMMON,
        remove={'J1', 'R35', 'J2', 'J3', 'R9', 'R15', 'U1'}),
    'B': dict(
        title='B  ESP32-S3-WROOM-1U soldered to the carrier',
        sub='Module 19.2 x 18.0 mm; own mid-mount USB-C in the 9 x 3.4 hole, LDO, boot/reset; USB end of F2 re-cut; U2 dropped',
        outline='F2W', module='WROOM-1U', ufl=(23.2 + 2.46, 11.15 + 3.0), ufl_exit=(-1, 0),
        blocks=[('M1', 'ESP32-S3-WROOM-1U', 'module', 23.2, 42.4, 11.15, 29.15, 3.2),
                ('USB', 'USB-C', 'usb', *CARRIER_USB, 3.3),
                ('LDO', 'LDO 3V3 + caps', 'power', 45.6, 52.3, 19.6, 22.9, 1.2),
                ('ESD', 'USB ESD, CC', 'support', 45.6, 52.3, 6.6, 10.0, 1.0),
                ('BR', 'BOOT RST', 'support', 36.0, 42.0, 6.6, 10.8, 1.5),
                ('PWR', 'power in', 'power', 22.2, 29.8, 6.1, 9.6, 2.5)] + COMMON,
        remove={'J1', 'R35', 'J2', 'J3', 'R9', 'R15', 'U1', 'U2', 'C1'}),
    'C': dict(
        title='C  ESP32-S3-MINI-1U soldered to the carrier',
        sub='Module 15.4 x 15.4 mm (2 MB PSRAM at most); own mid-mount USB-C in the 9 x 3.4 hole, LDO, boot/reset; USB end re-cut',
        outline='F2W', module='MINI-1U', ufl=(26.9 + 1.6, 13.75 + 1.6), ufl_exit=(-1, 0),
        blocks=[('M1', 'ESP32-S3-MINI-1U', 'module', 26.9, 42.3, 13.75, 29.15, 2.4),
                ('USB', 'USB-C', 'usb', *CARRIER_USB, 3.3),
                ('LDO', 'LDO 3V3 + caps', 'power', 45.6, 52.3, 19.6, 22.9, 1.2),
                ('ESD', 'USB ESD, CC', 'support', 45.6, 52.3, 6.6, 10.0, 1.0),
                ('BR', 'BOOT RST', 'support', 36.0, 42.0, 6.6, 10.8, 1.5),
                ('PWR', 'power in', 'power', 22.2, 29.8, 6.1, 9.6, 2.5)] + COMMON,
        remove={'J1', 'R35', 'J2', 'J3', 'R9', 'R15', 'U1', 'U2', 'C1'}),
}
# P4 at the fourth hole: courtyard would be 39.0-50.6 x 0.25-5.85 -> leaves the outline beyond x = 47.5 and covers
# the lid press spacer at the right boss. Checked below, drawn as blocked.
P4 = ('P4', 'P4 (blocked)', 'conn', *pb(HOLES[3], 0.25 + PB_D / 2), PB_MATED)

PINS = {
    'A': dict(
        used='D0 GPIO1 RPM_A, D1 GPIO2 IRQ, D3 GPIO4 CS1 (IIS3DWB), D4/D5 GPIO5/6 I2C, D6/D7 GPIO43/44 UART0, '
             'D8-D10 GPIO7/8/9 SPI',
        freed='D2 GPIO3 (CS2 of J1 and J2 is gone) on a castellated pad; GPIO39-42 (former Wio DIO1, BUSY, NSS, '
              'RESET) on the XIAO bottom test pads TP5, TP4, TP3, TP2; GPIO38 (Wio RF switch) only on the B2B socket',
        sd_cs='GPIO3 (D2), pull-up 10k to 3V3; alternative GPIO41 (bottom pad MTDI, the former Wio NSS)',
        sd_en='TCA9536 P2 (free today) or GPIO40 (bottom pad)'),
    'B': dict(
        used='same functions as A on free module pins; GPIO19/20 USB, GPIO43/44 UART0',
        freed='GPIO1-18, 21, 38-42, 47, 48 usable (35-37 taken by the octal PSRAM of the N4R8); straps 0, 3, 45, 46',
        sd_cs='own SPI3 bus on GPIO38-41 (SCK, MOSI, MISO, CS) or CS on the shared bus, e.g. GPIO10',
        sd_en='a GPIO, e.g. GPIO42; the TCA9536 is not needed any more'),
    'C': dict(
        used='as B',
        freed='as B (MINI-1U-N4R2: 35-37 free, quad PSRAM uses the flash pins)',
        sd_cs='as B',
        sd_en='as B'),
}


# ----------------------------------------------------------------------------- geometry helpers
def rect_poly(b):
    x0, x1, y0, y1 = b
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def rect_overlap(a, b):
    w = min(a[1], b[1]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[2], b[2])
    return (w, h) if w > 0 and h > 0 else None


def rect_point_dist(b, p):
    dx = max(b[0] - p[0], 0, p[0] - b[1])
    dy = max(b[2] - p[1], 0, p[1] - b[3])
    return math.hypot(dx, dy)


def rounded_point_dist(b, p, rc):
    """Distance from p to a rectangle with corner radius rc (the XIAO PCB has about R2 corners in the Seeed STEP:
    with R2 the column clearance matches the 0.99 mm of fit.md)."""
    return max(0.0, rect_point_dist((b[0] + rc, b[1] - rc, b[2] + rc, b[3] - rc), p) - rc)


def rect_gap(a, b):
    dx = max(b[0] - a[1], a[0] - b[1], 0)
    dy = max(b[2] - a[3], a[2] - b[3], 0)
    return math.hypot(dx, dy) if (dx or dy) else -min(min(a[1], b[1]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[2], b[2]))


def edge_clearance(outline, b, step=0.1):
    pts = []
    for (ax, ay), (bx, by) in zip(rect_poly(b), rect_poly(b)[1:] + rect_poly(b)[:1]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        pts += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n)]
    return min(outline.signed(p, reach=6.0) for p in pts)


def keepouts():
    return [('screw head H1', H1, SCREW_HEAD_R), ('screw head H2', H2, SCREW_HEAD_R),
            ('lid press spacer', RB1, SPACER_R), ('lid press spacer', RB2, SPACER_R)]


# ----------------------------------------------------------------------------- analysis
def analyse():
    data, feats, wallpts = os_.load_case()
    parts, copper = os_.load_board()
    colpts = [p for c in ('TL', 'BL', 'TR', 'BR') for p in feats[c]]
    res = {}
    for key, v in VARIANTS.items():
        blocks = v['blocks']
        poly = F2W if v['outline'] == 'F2W' else F2
        outline = os_.Outline(v['outline'], poly)
        r = dict(blocks=blocks, edge={}, overlaps=[], keepout=[], column={}, wall={}, displaced=[])
        for blk in blocks + [P4]:
            ref, b = blk[0], blk[3:7]
            r['edge'][ref] = edge_clearance(outline, b)
            rc = 2.0 if ref == 'U1' else 0.0
            r['column'][ref] = min(rounded_point_dist(b, p, rc) for p in colpts)
            r['wall'][ref] = min(rect_point_dist(b, p) for p in wallpts) if wallpts else 9
            for name, c, rad in keepouts():
                d = rect_point_dist(b, c) - rad
                if d < 0.2:
                    r['keepout'].append((ref, name, d))
        for i, a in enumerate(blocks):
            for bb in blocks[i + 1:]:
                if a[2] == 'zone' or bb[2] == 'zone' or {a[0], bb[0]} == {'U1', 'USB'}:
                    continue
                g = rect_gap(a[3:7], bb[3:7])
                if g < 0.15:
                    r['overlaps'].append((a[0], bb[0], g))
        # V1 parts that are removed, or overlapped by a new block and therefore move
        keep = {}
        for ref, p in parts.items():
            if not p['courtyard'] or ref in v['remove']:
                continue
            xs, ys = [q[0] for q in p['courtyard']], [q[1] for q in p['courtyard']]
            cb = (min(xs), max(xs), min(ys), max(ys))
            hit = [blk[0] for blk in blocks if blk[2] != 'zone' and rect_overlap(cb, blk[3:7])]
            hit += [n for n, c, rad in keepouts() if 'spacer' in n and rect_point_dist(cb, c) < rad]
            if hit:
                r['displaced'].append((ref, p['value'], hit, cb))
            else:
                keep[ref] = cb
        r['kept'] = keep
        r['removed'] = sorted(v['remove'])
        # area budget on a 0.1 mm grid
        step = 0.1
        free = used_new = used_old = 0.0
        disp_area = sum((c[1] - c[0]) * (c[3] - c[2]) for _, _, _, c in r['displaced'])
        y = step / 2
        while y < 29.5:
            for (xa, xb) in outline.intervals(y):
                x = xa + step / 2
                while x < xb:
                    if any(b[3] <= x <= b[4] and b[5] <= y <= b[6] for b in blocks if b[2] != 'zone'):
                        used_new += step * step
                    elif any(c[0] <= x <= c[1] and c[2] <= y <= c[3] for c in keep.values()):
                        used_old += step * step
                    elif any(math.dist((x, y), c) < rad for _, c, rad in keepouts()):
                        pass
                    else:
                        free += step * step
                    x += step
            y += step
        r['area'] = dict(board=os_.area(poly), new=used_new, kept=used_old, free=free, displaced=disp_area)
        # sensor and module figures
        u5 = next(b for b in blocks if b[0] == 'U5')
        u5c = ((u5[3] + u5[4]) / 2, (u5[5] + u5[6]) / 2)
        mod = blocks[0]
        r['u5'] = dict(at=u5c, to_screw=math.dist(u5c, H2), to_centre=math.dist(u5c, CENTRE),
                       to_module=rect_point_dist(mod[3:7], u5c))
        res[key] = r
    return data, feats, parts, res


def column_gap(data, x, level='0.02'):
    """Clear width between the two right (or left) corner columns at position x and slice height level."""
    side = 'R' if x > 27 else 'L'
    top = [p for ch in os_.chains(data, level, 'T' + side) for p in ch if abs(p[0] - x) < 0.06]
    bot = [p for ch in os_.chains(data, level, 'B' + side) for p in ch if abs(p[0] - x) < 0.06]
    if not top or not bot:
        return None
    return min(q[1] for q in bot) - max(q[1] for q in top)


MODULE_SIZES = [('XIAO ESP32S3 (PCB)', 17.8, 21.0), ('ESP32-S3-WROOM-1U', 18.0, 19.2), ('ESP32-S3-MINI-1U', 15.4, 15.4),
                ('USB-C receptacle', 8.94, 7.35)]


# ----------------------------------------------------------------------------- Dubins (CSC) paths, R >= Rmin
TAU = 2 * math.pi


def _mod(a):
    return a % TAU


def dubins_csc(p0, h0, p1, h1, R):
    """Shortest of LSL, RSR, LSR, RSL from pose (p0, h0) to (p1, h1). Returns (length, [(kind, value)...])."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    D = math.hypot(dx, dy)
    d = D / R
    th = math.atan2(dy, dx)
    a, b = _mod(h0 - th), _mod(h1 - th)
    sa, sb, ca, cb = math.sin(a), math.sin(b), math.cos(a), math.cos(b)
    out = []
    p2 = 2 + d * d - 2 * math.cos(a - b) + 2 * d * (sa - sb)
    if p2 >= 0:
        t1 = math.atan2(cb - ca, d + sa - sb)
        out.append((_mod(-a + t1), math.sqrt(p2), _mod(b - t1), 'LSL'))
    p2 = 2 + d * d - 2 * math.cos(a - b) + 2 * d * (sb - sa)
    if p2 >= 0:
        t1 = math.atan2(ca - cb, d - sa + sb)
        out.append((_mod(a - t1), math.sqrt(p2), _mod(-b + t1), 'RSR'))
    p2 = -2 + d * d + 2 * math.cos(a - b) + 2 * d * (sa + sb)
    if p2 >= 0:
        p = math.sqrt(p2)
        t2 = math.atan2(-ca - cb, d + sa + sb) - math.atan2(-2, p)
        out.append((_mod(-a + t2), p, _mod(-b + t2), 'LSR'))
    p2 = d * d - 2 + 2 * math.cos(a - b) - 2 * d * (sa + sb)
    if p2 >= 0:
        p = math.sqrt(p2)
        t2 = math.atan2(ca + cb, d - sa - sb) - math.atan2(2, p)
        out.append((_mod(a - t2), p, _mod(b - t2), 'RSL'))
    best = min(out, key=lambda s: s[0] + s[1] + s[2])
    t, p, q, w = best
    segs = [(w[0], t * R), ('S', p * R), (w[2], q * R)]
    return (t + p + q) * R, segs


def walk_planar(p0, h0, segs, R, z, step=0.25):
    """Sample a planar path (frame: x, y with math-positive turns). Returns points [(x, y, z)], end pose."""
    x, y, h = p0[0], p0[1], h0
    pts = [(x, y, z)]
    for kind, L in segs:
        n = max(1, int(L / step))
        for _ in range(n):
            ds = L / n
            if kind == 'S':
                x += ds * math.cos(h)
                y += ds * math.sin(h)
            else:
                dh = ds / R * (1 if kind == 'L' else -1)
                cx, cy = x - R * math.sin(h) * (1 if kind == 'L' else -1), y + R * math.cos(h) * (1 if kind == 'L' else -1)
                h += dh
                x, y = cx + R * math.sin(h) * (1 if kind == 'L' else -1), cy - R * math.cos(h) * (1 if kind == 'L' else -1)
            pts.append((x, y, z))
    return pts, (x, y), h


def s_curve(p, hdir, z0, z1, R, step=0.25):
    """Vertical S-curve from height z0 to z1 along the horizontal unit direction hdir; returns points, run, angle."""
    h = abs(z1 - z0)
    th = math.acos(1 - h / (2 * R))
    sgn = 1 if z1 > z0 else -1
    pts = []
    n = max(4, int(R * th / step))
    for i in range(n + 1):           # first arc, bending towards z1
        a = th * i / n
        u, w = R * math.sin(a), R * (1 - math.cos(a))
        pts.append((p[0] + hdir[0] * u, p[1] + hdir[1] * u, z0 + sgn * w))
    um, wm = R * math.sin(th), R * (1 - math.cos(th))
    for i in range(1, n + 1):        # second arc, back to horizontal
        a = th * (1 - i / n)
        u, w = 2 * um - R * math.sin(a), 2 * wm - R * (1 - math.cos(a))
        pts.append((p[0] + hdir[0] * u, p[1] + hdir[1] * u, z0 + sgn * w))
    return pts, 2 * um, th


def plen(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


# Seeed 2.4 GHz FPC antenna A-02 (SKU 318020968): radiator 37.4 x 17.5 mm, cable 65 +- 2 mm, 1.13 mm, I-PEX 1.
# Feed point read from the drawing: 11.5 mm from one short end, 6.9 mm from one long edge; the cable runs over
# the radiator towards the far end and is taped about 8 mm after the feed. Thickness assumed 0.3 mm with adhesive.
ANT_L, ANT_W, ANT_T = 37.4, 17.5, 0.3
FEED_FROM_END, FEED_FROM_EDGE, TAPE = 11.5, 6.9, 8.1
CABLE_D, CABLE_LEN_MIN, PLUG_LEN = 1.13, 63.0, 2.0
BEND_R = 5.0                 # design value: 4.5 mm in the Multicomp Mini-1.13 datasheet, Samtec 6.8 mm


def cable_routes(rect, ufl, exit_dir, z_cable, R=BEND_R, z_plug=UFL_PLUG_Z):
    """All feed orientations for a radiator rect (x0, x1, y0, y1) on the lid: plug exit -> S-curve up -> planar CSC
    -> tape point -> feed. Returns a list of dicts sorted by length."""
    x0, x1, y0, y1 = rect
    ex = (ufl[0] + exit_dir[0] * PLUG_LEN, ufl[1] + exit_dir[1] * PLUG_LEN)
    up, run, th = s_curve(ex, exit_dir, z_plug, z_cable, R)
    a = (up[-1][0], up[-1][1])
    ha = math.atan2(exit_dir[1], exit_dir[0])
    out = []
    for end in ('left', 'right'):
        for edge in (FEED_FROM_EDGE, ANT_W - FEED_FROM_EDGE):
            fx = x0 + FEED_FROM_END if end == 'left' else x1 - FEED_FROM_END
            fy = y0 + edge
            d = 1 if end == 'left' else -1           # cable runs from the feed towards the far end
            tx = fx + d * TAPE
            ht = math.atan2(0, -d)                    # arriving at the tape point heading back to the feed
            L, segs = dubins_csc(a, ha, (tx, fy), ht, R)
            pts, endp, _ = walk_planar(a, ha, segs, R, z_cable)
            assert math.dist(endp, (tx, fy)) < 0.05, (endp, tx, fy)
            pts = up + pts[1:] + [(fx, fy, z_cable)]
            total = PLUG_LEN + plen(pts)
            out.append(dict(feed=(fx, fy), tape=(tx, fy), end=end, edge=edge, segs=segs, pts=pts,
                            length=total, s_run=run, s_angle=math.degrees(th)))
    return sorted(out, key=lambda r: r['length'])


# ----------------------------------------------------------------------------- USB-C and cable numbers
USB = dict(
    plug_shell=(8.25, 2.40),          # USB Type-C plug shell, nominal (Type-C specification)
    overmold=(12.35, 6.5),            # largest plug overmold the Type-C specification allows (fit.md)
    receptacle=(8.94, 3.26),          # XIAO receptacle: width from the Seeed STEP, shell height 3.26 typical
    overhang=XIAO_V1['usb'][1] - XIAO_V1['pcb'][1],   # receptacle front beyond the XIAO PCB end (1.53 mm)
    wall_outer=OUTER_WALL, wall_inner=INNER_WALL, cut_old=(13.0, 7.0), cut_new=(9.0, 3.4),
    cut_min=(12.5, 6.7), recept_centre_z=4.45,
    recess_max=0.30)                  # largest recess behind the outer face if the overmold cannot enter (see text)


def xiao_wall():
    p = HERE / 'xiao_wall.json'
    return json.loads(p.read_text(encoding='utf8')) if p.exists() else None


def pcb_clearance_at(dx, xw):
    """Interpolated XIAO PCB to column distance (model) at shift dx from xiao_wall.json; 0 means contact."""
    rows = sorted(xw['sweep'], key=lambda r: r['dx'])
    for a, b in zip(rows, rows[1:]):
        if a['dx'] <= dx <= b['dx']:
            t = (dx - a['dx']) / (b['dx'] - a['dx'])
            f = lambda k: a[k] + t * (b[k] - a[k])
            return min(f('pcb_top'), f('pcb_bottom')), max(f('pcb_overlap_top'), f('pcb_overlap_bottom'))
    return None


def usb_positions():
    """Receptacle front, recess behind the outer face and the outer pocket depth needed for full mating."""
    u, xw = USB, xiao_wall()
    rows = []

    def row(name, dx=None, front=None):
        if front is None:
            front = XIAO_V1['usb'][1] + dx
        recess = u['wall_outer'] - front
        r = dict(name=name, dx=dx, pcb_end=None if dx is None else XIAO_V1['pcb'][1] + dx, front=front,
                 into_hole=front - u['wall_inner'], recess=recess, pocket=max(0.0, recess - u['recess_max']),
                 overmold_entry=max(0.0, recess - u['recess_max']))
        if dx is not None and xw:
            c = pcb_clearance_at(dx, xw)
            r['pcb_column_clearance'], r['pcb_column_overlap_mm3'] = c if c else (None, None)
        rows.append(r)
    row('V1 (fit.md)', 0.0)
    if xw:
        clear = sorted(xw['sweep'], key=lambda r: r['dx'])
        best01 = max(d / 100 for d in range(0, 362) if (pcb_clearance_at(d / 100, xw) or (0, 1))[0] >= 0.10)
        best00 = max(d / 100 for d in range(0, 362) if (pcb_clearance_at(d / 100, xw) or (0, 1))[0] > 0.0
                     and (pcb_clearance_at(d / 100, xw) or (0, 1))[1] == 0)
        row('closest with 0.1 mm per side to the columns (model)', best01)
        row('closest without contact (model)', best00)
    row('recommended (drops in vertically)', XIAO_DX)
    row('owner: PCB end 0.1 mm from the inner wall', XIAO_DX_OWNER)
    row('owner: PCB end on the inner wall', round(INNER_WALL - XIAO_V1['pcb'][1], 3))
    row('B/C: carrier receptacle', front=CARRIER_USB[1])
    return rows


def usb_numbers():
    u = USB
    new_w, new_h = u['cut_new']
    pw, ph = u['plug_shell']
    rw, rh = u['receptacle']
    return dict(
        plug_shell_margin_side=(new_w - pw) / 2, plug_shell_margin_vert=(new_h - ph) / 2,
        receptacle_margin_side=(new_w - rw) / 2, receptacle_margin_vert=(new_h - rh) / 2,
        overmold_passes_9x3_4=u['overmold'][0] <= new_w and u['overmold'][1] <= new_h,
        receptacle_overhang_beyond_xiao_pcb=u['overhang'],
        xiao_pcb_end_needed_for_full_mating=u['wall_outer'] - u['recess_max'] - u['overhang'])


def pad_landing(outline, dx):
    """Share of each XIAO castellated pad (V1 footprint, shifted by dx) that lies on the carrier outline."""
    parts, _ = os_.load_board()
    out = {}
    for pd in parts['U1']['pads']:
        xs = [q[0] + dx for q in pd['poly']]
        ys = [q[1] for q in pd['poly']]
        n = inside = 0
        for i in range(11):
            for j in range(11):
                x = min(xs) + (max(xs) - min(xs)) * i / 10
                y = min(ys) + (max(ys) - min(ys)) * j / 10
                n += 1
                inside += os_.inside((x, y), outline)
        out[pd['pad']] = (pd['net'], round(inside / n, 2))
    return out


AWG30_OHM_PER_M = 0.385        # owner's figure, 385 ohm/km per conductor
PEAK_A = (0.355, 0.5)          # ESP32-S3 Wi-Fi TX peak at 3.3 V (WROOM-1U datasheet table 6-4); 0.5 A supply rating


def cable_drop():
    rows = []
    for L in (0.2, 0.5, 1.0, 2.0, 3.0):
        loop = 2 * AWG30_OHM_PER_M * L
        rows.append((L, loop, loop * PEAK_A[0], loop * PEAK_A[1], loop * PEAK_A[1] / 2))
    return rows


# ----------------------------------------------------------------------------- SVG
class Panel:
    def __init__(self, key, data, parts, res, k=13.0, compact=False, pid='p', ant=None):
        self.key, self.data, self.parts, self.res, self.k, self.compact, self.pid = key, data, parts, res, k, compact, pid
        self.ant = ant
        self.head = 34 if compact else 66
        self.ox, self.oy = (10 if compact else 30) + 3.4 * k, self.head + 4.0 * k
        self.W = int(k * 62 + (20 if compact else 40))
        self.H0 = int(self.head + k * 37.5)
        self.fs = 9 if compact else 11.5
        self.o = []

    def P(self, x, y):
        return self.ox + self.k * x, self.oy + self.k * y

    def d(self, poly):
        return os_.path_d(poly, self.k, self.ox, self.oy)

    def text(self, x, y, s, size=None, colr=None, anchor='start', bold=False, px=False, rotate=None):
        if not px:
            x, y = self.P(x, y)
        extra = ' font-weight="700"' if bold else ''
        if rotate is not None:
            extra += ' transform="rotate(%g %.1f %.1f)"' % (rotate, x, y)
        self.o.append('<text x="%.1f" y="%.1f" font-size="%.1f" text-anchor="%s" fill="%s"%s>%s</text>'
                      % (x, y, size or self.fs, anchor, colr or COL['text'], extra, os_.esc(s)))

    def rect(self, b, fill, stroke, label='', size=None, dash=None, bold=False, op=0.9, sw=1.0):
        a, c = self.P(b[0], b[2]), self.P(b[1], b[3])
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        self.o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="%.2f" stroke="%s" stroke-width="%.1f"%s/>'
                      % (a[0], a[1], c[0] - a[0], c[1] - a[1], fill, op, stroke, sw, da))
        if label:
            s = size or self.fs * 0.85
            lines = label.split('\n')
            for i, ln in enumerate(lines):
                self.text((a[0] + c[0]) / 2, (a[1] + c[1]) / 2 + s * (0.35 + i - (len(lines) - 1) / 2), ln, s,
                          anchor='middle', bold=bold, px=True)

    def circle(self, c, r, fill='none', stroke=None, dash=None, sw=0.8):
        x, y = self.P(*c)
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        self.o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="%s" stroke-width="%.1f"%s/>'
                      % (x, y, self.k * r, fill, stroke or COL['case_line'], sw, da))

    def line(self, a, b, colr, sw=1.0, dash=None):
        p, q = self.P(*a), self.P(*b)
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        self.o.append('<path d="M%.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="%.1f" fill="none"%s/>' % (p[0], p[1], q[0], q[1], colr, sw, da))

    def build(self):
        key, res, o, k, fs = self.key, self.res[self.key], self.o, self.k, self.fs
        v = VARIANTS[key]
        self.text(10, 18 if self.compact else 24, v['title'], 12.5 if self.compact else 17, bold=True, px=True)
        if not self.compact:
            self.text(10, 44, v['sub'], 12, COL['dim'], px=True)
        # case wall band with the USB opening and the four cable holes
        x0, y0 = self.P(-2.5, -2.5)
        x1, y1 = self.P(57.0, 32.0)
        i0, j0 = self.P(*CAVITY[::2])
        i1, j1 = self.P(CAVITY[1], CAVITY[3])
        o.append('<path d="M%.1f,%.1f H%.1f V%.1f H%.1f Z M%.1f,%.1f V%.1f H%.1f V%.1f Z" fill="%s" fill-rule="evenodd" stroke="%s" stroke-width="0.8"/>'
                 % (x0, y0, x1, y1, x0, i0, j0, j1, i1, j0, COL['case'], COL['case_line']))
        for w, h, dash in ((13.0, 13.0, ''), (9.0, 9.0, '1.5 1.5')):
            ux, uy = self.P(54.79, 14.75 - w / 2)
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="white" fill-opacity="0.6" stroke="%s" stroke-width="0.7" stroke-dasharray="%s"/>'
                     % (ux, uy, k * 2.2, k * w, COL['case_line'], dash))
        if not self.compact:
            self.text(56.4, 14.75, 'USB cut 13 x 7 (9 x 3.4 dotted)', 8.5, COL['dim'], 'middle', rotate=90)
        for i, hx in enumerate(HOLES):
            a, b = self.P(hx - HOLE_D / 2, -2.5)
            c, _ = self.P(hx + HOLE_D / 2, -0.29)
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="white" stroke="%s" stroke-width="1"/>'
                     % (a, b, c - a, k * 2.21, COL['conn_line']))
            if not self.compact:
                self.text(hx, -3.0, 'hole %d, x = %.1f' % (i + 1, hx), 8.5, COL['conn_line'], 'middle')
        for c, cp in os_.column_polys(self.data).items():
            o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (self.d(cp), COL['column'], COL['case_line']))
            sx, sy = self.P(1.5 if c[1] == 'L' else 53.0, 1.5 if c[0] == 'T' else 28.0)
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="white" stroke="%s" stroke-width="0.6"/>' % (sx, sy, k * 1.19, COL['case_line']))
        # board
        if v['outline'] == 'F2W':
            o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (self.d(F2W), COL['board'], COL['board_line']))
            o.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.9" stroke-dasharray="3 2"/>' % (self.d(F2), COL['removed']))
        else:
            o.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.9" stroke-dasharray="3 2"/>' % (self.d(F2W), COL['added']))
            o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (self.d(F2), COL['board'], COL['board_line']))
        for c in (H1, H2, RB1, RB2):
            self.circle(c, 2.39, dash='3 2')
        for name, c, rad in keepouts():
            self.circle(c, rad, stroke=COL['dim'], dash='1.5 2', sw=0.7)
        for c in (H1, H2):
            self.circle(c, 1.3, fill='white', stroke=COL['text'], sw=1)
        # kept V1 parts faint, displaced V1 parts in orange outline
        for ref, cb in res['kept'].items():
            if ref.startswith('TP') or ref in ('H1', 'H2'):
                continue
            self.rect(cb, 'none', COL['part'], op=0, sw=0.5)
        for ref, val, hit, cb in res['displaced']:
            self.rect(cb, '#f29e4c', '#c0621a', op=0.18, sw=0.8, dash='2 1.5')
        # new blocks
        style = dict(module=(COL['module'], COL['module_line']), usb=(COL['usb'], COL['part']),
                     sensor=(COL['sensor'], COL['sensor_line']), sd=(COL['sd'], COL['sd_line']),
                     conn=(COL['conn'], COL['conn_line']), power=(COL['power'], COL['power_line']),
                     support=(COL['support'], COL['support_line']), zone=(COL['zone'], COL['dim']))
        for blk in v['blocks']:
            ref, lab, kind, bx = blk[0], blk[1], blk[2], blk[3:7]
            f, s = style[kind]
            dash = '4 3' if kind == 'zone' else None
            size = fs * (0.95 if kind == 'module' else 0.72)
            if self.compact:
                lab = {'module': v['module'], 'zone': 'speed FE', 'support': ''}.get(kind, lab.split(' ')[0])
            elif kind == 'zone':
                lab = 'speed front end\n(D3-D7, R16-R26, DNP options)'
            elif kind == 'support' and ref == 'C':
                lab = 'C9 C10\nR C'
            elif kind == 'support' and ref == 'U7':
                lab = 'U7 load switch\nSD pull-ups, C'
            self.rect(bx, f, s, lab, size=size, dash=dash, bold=kind in ('module', 'sensor', 'sd'),
                      op=0.55 if kind == 'zone' else 0.9)
        if key == 'A':
            self.rect(XIAO_SHIELD, 'none', COL['module_line'], dash='2 2', op=0, sw=0.7)
            # owner's position: XIAO PCB end 0.1 mm from the inner wall -> touches the corner columns
            gx = _sx(XIAO_V1['pcb'], XIAO_DX_OWNER)
            self.rect(gx, 'none', COL['warn'], dash='5 3', op=0, sw=1.0)
            for yy in (gx[2], gx[3]):
                self.line((52.5, yy), (54.5, yy), COL['warn'], 3.0)
            if not self.compact:
                self.text((XIAO_SHIELD[0] + XIAO_SHIELD[1]) / 2, XIAO_SHIELD[3] - 0.8, 'shield can', 8.5, COL['module_line'], 'middle')
                self.text(gx[1] - 0.3, gx[3] + 1.6, 'red dashed: XIAO with its end 0.1 mm from the wall, touches the columns (red)', 8.5, COL['warn'], 'end')
        # blocked fourth header
        b4 = P4[3:7]
        self.rect(b4, 'none', COL['blocked'], dash='3 2', op=0, sw=1.1)
        p, q = self.P(b4[0], b4[2]), self.P(b4[1], b4[3])
        o.append('<path d="M%.1f,%.1f L%.1f,%.1f M%.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="1"/>'
                 % (p[0], p[1], q[0], q[1], p[0], q[1], q[0], p[1], COL['blocked']))
        if not self.compact:
            self.text(44.8, 7.2 if key == 'A' else 6.2, 'P4 blocked', 8.5, COL['blocked'], 'middle', bold=True)
        # cables: wall hole -> header
        for blk in v['blocks']:
            if blk[2] == 'conn':
                cx = (blk[3] + blk[4]) / 2
                self.line((cx, -1.3), (cx, (blk[5] + blk[6]) / 2), COL['conn_line'], 1.6, '4 2')
        # U.FL and the antenna on the lid (projection) from antenna.json
        u = v['ufl']
        self.circle(u, 0.8, fill=COL['ant'], stroke=COL['ant'])
        if self.ant and key == 'A':
            r = self.ant['lid']['rect']
            self.rect((r[0], r[1], r[2], r[3]), 'none', COL['ant'], dash='6 3', op=0, sw=1.3)
            pts = self.ant['lid']['route']['pts']
            d = 'M' + ' L'.join('%.1f,%.1f' % self.P(p[0], p[1]) for p in pts)
            o.append('<path d="%s" stroke="%s" stroke-width="1.4" fill="none"/>' % (d, COL['cable']))
            if not self.compact:
                self.text((r[0] + r[1]) / 2, r[3] - 0.6, 'FPC antenna on the lid, 37.4 x 17.5 (projection)', 9, COL['ant'], 'middle', bold=True)
        elif not self.compact:
            self.text(u[0] + 1.1, u[1] + 0.4, 'U.FL', 8.5, COL['ant'])
        # numbers
        if not self.compact:
            mod = v['blocks'][0]
            lines = ['%s: %.2f mm to the columns, %.2f mm to the walls, %.2f mm to the board edge' %
                     (mod[1], res['column'][mod[0]], res['wall'][mod[0]], res['edge'][mod[0]]),
                     'IIS3DWB %.1f mm from the H2 screw, %.1f mm from the board centre, %.1f mm from the module' %
                     (res['u5']['to_screw'], res['u5']['to_centre'], res['u5']['to_module']),
                     'Area: board %.0f mm², new blocks %.0f, V1 parts kept %.0f, displaced V1 parts need %.0f, free %.0f (keepouts excluded)'
                     % (res['area']['board'], res['area']['new'], res['area']['kept'], res['area']['displaced'], res['area']['free'])]
            conf = ['%s/%s %.2f mm' % (a, b, g) for a, b, g in res['overlaps']]
            if conf:
                lines.append('Block conflicts: ' + ', '.join(conf))
            ty = self.H0 + 8
            for i, ln in enumerate(lines):
                self.text(10, ty + i * (fs + 5), ln, fs, COL['board_line'] if i == 0 else COL['text'], bold=i == 0, px=True)
            self.H = ty + len(lines) * (fs + 5)
        else:
            self.H = self.H0 + 4
        return '\n'.join(o), self.W, self.H


def legend(x, y, fs=11):
    items = [('board', 'carrier outline; red dashed: F2 today; blue dashed: USB end re-cut to x 54.5'), ('module', 'MCU module'), ('sensor', 'IIS3DWB and decoupling'),
             ('sd', 'SD NAND'), ('conn', 'PicoBlade 5-pin header (53398-0571) and cable from the wall hole'),
             ('power', 'power input / regulator'), ('support', 'support parts'), ('zone', 'zone for re-placed V1 parts'),
             ('displaced', 'V1 part that has to move'), ('v1', 'V1 part that stays'), ('keep', 'screw head / lid spacer keepout'),
             ('ant', 'U.FL, antenna cable and FPC antenna (projection)')]
    o = []
    for i, (kind, lab) in enumerate(items):
        yy = y + i * (fs + 7)
        top = yy - fs + 2
        fill, stroke, op, dash = {
            'board': (COL['board'], COL['board_line'], 1, ''), 'module': (COL['module'], COL['module_line'], 1, ''),
            'sensor': (COL['sensor'], COL['sensor_line'], 1, ''), 'sd': (COL['sd'], COL['sd_line'], 1, ''),
            'conn': (COL['conn'], COL['conn_line'], 1, ''), 'power': (COL['power'], COL['power_line'], 1, ''),
            'support': (COL['support'], COL['support_line'], 1, ''), 'zone': (COL['zone'], COL['dim'], 1, '4 3'),
            'displaced': ('#f29e4c', '#c0621a', 0.25, '2 1.5'), 'v1': ('none', COL['part'], 0, ''),
            'keep': ('none', COL['dim'], 0, '1.5 2'), 'ant': ('none', COL['ant'], 0, '6 3')}[kind]
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        o.append('<rect x="%g" y="%g" width="22" height="%g" fill="%s" fill-opacity="%g" stroke="%s"%s/>' % (x, top, fs, fill, op, stroke, da))
        o.append('<text x="%g" y="%g" font-size="%g" fill="%s">%s</text>' % (x + 30, yy, fs, COL['text'], os_.esc(lab)))
    return '\n'.join(o), y + len(items) * (fs + 7)


def antenna_svg(ant, data):
    """Top view of the lid placement and a section along the cable, plus the candidate table."""
    k = 13.0
    o = []
    W = int(62 * k + 60)
    o.append('<text x="10" y="24" font-size="17" font-weight="700" fill="%s">Antenna: FPC A-02 on the lid, cable from the XIAO U.FL (variant A)</text>' % COL['text'])
    o.append('<text x="10" y="44" font-size="12" fill="%s">FreeCAD check against the case model (antenna_fit.py); bend radius %.1f mm, cable %.2f mm;</text>' % (COL['dim'], ant['bend_r'], CABLE_D))
    o.append('<text x="10" y="60" font-size="12" fill="%s">lid slice at the radiator height (white = free); press spacers Ø%.1f at the right bosses</text>' % (COL['dim'], ant.get('design_spacer_d', 2.0)))
    ox, oy = 30 + 3.4 * k, 66 + 4 * k

    def P(x, y):
        return ox + k * x, oy + k * y
    # lid-level obstacles (slice of lid, screws and spacers at the radiator height)
    x0, y0 = P(-2.5, -2.5)
    x1, y1 = P(57.0, 32.0)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s"/>' % (x0, y0, x1 - x0, y1 - y0, COL['case'], COL['case_line']))
    def span(poly):
        return max(p[0] for p in poly) - min(p[0] for p in poly)
    for poly in [q for q in ant['lid']['obstacle_polys'] if span(q) > 57]:
        o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (os_.path_d(poly, k, ox, oy), COL['column'], COL['case_line']))
    for poly in ant['lid']['free_polys']:
        o.append('<path d="%s" fill="white" stroke="%s" stroke-width="0.8"/>' % (os_.path_d(poly, k, ox, oy), COL['case_line']))
    for poly in [q for q in ant['lid']['obstacle_polys'] if span(q) <= 57]:
        o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (os_.path_d(poly, k, ox, oy), COL['column'], COL['case_line']))
    for c in (RB1, RB2):
        cx, cy = P(*c)
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="%s" stroke-dasharray="2 2"/>' % (cx, cy, k * ant.get('design_spacer_d', 2.0) / 2, COL['column'], COL['case_line']))
    o.append('<path d="%s" fill="none" stroke="%s" stroke-width="1" stroke-dasharray="4 3"/>' % (os_.path_d(F2, k, ox, oy), COL['board_line']))
    for b, lab in ((XIAO_PCB, ''), (XIAO_SHIELD, 'shield'), (XIAO_USB, 'USB-C')):
        a, c = P(b[0], b[2]), P(b[1], b[3])
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.5" stroke="%s" stroke-width="0.8"/>' % (a[0], a[1], c[0] - a[0], c[1] - a[1], COL['module'], COL['module_line']))
        if lab:
            o.append('<text x="%.1f" y="%.1f" font-size="9" text-anchor="middle" fill="%s">%s</text>' % ((a[0] + c[0]) / 2, c[1] - 4, COL['module_line'], lab))
    r = ant['lid']['rect']
    a, c = P(r[0], r[2]), P(r[1], r[3])
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.18" stroke="%s" stroke-width="1.6"/>' % (a[0], a[1], c[0] - a[0], c[1] - a[1], COL['ant'], COL['ant']))
    route = ant['lid']['route']
    d = 'M' + ' L'.join('%.1f,%.1f' % P(p[0], p[1]) for p in route['pts'])
    o.append('<path d="%s" stroke="%s" stroke-width="2" fill="none"/>' % (d, COL['cable']))
    fx, fy = P(*route['feed'])
    o.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s"/>' % (fx, fy, COL['ant']))
    o.append('<text x="%.1f" y="%.1f" font-size="10" fill="%s">feed</text>' % (fx + 6, fy - 5, COL['ant']))
    ux, uy = P(*XIAO_UFL)
    o.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s"/><text x="%.1f" y="%.1f" font-size="10" fill="%s">U.FL</text>' % (ux, uy, COL['ant'], ux + 6, uy + 14, COL['ant']))
    o.append('<text x="%.1f" y="%.1f" font-size="11" font-weight="700" fill="%s">top view at the lid: radiator %.1f-%.1f x %.1f-%.1f mm, z %.2f-%.2f</text>'
             % (ox, oy + k * 31.5 + 18, COL['ant'], r[0], r[1], r[2], r[3], ant['lid']['z0'], ant['lid']['z1']))
    # section along x (projection of the route on the xz plane)
    sy0 = oy + k * 31.5 + 48
    kz = k

    def Q(x, z):
        return ox + k * x, sy0 + kz * (16.5 - z)
    def rz(xa, xb, za, zb, fill, stroke, op=1.0, dash=''):
        p, q = Q(xa, zb), Q(xb, za)
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="%.2f" stroke="%s" stroke-width="0.8"%s/>' % (p[0], p[1], q[0] - p[0], q[1] - p[1], fill, op, stroke, da))
    rz(-2.5, 57.0, -6.2, -4.0, COL['case'], COL['case_line'])                     # floor
    rz(-2.5, -0.3, -6.2, 10.7, COL['case'], COL['case_line'])                      # end walls
    rz(54.8, 57.0, -6.2, 10.7, COL['case'], COL['case_line'])
    rz(-2.5, 57.0, 13.3, 15.8, COL['case'], COL['case_line'])                      # lid plate
    rz(-0.3, 0.6, 9.8, 13.3, COL['case'], COL['case_line'])                        # lid lip
    rz(54.0, 54.8, 9.8, 13.3, COL['case'], COL['case_line'])
    for bx in (H1[0], RB1[0]):
        rz(bx - 2.39, bx + 2.39, -4.0, 0.0, COL['column'], COL['case_line'])       # bosses
    rz(0, 52.6, 0, BOARD_T, COL['board'], COL['board_line'])
    rz(XIAO_PCB[0], XIAO_PCB[1], 1.6, 2.85, COL['module'], COL['module_line'])
    rz(XIAO_SHIELD[0], XIAO_SHIELD[1], 2.85, 4.85, COL['module'], COL['module_line'], 0.6)
    rz(XIAO_USB[0], XIAO_USB[1], 2.85, 6.06, COL['usb'], COL['part'])
    rz(XIAO_UFL[0] - 1.5, XIAO_UFL[0] + 1.5, 2.85, 5.35, COL['ant'], COL['ant'], 0.35)
    sr = ant.get('design_spacer_d', 2.0) / 2
    rz(RB1[0] - sr, RB1[0] + sr, 1.6, 13.3, COL['column'], COL['case_line'], 0.5, '2 2')
    rz(r[0], r[1], ant['lid']['z0'], ant['lid']['z1'], COL['ant'], COL['ant'], 0.6)
    for hx in HOLES:
        p, q = Q(hx - HOLE_D / 2, HOLE_Z + HOLE_D / 2), Q(hx + HOLE_D / 2, HOLE_Z - HOLE_D / 2)
        o.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="none" stroke="%s" stroke-dasharray="2 2"/>' % ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (q[0] - p[0]) / 2, (q[1] - p[1]) / 2, COL['conn_line']))
    d = 'M' + ' L'.join('%.1f,%.1f' % Q(p[0], p[2]) for p in route['pts'])
    o.append('<path d="%s" stroke="%s" stroke-width="%.1f" stroke-opacity="0.85" fill="none" stroke-linecap="round"/>' % (d, COL['cable'], k * CABLE_D))
    for z, lab in ((-4.0, 'floor -4.0'), (0, 'boss seat 0'), (1.6, 'carrier top 1.6'), (4.85, 'shield 4.85'),
                   (9.8, 'lid lip 9.8'), (13.3, 'lid 13.3')):
        p = Q(-2.5, z)
        o.append('<text x="%.1f" y="%.1f" font-size="9" text-anchor="end" fill="%s">%s</text>' % (p[0] - 4, p[1] + 3, COL['dim'], lab))
    o.append('<text x="%.1f" y="%.1f" font-size="11" font-weight="700" fill="%s">section (projection on x-z): cable %.1f mm needed of %.0f mm (65 - 2 tolerance), S-curve %.0f°, run %.1f mm; dotted circles: wall holes (y = 0)</text>'
             % (ox, Q(0, -6.2)[1] + 20, COL['ant'], route['length'], CABLE_LEN_MIN, route['s_angle'], route['s_run']))
    # candidate table
    ty = Q(0, -6.2)[1] + 48
    o.append('<text x="10" y="%.1f" font-size="12" font-weight="700" fill="%s">Candidate positions (FreeCAD)</text>' % (ty, COL['text']))
    for i, row in enumerate(ant['candidates']):
        colr = COL['board_line'] if row['fits'] else COL['warn']
        o.append('<text x="10" y="%.1f" font-size="11" fill="%s">%s %s: %s</text>' % (ty + 18 * (i + 1), colr, '✓' if row['fits'] else '✗', os_.esc(row['name']), os_.esc(row['short'])))
    H = ty + 18 * (len(ant['candidates']) + 1) + 10
    return os_.svg_doc('<g transform="translate(45,0)">%s</g>' % '\n'.join(o), W + 60, H, 'Antenna A-02 on the inside of the lid (first round, superseded)',
                       'Top view and section. The radiator fits at x 6.2 to 43.6 mm and y 6.0 to 23.5 mm and needs 52 of 63 mm cable. The five other positions collide. The lid later turned out to face the machine, which rules this position out.')


def usb_svg():
    """End-wall section at y = 14.75 (x-z) with the plug mated, and the view onto the outer wall face."""
    k = 22.0
    u = USB
    zc = u['recept_centre_z']
    o = []
    o.append('<text x="10" y="24" font-size="17" font-weight="700" fill="%s">USB-C through the end wall: XIAO moved +%.2f mm, through-cut 13 x 7 mm</text>' % (COL['text'], XIAO_DX))
    o.append('<text x="10" y="44" font-size="12" fill="%s">Left: section x-z at y = 14.75 with a plug of the largest allowed overmold (12.35 x 6.5) mated. Right: outer wall face. mm.</text>' % COL['dim'])
    ox, oy = 110 - 42 * k, 76

    def Q(x, z):
        return ox + k * x, oy + k * (11 - z)

    def rz(xa, xb, za, zb, fill, stroke, op=1.0, dash='', sw=1.0):
        p, q = Q(xa, zb), Q(xb, za)
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="%.2f" stroke="%s" stroke-width="%.1f"%s/>' % (p[0], p[1], q[0] - p[0], q[1] - p[1], fill, op, stroke, sw, da))

    def txt(x, z, t, size=10, colr=None, anchor='middle', bold=False):
        p = Q(x, z)
        o.append('<text x="%.1f" y="%.1f" font-size="%g" text-anchor="%s" fill="%s"%s>%s</text>' % (p[0], p[1], size, anchor, colr or COL['text'], ' font-weight="700"' if bold else '', os_.esc(t)))
    ch = u['cut_old'][1]
    rz(u['wall_inner'], u['wall_outer'], -6.2, zc - ch / 2, COL['case'], COL['case_line'])
    rz(u['wall_inner'], u['wall_outer'], zc + ch / 2, 10.7, COL['case'], COL['case_line'])
    rz(42, u['wall_inner'], -6.2, -4.0, COL['case'], COL['case_line'])
    rz(42, 52.6, 0, BOARD_T, COL['board'], COL['board_line'])
    rz(52.6, 54.5, 0, BOARD_T, 'none', COL['added'], 0, '3 2')
    pe = XIAO_PCB[1]
    rz(42, pe, 1.6, 2.85, COL['module'], COL['module_line'])
    fr = XIAO_USB[1]
    rz(fr - 7.3, fr, zc - 1.63, zc + 1.63, COL['usb'], COL['part'])
    txt(fr - 3.6, zc - 0.3, 'XIAO receptacle', 9.5)
    # owner's position ghost
    go = _sx(XIAO_V1['pcb'], XIAO_DX_OWNER)
    rz(go[1] - 3, go[1], 1.6, 2.85, 'none', COL['warn'], 0, '4 2')
    rz(XIAO_V1['usb'][1] + XIAO_DX_OWNER - 2.5, XIAO_V1['usb'][1] + XIAO_DX_OWNER, zc - 1.63, zc + 1.63, 'none', COL['warn'], 0, '4 2')
    # plug: shell 6.6 mm beyond the overmold, overmold face 0.3 mm short of the receptacle front when fully mated
    of = fr + u['recess_max']
    rz(of - 6.6, of, zc - 1.2, zc + 1.2, '#cfd8dc', '#455a64', 0.7)
    rz(of, of + 12, zc - 3.25, zc + 3.25, '#90a4ae', '#455a64', 0.9)
    txt(of + 7, zc - 0.3, 'plug overmold 12.35 x 6.5', 9.5, 'white')
    p1, p2 = Q(of, zc + 3.9), Q(u['wall_outer'], zc + 3.9)
    o.append('<path d="M%.1f,%.1f H%.1f" stroke="%s" stroke-width="1.4"/>' % (p1[0], p1[1], p2[0], COL['board_line']))
    txt((of + u['wall_outer']) / 2, zc + 4.4, 'overmold %.1f mm inside the cut' % (u['wall_outer'] - of), 10, COL['board_line'], bold=True)
    p1, p2 = Q(pe, -1.2), Q(u['wall_inner'], -1.2)
    o.append('<path d="M%.1f,%.1f H%.1f" stroke="%s" stroke-width="1.2"/>' % (p1[0], p1[1], p2[0], COL['text']))
    txt((pe + u['wall_inner']) / 2, -1.9, 'XIAO PCB end %.2f mm from the inner wall' % (u['wall_inner'] - pe), 9.5)
    txt(go[1] - 1.2, 0.7, 'red: XIAO 0.1 mm from the wall (touches the columns)', 9, COL['warn'], 'end')
    txt(53.6, -3.0, 'blue dashed: tab to x 54.5 (optional for A, needed for B/C)', 9, COL['added'], 'end')
    for z, lab in ((0, 'boss seat 0'), (1.6, 'carrier top 1.6'), (zc, 'USB centre %.2f' % zc), (-4.0, 'floor -4.0')):
        txt(42, z - 0.15, lab, 9, COL['dim'], 'end')
    # outer face view
    kk = 17.0
    fx0 = Q(69.5, 0)[0] + 30

    def F(y, z):
        return fx0 + kk * (y - 4.0), oy + kk * (11 - z)
    a, b = F(4.0, 10.7), F(25.5, -6.2)
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="%s"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], COL['case'], COL['case_line']))
    for (w, h), colr, dash, lab in ((u['cut_old'], COL['board_line'], '', 'recommended 13.0 x 7.0'),
                                    (u['cut_min'], COL['text'], '4 2', 'minimum 12.5 x 6.7'),
                                    (u['cut_new'], COL['warn'], '1.5 1.5', '9 x 3.4 (not enough)')):
        a, b = F(14.75 - w / 2, zc + h / 2), F(14.75 + w / 2, zc - h / 2)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" fill-opacity="%.2f" stroke="%s" stroke-width="1.3" stroke-dasharray="%s"/>'
                 % (a[0], a[1], b[0] - a[0], b[1] - a[1], kk * 0.5, 'white', 0.9 if not dash else 0, colr, dash))
    for (w, h), fill in ((u['overmold'], 'none'), (u['receptacle'], '#e8e8e8'), (u['plug_shell'], '#cfd8dc')):
        a, b = F(14.75 - w / 2, zc + h / 2), F(14.75 + w / 2, zc - h / 2)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" fill-opacity="0.6" stroke="#455a64" stroke-width="0.8"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], kk * min(h / 2, 1.2), fill))
    y0 = F(0, -6.2)[1] + 18
    for i, (colr, t) in enumerate(((COL['board_line'], 'solid green: recommended 13.0 x 7.0 (0.33 / 0.25 mm per side around the largest overmold)'),
                                   (COL['text'], 'dashed: minimum 12.5 x 6.7 (0.08 / 0.10 mm per side), corner radius <= 0.5'),
                                   (COL['warn'], 'dotted red: 9 x 3.4 passes the plug shell only, not the overmold'),
                                   ('#455a64', 'grey: overmold 12.35 x 6.5, receptacle 8.94 x 3.26, plug shell 8.25 x 2.4'))):
        o.append('<text x="%.1f" y="%.1f" font-size="10.5" fill="%s">%s</text>' % (fx0, y0 + 15 * i, colr, os_.esc(t)))
    H = y0 + 15 * 4 + 10
    return os_.svg_doc('\n'.join(o), max(F(25.5, 0)[0] + 20, fx0 + 480), H, 'USB-C plug through a 13 x 7 mm cut (first round, superseded)',
                       'Section and outside view of the end wall. With the XIAO 1.81 mm from the wall the plug overmold enters a 13.0 x 7.0 mm cut by 2.2 mm. The 9 x 3.4 mm cut passes only the plug shell in this estimate.')


# ----------------------------------------------------------------------------- underside (variant A)
BOSS_CONTACT_R = 2.39 + 0.5      # boss top Ø4.78 (case model) plus 0.5 mm for position tolerance and solder mask
BOTTOM_MAX_H = 3.0               # component height limit: 4.0 mm free to the floor minus 1.0 mm margin
FLOOR_MARKS = (24.6, 29.9, 8.1, 21.3)   # raised floor marks in the case model, 0.1 mm high (3.9 mm free)
BOTTOM_A = [
    ('U6', 'SD NAND (0.8 mm)', 'sd', 21.0, 28.2, 15.6, 24.6),
    ('U7', 'U7 load switch, pull-ups', 'support', 21.0, 27.0, 10.2, 14.8),
    ('PWR', 'power-in protection (TVS, PTC, FET)', 'power', 14.0, 27.0, 5.6, 9.4),
    ('FE', 'speed front end (D3-D7, R16-R26)', 'zone', 0.8, 13.4, 9.0, 21.4),
]
TOP_ONLY = 'module (heat, U.FL, USB), IIS3DWB U5 and its decoupling, PicoBlade headers P1-P3, test pads used in the case'


def underside_numbers(variant='A'):
    v = VARIANTS[variant]
    poly = F2W if v['outline'] == 'F2W' else F2
    ol = os_.Outline(v['outline'], poly)
    step = 0.1
    usable = keep = edge = 0.0
    y = step / 2
    while y < 29.5:
        for xa, xb in ol.intervals(y):
            x = xa + step / 2
            while x < xb:
                if any(math.dist((x, y), c) < BOSS_CONTACT_R for c in (H1, H2, RB1, RB2)):
                    keep += step * step
                elif ol.signed((x, y), reach=0.6) < 0.5:
                    edge += step * step
                else:
                    usable += step * step
                x += step
        y += step
    top_gain = sum((b[4] - b[3]) * (b[6] - b[5]) for b in BOTTOM_A)
    clashes = []
    for b in BOTTOM_A:
        for c in (H1, H2, RB1, RB2):
            d = rect_point_dist(b[3:7], c) - BOSS_CONTACT_R
            if d < 0:
                clashes.append((b[0], c, round(d, 2)))
    return dict(board=os_.area(poly), boss_keepout=keep, edge_band=edge, usable=usable, moved=top_gain, clashes=clashes)


def underside_svg(data, ant_under):
    k = 13.0
    o = []
    W = int(62 * k + 60)
    nums = underside_numbers('A')
    o.append('<text x="10" y="24" font-size="17" font-weight="700" fill="%s">A, carrier underside (seen through the board from above)</text>' % COL['text'])
    o.append('<text x="10" y="44" font-size="12" fill="%s">FreeCAD (underside_fit.py): 4.0 mm from the carrier underside to the floor everywhere except the bosses; parts up to %.1f mm high</text>' % (COL['dim'], BOTTOM_MAX_H))
    ox, oy = 30 + 3.4 * k, 66 + 4 * k

    def P(x, y):
        return ox + k * x, oy + k * y
    x0, y0 = P(-2.5, -2.5)
    x1, y1 = P(57.0, 32.0)
    i0, j0 = P(-0.29, -0.29)
    i1, j1 = P(54.79, 29.79)
    o.append('<path d="M%.1f,%.1f H%.1f V%.1f H%.1f Z M%.1f,%.1f V%.1f H%.1f V%.1f Z" fill="%s" fill-rule="evenodd" stroke="%s"/>'
             % (x0, y0, x1, y1, x0, i0, j0, j1, i1, j0, COL['case'], COL['case_line']))
    for c, cp in os_.column_polys(data).items():
        o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (os_.path_d(cp, k, ox, oy), COL['column'], COL['case_line']))
    o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (os_.path_d(F2, k, ox, oy), COL['board'], COL['board_line']))
    # free height map from underside.json (grid points inside the board)
    if ant_under:
        ol = os_.Outline('F2', F2)
        for x, y, h in ant_under['grid']:
            if h is None or not os_.inside((x, y), F2) or h >= 3.995:
                continue
            a = P(x - 0.25, y - 0.25)
            colr = COL['warn'] if h < 1.0 else '#f2b134'
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.55"/>' % (a[0], a[1], k * 0.5, k * 0.5, colr))
    a, b = P(FLOOR_MARKS[0], FLOOR_MARKS[2]), P(FLOOR_MARKS[1], FLOOR_MARKS[3])
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-dasharray="2 2"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], COL['dim']))
    o.append('<text x="%.1f" y="%.1f" font-size="8.5" fill="%s">floor marks 0.1 mm: 3.9 mm free</text>' % (a[0] + 2, b[1] + 11, COL['dim']))
    for c in (H1, H2, RB1, RB2):
        cx, cy = P(*c)
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" fill-opacity="0.35" stroke="%s" stroke-dasharray="3 2"/>' % (cx, cy, k * BOSS_CONTACT_R, COL['warn'], COL['warn']))
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="white" stroke="%s"/>' % (cx, cy, k * 0.95, COL['text']))
    # top-side parts that stay (ghost)
    a, b = P(XIAO_PCB[0], XIAO_PCB[2]), P(XIAO_PCB[1], XIAO_PCB[3])
    o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-dasharray="6 3"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], COL['module_line']))
    o.append('<text x="%.1f" y="%.1f" font-size="10" text-anchor="middle" fill="%s">XIAO on top (its bottom pads TP1-TP8, BAT need carrier pads here)</text>' % ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, COL['module_line']))
    for blk in VARIANTS['A']['blocks']:
        if blk[0] in ('U5', 'C', 'P1', 'P2', 'P3'):
            a, b = P(blk[3], blk[5]), P(blk[4], blk[6])
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-dasharray="2 2"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], COL['dim']))
            o.append('<text x="%.1f" y="%.1f" font-size="8" text-anchor="middle" fill="%s">%s (top)</text>' % ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 3, COL['dim'], blk[0]))
    style = dict(sd=(COL['sd'], COL['sd_line']), support=(COL['support'], COL['support_line']),
                 power=(COL['power'], COL['power_line']), zone=(COL['zone'], COL['dim']))
    for ref, lab, kind, bx0, bx1, by0, by1 in BOTTOM_A:
        f, st = style[kind]
        a, b = P(bx0, by0), P(bx1, by1)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.85" stroke="%s" stroke-width="1.2"/>' % (a[0], a[1], b[0] - a[0], b[1] - a[1], f, st))
        o.append('<text x="%.1f" y="%.1f" font-size="9.5" font-weight="700" text-anchor="middle" fill="%s">%s</text>' % ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 3, COL['text'], os_.esc(lab)))
    ty = oy + k * 32 + 22
    lines = ['Board %.0f mm²; boss contact keepouts (Ø%.1f) %.0f mm²; 0.5 mm edge band %.0f mm²; usable underside %.0f mm²'
             % (nums['board'], 2 * BOSS_CONTACT_R, nums['boss_keepout'], nums['edge_band'], nums['usable']),
             'Moved to the bottom: SD NAND, load switch cluster, power-in protection, speed front end = %.0f mm² freed on top' % nums['moved'],
             'Stay on top: ' + TOP_ONLY,
             'No screw heads or nuts below (screws come from above into the bosses); no ribs; antenna cable runs above the board (lid route)']
    for i, ln in enumerate(lines):
        o.append('<text x="10" y="%.1f" font-size="11.5" fill="%s"%s>%s</text>' % (ty + i * 17, COL['text'], ' font-weight="700"' if i == 1 else '', os_.esc(ln)))
    return os_.svg_doc('\n'.join(o), W, ty + len(lines) * 17 + 10, 'Variant A, carrier underside, first round',
                       'Underside seen from above with the boss keepouts. 1227 mm2 are usable. SD NAND, its load switch, the power input protection and the speed inputs could move down and free 298 mm2 on top.')


def write_svgs(data, parts, res, ant):
    files = {'A': 'A-xiao.svg', 'B': 'B-wroom1u.svg', 'C': 'C-mini1u.svg'}
    for key, fn in files.items():
        pan = Panel(key, data, parts, res, pid=key.lower(), ant=ant)
        body, w, h = pan.build()
        leg, ly = legend(10, h + 26)
        (HERE / fn).write_text(os_.svg_doc(body + '\n' + leg, w, ly + 4, VARIANTS[key]['title'], VARIANTS[key]['sub'] + '. Top view with block sizes, first round of the study.'), encoding='utf8', newline='\n')
    # overview: three compact panels side by side plus a legend
    out, x = [], 0
    ch = 0
    for key in ('A', 'B', 'C'):
        pan = Panel(key, data, parts, res, k=8.0, compact=True, pid='o' + key.lower(), ant=ant)
        body, w, h = pan.build()
        out.append('<g transform="translate(%d,0)">%s</g>' % (x, body))
        x += w + 6
        ch = max(ch, h)
    leg, ly = legend(12, ch + 22, 10)
    out.append(leg)
    (HERE / 'overview.svg').write_text(os_.svg_doc('\n'.join(out), x, ly + 4, 'Variants A, B and C side by side, first round',
        'Three top views in the same case: XIAO ESP32S3 at the USB end, ESP32-S3-WROOM-1U and ESP32-S3-MINI-1U in the middle of the board with a separate USB-C receptacle. A was chosen.'), encoding='utf8', newline='\n')
    if ant:
        (HERE / 'antenna.svg').write_text(antenna_svg(ant, data), encoding='utf8', newline='\n')
    (HERE / 'usb-cutout.svg').write_text(usb_svg(), encoding='utf8', newline='\n')
    up = HERE / 'underside.json'
    under = json.loads(up.read_text(encoding='utf8')) if up.exists() else None
    (HERE / 'A-underside.svg').write_text(underside_svg(data, under), encoding='utf8', newline='\n')


# ----------------------------------------------------------------------------- report
def report(res, ant, data=None):
    if data:
        print('== Clear width between the corner columns (model; physical about 0.2 mm less at the USB end)')
        for lev in ('0.02', '1.60', '3.20', '6.40'):
            row = []
            for x in (48.6, 49.5, 50.0, 51.2, 52.0, 52.5, 53.5, 54.5, 5.0, 3.0):
                g = column_gap(data, x, lev)
                row.append('x=%.1f: %s' % (x, '%.2f' % g if g else '-'))
            print('  z %s  ' % lev + ', '.join(row))
        for name, w, l in MODULE_SIZES:
            print('  %-20s width %.2f: right gap model 17.66 -> %+.2f per side, physical 17.6 -> %+.2f per side' % (name, w, (17.66 - w) / 2, (17.6 - w) / 2))
    print('== Blocks per variant (courtyards; clearances in mm)')
    for key, r in res.items():
        print('\n-- %s' % VARIANTS[key]['title'])
        for blk in r['blocks'] + [P4]:
            ref = blk[0]
            print('  %-4s %-34s x %5.2f-%5.2f y %5.2f-%5.2f  edge %+5.2f  columns %5.2f  walls %5.2f'
                  % (ref, blk[1], blk[3], blk[4], blk[5], blk[6], r['edge'][ref], r['column'][ref], r['wall'][ref]))
        print('  overlaps between new blocks:', r['overlaps'] or 'none')
        print('  keepout hits:', ['%s/%s %.2f' % k for k in r['keepout']] or 'none')
        print('  removed V1 parts:', ', '.join(r['removed']))
        print('  displaced V1 parts (%d):' % len(r['displaced']), ', '.join('%s(%s)' % (ref, '+'.join(h)) for ref, _, h, _ in r['displaced']))
        a = r['area']
        print('  area: board %.1f, new %.1f, kept V1 %.1f, displaced V1 %.1f, free %.1f mm2' % (a['board'], a['new'], a['kept'], a['displaced'], a['free']))
        print('  IIS3DWB at (%.2f, %.2f): %.2f mm from H2, %.2f from the board centre, %.2f from the module'
              % (*r['u5']['at'], r['u5']['to_screw'], r['u5']['to_centre'], r['u5']['to_module']))
    print('\n== Underside (variant A)')
    print('  ', {k: (round(v, 1) if isinstance(v, float) else v) for k, v in underside_numbers('A').items()})
    print('\n== USB-C')
    for k_, v_ in usb_numbers().items():
        print('  %s: %s' % (k_, v_))
    for r in usb_positions():
        print('  %-52s dx %s  PCB end %s  front %.2f  into wall %+.2f  recess %.2f  overmold entry %.2f  column clearance %s'
              % (r['name'], r['dx'], r['pcb_end'] and round(r['pcb_end'], 2), r['front'], r['into_hole'], r['recess'], r['overmold_entry'],
                 r.get('pcb_column_clearance') if r.get('pcb_column_clearance') is None else round(r['pcb_column_clearance'], 3)))
    print('\n== XIAO castellated pads on the carrier (share of pad area)')
    for name, ol, dx in (('V1, F2', F2, 0.0), ('dx %.2f, F2' % XIAO_DX, F2, XIAO_DX), ('dx %.2f, F2 re-cut' % XIAO_DX, F2W, XIAO_DX),
                         ('dx %.2f, F2' % XIAO_DX_OWNER, F2, XIAO_DX_OWNER), ('dx %.2f, F2 re-cut' % XIAO_DX_OWNER, F2W, XIAO_DX_OWNER)):
        pl = pad_landing(ol, dx)
        bad = ', '.join('%s %s %.0f%%' % (k, v[0], 100 * v[1]) for k, v in pl.items() if v[1] < 0.999)
        print('  %-20s %s' % (name, bad or 'all 14 pads fully on the carrier'))
        print('  %-20s XIAO PCB overhangs the carrier outline by %.2f mm in x' % ('', max(0.0, XIAO_V1['pcb'][1] + dx - max(p[0] for p in ol))))
    print('\n== Power cable drop, AWG30 %.3f ohm/m per conductor' % AWG30_OHM_PER_M)
    for L, loop, d1, d2, d3 in cable_drop():
        print('  %.1f m: loop %.2f ohm, %.2f V at %.3f A, %.2f V at %.1f A, %.2f V at 0.5 A with two contacts per rail' % (L, loop, d1, PEAK_A[0], d2, PEAK_A[1], d3))
    if ant:
        print('\n== Antenna (from antenna.json)')
        for row in ant['candidates']:
            print('  %-40s %s  %s' % (row['name'], 'fits' if row['fits'] else 'no', row['short']))
        print('  lid distances:', json.dumps(ant['lid']['distances']))
    else:
        print('\nantenna.json missing: run freecadcmd antenna_fit.py, then this script again')


def write_placement():
    out = {k: dict(blocks=[list(b) for b in v['blocks']], ufl=v['ufl'], ufl_exit=v['ufl_exit']) for k, v in VARIANTS.items()}
    (HERE / 'placement.json').write_text(json.dumps(out, indent=1), encoding='utf8', newline='\n')


def main():
    data, feats, parts, res = analyse()
    write_placement()
    antp = HERE / 'antenna.json'
    ant = json.loads(antp.read_text(encoding='utf8')) if antp.exists() else None
    report(res, ant, data)
    write_svgs(data, parts, res, ant)


if __name__ == '__main__':
    main()
