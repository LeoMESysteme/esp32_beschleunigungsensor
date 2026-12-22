"""Outline study for the V1 carrier: plain 90 degree corners instead of the curved corner cutouts.

Read-only study. It reads the carrier outline from hardware/v1/tools/pcb.py, parts, pads, tracks
and vias from hardware/v1/carrier/carrier.kicad_pcb and the case columns from columns.json
(written by extract_columns.py with FreeCAD). It changes none of them. Standard library only.

    python study.py            # prints the numbers and writes the SVG sketches here

The study describes the V1 board with the DF40 connector J1. The files in hardware/v1 now hold Rev A, so
point PCB_V1_OUTPUT at a copy of the earlier revision (tools/ and carrier/ are enough):

    git archive ea5b0fd hardware/v1/tools hardware/v1/carrier | tar -x -C <dir>
    PCB_V1_OUTPUT=<dir>/hardware/v1 python study.py

Coordinates are carrier coordinates in mm: origin at the upper left bounding corner in top view,
x right, y down, z = 0 at the boss seat (carrier underside).
"""
import ast
import json
import math
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V1 = Path(os.environ.get('PCB_V1_OUTPUT', HERE.parents[1]))

COPPER_EDGE = 0.25    # min_copper_edge_clearance of the V1 board rules (gen.py)
COLUMN_TARGET = 0.30  # clearance target between board edge and case columns
PHYSICAL = 0.10       # the physical USB-end columns stand about 0.2 mm closer together
ROUTER_R = 0.50       # assumed router radius in inside corners; the V1 docs state none

# Outline parameters of the new options (chosen from the column geometry, see outline-study.md).
L_NOTCH = 7.00        # left notches: x < 7.0 and y < 7.0 (y > 22.5)
X_RIGHT = 47.50       # right notches start here ...
Y_RIGHT = 6.25        # ... and reach down to y = 6.25 (up to y = 23.25)
TIP_R, Y_RIGHT_TIP = 1.0, 6.20   # variant B': R1 on the two outer tab corners, notches to y = 6.2
F_R = 5.5             # F: cutout radius about the column axes (1.5 / 53.0, 1.5 / 28.0); legs at x = 7.0 and 47.5
F2_RHO, F2_YT = 4.0, 6.40       # F2: right cutout radius and straight tab edge y (sharp tab tips)
LENGTH, WIDTH = 52.6, 29.5


# ----------------------------------------------------------------------------- geometry
def arc_points(p0, pm, p1, step=0.05):
    """Points on the circular arc from p0 through pm to p1 (p0 excluded, p1 included)."""
    (ax, ay), (bx, by), (cx, cy) = p0, pm, p1
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0, am, a1 = (math.atan2(p[1] - uy, p[0] - ux) for p in (p0, pm, p1))

    def ccw(a, b):
        return (b - a) % (2 * math.pi)
    sweep = ccw(a0, a1)
    if ccw(a0, am) > sweep:          # mid point not on the ccw path: go clockwise
        sweep -= 2 * math.pi
    n = max(2, int(abs(sweep) * r / step))
    return [(ux + r * math.cos(a0 + sweep * i / n), uy + r * math.sin(a0 + sweep * i / n)) for i in range(1, n + 1)]


def fillet(poly, idx, r=ROUTER_R, step=0.05):
    """Replace the corners poly[i] for i in idx by circular fillets of radius r."""
    out = []
    n = len(poly)
    for i, p in enumerate(poly):
        if i not in idx:
            out.append(p)
            continue
        a, b = poly[i - 1], poly[(i + 1) % n]
        u = [(a[k] - p[k]) / math.dist(a, p) for k in (0, 1)]
        v = [(b[k] - p[k]) / math.dist(b, p) for k in (0, 1)]
        half = math.acos(max(-1, min(1, u[0] * v[0] + u[1] * v[1]))) / 2
        t = r / math.tan(half)
        p0 = (p[0] + u[0] * t, p[1] + u[1] * t)
        p1 = (p[0] + v[0] * t, p[1] + v[1] * t)
        bis = [u[0] + v[0], u[1] + v[1]]
        bl = math.hypot(*bis)
        c = (p[0] + bis[0] / bl * r / math.sin(half), p[1] + bis[1] / bl * r / math.sin(half))
        m = (c[0] - bis[0] / bl * r, c[1] - bis[1] / bl * r)
        out.append(p0)
        out.extend(arc_points(p0, m, p1, step))
    return out


def area(poly):
    return abs(sum(poly[i - 1][0] * p[1] - p[0] * poly[i - 1][1] for i, p in enumerate(poly))) / 2


def inside(pt, poly):
    x, y = pt
    c = False
    for i, (x1, y1) in enumerate(poly):
        x0, y0 = poly[i - 1]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def seg_dist(p, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


class Outline:
    def __init__(self, name, poly):
        self.name, self.poly = name, poly
        self.edges = [(poly[i - 1], p) for i, p in enumerate(poly)]
        self.boxes = [(min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])) for a, b in self.edges]

    def signed(self, p, reach=3.0):
        """Signed distance to the outline, positive inside. Distances beyond reach are capped."""
        d = reach
        for (a, b), (x0, x1, y0, y1) in zip(self.edges, self.boxes):
            if x0 - d <= p[0] <= x1 + d and y0 - d <= p[1] <= y1 + d:
                d = min(d, seg_dist(p, a, b))
        return d if inside(p, self.poly) else -d

    def intervals(self, y):
        xs = sorted(x0 + (y - y0) * (x1 - x0) / (y1 - y0) for (x0, y0), (x1, y1) in self.edges if (y0 > y) != (y1 > y))
        return list(zip(xs[::2], xs[1::2]))


def overlap_len(i1, i2):
    return sum(max(0, min(b, d) - max(a, c)) for a, b in i1 for c, d in i2)


def compare_area(a, b, dy=0.01):
    """Areas of a, b, a without b and b without a by scan lines."""
    both = 0.0
    y = -1 + dy / 2
    while y < 31:
        both += overlap_len(a.intervals(y), b.intervals(y)) * dy
        y += dy
    A, B = area(a.poly), area(b.poly)
    return A, B, A - both, B - both


# ----------------------------------------------------------------------------- outlines
def today():
    src = (V1 / 'tools' / 'pcb.py').read_text(encoding='utf8')
    edge = ast.literal_eval(re.search(r'^edge=(\[.*\])$', src, re.M).group(1))
    pts = [tuple(edge[0])]
    for e in edge[1:]:
        if len(e) == 4:
            pts.extend(arc_points(pts[-1], e[:2], e[2:]))
        else:
            pts.append(tuple(e))
    if math.dist(pts[0], pts[-1]) < 1e-6:
        pts.pop()
    return pts


def option_b(tab_r=0.0, yr=None):
    L, XR, YR = L_NOTCH, X_RIGHT, yr or Y_RIGHT
    p = [(L, 0), (XR, 0), (XR, YR), (LENGTH, YR), (LENGTH, WIDTH - YR), (XR, WIDTH - YR), (XR, WIDTH),
         (L, WIDTH), (L, WIDTH - L), (0, WIDTH - L), (0, L), (L, L)]
    p = fillet(p, {2, 5, 8, 11})              # the four inside corners get the router radius
    if tab_r:                                 # variant: round the two outer tab corners
        p = fillet(p, {i for i, q in enumerate(p) if q in ((LENGTH, YR), (LENGTH, WIDTH - YR))}, tab_r)
    return p


def option_c_rect():
    return [(L_NOTCH, 0), (X_RIGHT, 0), (X_RIGHT, WIDTH), (L_NOTCH, WIDTH)]


def option_c_tab():
    XR, YR = X_RIGHT, Y_RIGHT
    p = [(L_NOTCH, 0), (XR, 0), (XR, YR), (LENGTH, YR), (LENGTH, WIDTH - YR), (XR, WIDTH - YR), (XR, WIDTH), (L_NOTCH, WIDTH)]
    return fillet(p, {2, 5})


def arc_c(c, r, a0, a1):
    """Points of a circular arc about c from angle a0 to a1 (degrees, y down), start excluded."""
    pt = lambda a: (c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a)))
    return arc_points(pt(a0), pt((a0 + a1) / 2), pt(a1))


def mirror_y(pts):
    return [(x, WIDTH - y) for x, y in reversed(pts)]


def f_left():
    """Left cutouts of F1 and F2: quarter arcs about the column axes with straight legs tangent to them,
    so that every corner is 90 degrees and no inside corner remains. Returns the left edge chain from
    the bottom leg corner (7.0, 29.5) to the top leg corner (7.0, 0)."""
    R, cx = F_R, 1.5
    top = [(cx + R, cx)] + arc_c((cx, cx), R, 0, 90) + [(0, cx + R)]   # (7.0, 1.5) .. (1.5, 7.0) .. (0, 7.0)
    return [(cx + R, WIDTH), (cx + R, WIDTH - cx)] + arc_c((cx, WIDTH - cx), R, 0, -90) + [(0, WIDTH - cx - R)] + list(reversed(top)) + [(cx + R, 0)]


def option_f1():
    """F1: all four cutouts concentric with the columns (R = F_R). On the right the arc runs into the tab end
    x = 52.6 before it turns horizontal, because the column axis (x = 53.0) lies beyond the tab end."""
    R, cx = F_R, 53.0
    a_tip = math.degrees(math.acos((LENGTH - cx) / R))      # angle where the arc reaches x = 52.6
    top = [(cx - R, 0), (cx - R, 1.5)] + arc_c((cx, 1.5), R, 180, a_tip)
    right = top + mirror_y(top)
    left = f_left()
    return right + left


def option_f2():
    """F2: left as F1. Right: leg at x = 47.5, rounded inside corner R = F2_RHO tangent to the leg and to a
    straight tab edge y = F2_YT that ends in a sharp 90 degree tip at x = 52.6."""
    rho, yt, xl = F2_RHO, F2_YT, LENGTH - 5.1
    top = [(xl, 0), (xl, yt - rho)] + arc_c((xl + rho, yt - rho), rho, 180, 90) + [(LENGTH, yt)]
    right = top + mirror_y(top)
    left = f_left()
    return right + left


def tip_angle_f1():
    return 90 + math.degrees(math.asin((53.0 - LENGTH) / F_R))


def option_d():
    return [(0, 0), (LENGTH, 0), (LENGTH, WIDTH), (0, WIDTH)]


# ----------------------------------------------------------------------------- case columns
def load_case():
    data = json.loads((HERE / 'columns.json').read_text(encoding='utf8'))
    board_levels = [k for k in data['levels'] if float(k) <= 1.6]
    walls = {'top': -1, 'bottom': -1, 'left': -1, 'right': -1}
    feats = {c: [] for c in ('TL', 'BL', 'TR', 'BR')}
    wallpts = []
    for k in board_levels:
        for w in data['levels'][k]:
            for x, y in w:
                if y < -0.2 or y > 29.7 or x < -0.2 or x > 54.7:
                    wallpts.append((x, y))
                    continue
                if 1.0 < math.hypot(x - (1.5 if x < 27 else 53.0), y - (1.5 if y < 15 else 28.0)) < 1.4:
                    continue          # lid screw hole inside the column
                feats[('T' if y < 15 else 'B') + ('L' if x < 27 else 'R')].append((x, y))
    return data, feats, wallpts


def chains(data, level, corner):
    """Ordered boundary chains of one corner column at one level (for drawing)."""
    out = []
    for w in data['levels'][level]:
        sel = [(x, y) for x, y in w if (x < 27) == (corner[1] == 'L') and (y < 15) == (corner[0] == 'T')]
        if len(sel) < 10:
            continue
        # drop the screw hole wire (small closed loop)
        xs = [p[0] for p in sel]
        if max(xs) - min(xs) < 3:
            continue
        # rotate so that the largest jump between consecutive points is at the end
        jumps = [math.dist(sel[i - 1], sel[i]) for i in range(len(sel))]
        j = max(range(len(sel)), key=lambda i: jumps[i])
        out.append(sel[j:] + sel[:j])
    return out


def fit_circle(pts):
    """Algebraic least-squares circle (Kasa)."""
    sx = sy = sxx = syy = sxy = sz = sxz = syz = 0.0
    n = len(pts)
    for x, y in pts:
        z = x * x + y * y
        sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y; sz += z; sxz += x * z; syz += y * z
    m = [[sxx, sxy, sx, sxz], [sxy, syy, sy, syz], [sx, sy, n, sz]]
    for i in range(3):                       # Gauss elimination
        piv = max(range(i, 3), key=lambda r: abs(m[r][i]))
        m[i], m[piv] = m[piv], m[i]
        for r in range(3):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [a - f * b for a, b in zip(m[r], m[i])]
    a, b, c = (m[i][3] / m[i][i] for i in range(3))
    cx, cy = a / 2, b / 2
    return cx, cy, math.sqrt(c + cx * cx + cy * cy)


def describe_column(data, level, corner):
    """Face positions, inner corner radius and wall fillets of one column at one level."""
    pts = [p for ch in chains(data, level, corner) for p in ch]
    sx = 1 if corner[1] == 'L' else -1       # mirror into the frame of the upper left corner
    sy = 1 if corner[0] == 'T' else -1
    X0 = 0.0 if sx > 0 else 54.5              # the cavity is symmetric about x = 27.25
    Y0 = 0.0 if sy > 0 else WIDTH             # and about y = 14.75
    q = [((x - X0) * sx, (y - Y0) * sy) for x, y in pts]
    face_x = sorted(x for x, y in q if 0.95 < y < 1.45)[len([1 for x, y in q if 0.95 < y < 1.45]) // 2]
    face_y = sorted(y for x, y in q if 0.95 < x < 1.45)[len([1 for x, y in q if 0.95 < x < 1.45]) // 2]
    cx, cy, r = fit_circle([(x, y) for x, y in q if x > 1.6 and y > 1.6 and x < face_x - 0.05 and y < face_y - 0.05])
    fx, fy, fr = fit_circle([(x, y) for x, y in q if x > face_x + 0.02 and -0.25 < y < 1.0])
    back = lambda x, y: (round(X0 + sx * x, 2), round(Y0 + sy * y, 2))
    return dict(face_x=back(face_x, 0)[0], face_y=back(0, face_y)[1], centre=back(cx, cy), r=round(r, 2),
                wall_fillet_r=round(fr, 2), fillet_end_x=back(fx, 0)[0], fillet_end_y=back(0, fx)[1])


def column_clearance(outline, feats, wallpts):
    res = {}
    for c, pts in feats.items():
        best = 1e9
        for p in pts:
            d = outline.signed(p, reach=4.0)
            best = min(best, -d)              # point outside the board -> positive clearance
        res[c] = best
    res['walls'] = min(-outline.signed(p, reach=1.0) for p in wallpts)
    return res


def bosses(data):
    rings = []
    for w in data['bosses']['-0.50']:
        cx, cy, r = fit_circle(w)
        rings.append((round(cx, 2), round(cy, 2), round(r, 2)))
    return rings


def boss_support(outline, rings):
    """Fraction of each boss top annulus (seat) that lies under the board."""
    out = {}
    outer = [b for b in rings if b[2] > 2]
    inner = {(round(b[0]), round(b[1])): b[2] for b in rings if b[2] < 2}
    for cx, cy, r in outer:
        ri = inner.get((round(cx), round(cy)), 0)
        n = tot = 0
        for i in range(40):
            for j in range(40):
                x = cx - r + (i + .5) * 2 * r / 40
                y = cy - r + (j + .5) * 2 * r / 40
                if ri < math.hypot(x - cx, y - cy) <= r:
                    tot += 1
                    n += inside((x, y), outline.poly)
        out[(cx, cy)] = n / tot
    return out


# ----------------------------------------------------------------------------- board file
def sexpr(text):
    tokens = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    stack = [[]]
    for t in tokens:
        if t == '(':
            stack.append([])
        elif t == ')':
            e = stack.pop()
            stack[-1].append(e)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def find(node, key):
    return [e for e in node if isinstance(e, list) and e and e[0] == key]


def first(node, key):
    f = find(node, key)
    return f[0] if f else None


def rot(dx, dy, ang):
    a = math.radians(ang)
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def load_board():
    root = sexpr((V1 / 'carrier' / 'carrier.kicad_pcb').read_text(encoding='utf8'))
    if not any(e[2] == 'J1' for f in find(root, 'footprint') for e in find(f, 'property') if e[1] == 'Reference'):
        raise SystemExit('%s is not the V1 board with J1. Set PCB_V1_OUTPUT, see the docstring of study.py.' % V1)
    nets = {e[1]: e[2].lstrip('/') for e in find(root, 'net')}
    parts, copper = {}, []
    for fpn in find(root, 'footprint'):
        at = first(fpn, 'at')
        X, Y = float(at[1]) - 100, float(at[2]) - 80
        th = float(at[3]) if len(at) > 3 else 0.0
        ref = next(e[2] for e in find(fpn, 'property') if e[1] == 'Reference')
        attr = first(fpn, 'attr') or []
        lib = fpn[1].split(':')[-1]
        crt = []
        for r in find(fpn, 'fp_rect'):
            if first(r, 'layer')[1].endswith('CrtYd'):
                (x0, y0), (x1, y1) = [(float(first(r, k)[1]), float(first(r, k)[2])) for k in ('start', 'end')]
                pts = [rot(x, y, th) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                crt = [(X + a, Y + b) for a, b in pts]
        pads = []
        for p in find(fpn, 'pad'):
            pa = first(p, 'at')
            dx, dy = float(pa[1]), float(pa[2])
            pang = float(pa[3]) if len(pa) > 3 else 0.0
            w, h = (float(v) for v in first(p, 'size')[1:3])
            ox, oy = rot(dx, dy, th)
            cx, cy = X + ox, Y + oy
            corners = [rot(u, v, pang) for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
            net = first(p, 'net')
            item = dict(kind='hole' if p[2] == 'np_thru_hole' else 'pad', ref=ref, pad=p[1],
                        net=nets.get(net[1], '') if net else '', poly=[(cx + a, cy + b) for a, b in corners],
                        round=p[3] == 'circle', c=(cx, cy), r=min(w, h) / 2)
            pads.append(item)
            copper.append(item)
        parts[ref] = dict(ref=ref, lib=lib, at=(X, Y), angle=th, courtyard=crt, pads=pads,
                          dnp='dnp' in attr, value=next(e[2] for e in find(fpn, 'property') if e[1] == 'Value'))
    for s in find(root, 'segment'):
        a = (float(first(s, 'start')[1]) - 100, float(first(s, 'start')[2]) - 80)
        b = (float(first(s, 'end')[1]) - 100, float(first(s, 'end')[2]) - 80)
        copper.append(dict(kind='track', ref='track', net=nets.get(first(s, 'net')[1], ''), a=a, b=b,
                           r=float(first(s, 'width')[1]) / 2, layer=first(s, 'layer')[1]))
    for v in find(root, 'via'):
        c = (float(first(v, 'at')[1]) - 100, float(first(v, 'at')[2]) - 80)
        copper.append(dict(kind='via', ref='via', net=nets.get(first(v, 'net')[1], ''), c=c, r=float(first(v, 'size')[1]) / 2))
    for g in find(root, 'gr_rect'):
        if first(g, 'layer')[1] == 'F.Cu':
            (x0, y0), (x1, y1) = [(float(first(g, k)[1]) - 100, float(first(g, k)[2]) - 80) for k in ('start', 'end')]
            copper.append(dict(kind='logo', ref='logo', net='', poly=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r=0))
    return parts, copper


def samples(item, step=0.05):
    """Boundary sample points of an item and the radius to subtract."""
    if item['kind'] == 'track':
        a, b = item['a'], item['b']
        n = max(1, int(math.dist(a, b) / step))
        return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)], item['r']
    if item['kind'] == 'via' or (item['kind'] in ('pad', 'hole') and item.get('round') and abs(item['poly'][0][0] - item['poly'][2][0]) - abs(item['poly'][0][1] - item['poly'][2][1]) < 1e-6):
        return [item['c']], item['r']
    poly = item['poly']
    pts = []
    for i, p in enumerate(poly):
        q = poly[i - 1]
        n = max(1, int(math.dist(p, q) / step))
        pts.extend((q[0] + (p[0] - q[0]) * k / n, q[1] + (p[1] - q[1]) * k / n) for k in range(n))
    return pts, 0.0


def clearance(item_pts, r, outline):
    return min(outline.signed(p) for p in item_pts) - r


def board_check(outline, parts, copper):
    """Clearances of all courtyards and copper to an outline."""
    crt = {}
    for ref, p in parts.items():
        if p['courtyard']:
            pts, _ = samples(dict(kind='rect', poly=p['courtyard']))
            crt[ref] = clearance(pts, 0, outline)
    cu = []
    for it in copper:
        pts, r = samples(it)
        cu.append((clearance(pts, r, outline), it))
    return crt, cu


# ----------------------------------------------------------------------------- option E
# Rough placement of the IIS3DWB on the carrier (option B outline, J1 and the daughterboard
# removed). Sizes are courtyards: LGA-14 2.5 x 3.0 mm body, 0603 passives, JST SH 6-pin top entry.
E_REMOVE = {'J1', 'R35'}            # DF40 receptacle and the CS2_S bridge that only served it
E_PARTS = [
    # ref, label, x, y, w, h (courtyard). Found by a free-space search next to H2 (see outline-study.md).
    ('U5', 'IIS3DWB', 14.0, 20.4, 3.6, 3.1),
    ('C10', '100n VDDIO', 14.4, 17.9, 3.0, 1.5),   # pin 5, datasheet fig. 20: 100 nF ceramic
    ('C9', '100n VDD', 16.7, 20.4, 1.5, 3.0),      # pin 8, 100 nF ceramic
    ('J5', 'EXT. SENSOR (opt.)', 15.2, 13.0, 4.5, 8.0),  # JST SH 6-pin top entry, 3V3 GND SCK MOSI MISO CS
]


def e_parts():
    out = []
    for ref, label, x, y, w, h in E_PARTS:
        if w and h:
            out.append(dict(ref=ref, label=label, at=(x, y), courtyard=[(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]))
    return out


def rect_overlap(a, b, margin=0.0):
    ax0, ax1 = min(p[0] for p in a), max(p[0] for p in a)
    ay0, ay1 = min(p[1] for p in a), max(p[1] for p in a)
    bx0, bx1 = min(p[0] for p in b), max(p[0] for p in b)
    by0, by1 = min(p[1] for p in b), max(p[1] for p in b)
    return ax0 < bx1 + margin and bx0 < ax1 + margin and ay0 < by1 + margin and by0 < ay1 + margin


# ----------------------------------------------------------------------------- analysis
OPTIONS = [
    ('A', 'A  Today (reference)', 'Curved cutouts around the four corner columns, chamfered flanks to the USB tab.'),
    ('B', 'B  90° notches', 'Rectangular notches around each column, same overall size and USB tab.'),
    ('C', 'C  Rectangle plus USB tab (Hammond)', 'Largest rectangle between the columns, x = 7.0 to 47.5 mm, plus the tab.'),
    ('D', 'D  Plain rectangle (BOPLA only)', 'Full 52.6 x 29.5 mm rectangle. Does not fit the Hammond case.'),
    ('E', 'E  Sensor on the carrier', 'Option B outline, IIS3DWB on the carrier near H2, no DF40 and no daughterboard.'),
    ('F1', 'F1  Max. 90°, cutouts concentric with the columns', 'R5.5 cutouts about the column axes with tangent legs; the right arcs run into the tab end at about 94°.'),
    ('F2', 'F2  Max. 90°, rectangular USB tab', 'Left as F1; right: leg at x = 47.5, R4 inside corner, straight tab edges with sharp 90° tips.'),
]


def analyse():
    data, feats, wallpts = load_case()
    parts, copper = load_board()
    rings = bosses(data)
    polys = {'A': today(), 'B': option_b(), 'C': option_c_tab(), 'C1': option_c_rect(), 'D': option_d(),
             "B'": option_b(TIP_R, Y_RIGHT_TIP), 'F1': option_f1(), 'F2': option_f2()}
    polys['E'] = polys['B']
    outl = {k: Outline(k, p) for k, p in polys.items()}
    res = {}
    for k, o in outl.items():
        r = dict(poly=o.poly, columns=column_clearance(o, feats, wallpts), area=compare_area(outl['A'], o),
                 boss=boss_support(o, rings))
        if k in ('A', 'B', "B'", 'C', 'C1', 'D', 'F1', 'F2'):
            r['board'] = board_check(o, parts, copper)
        res[k] = r
    res['E']['board'] = res['B']['board']
    return data, feats, parts, copper, rings, res


def conflicts(res, key, parts):
    """Items that break the outline rules in option key but not in A (new) or in both (old)."""
    crt, cu = res[key]['board']
    crt0, cu0 = res['A']['board']
    new, old = [], []
    for ref, v in crt.items():
        if key == 'E' and ref in E_REMOVE:
            continue
        if v < 0:
            (old if crt0[ref] < 0 else new).append(('courtyard', ref, v, crt0[ref]))
    seen = {}
    for (v, it), (v0, _) in zip(cu, cu0):
        if v < COPPER_EDGE:
            k = (it['kind'], it['ref'], it.get('pad', ''), it['net'])
            if k not in seen or v < seen[k][0]:
                seen[k] = (v, v0, it, [it])
            else:
                seen[k][3].append(it)
    for (kind, ref, pad, net), (v, v0, it, its) in seen.items():
        if key == 'E' and ref in E_REMOVE:
            continue
        (old if v0 < COPPER_EDGE else new).append((kind, ref + (' ' + pad if pad else '') + (' ' + net if net else ''), v, v0, it, its))
    return new, old


# ----------------------------------------------------------------------------- SVG
COL = dict(board='#e3f1dc', board_line='#2f6b3a', case='#d9d9d9', case_line='#8c8c8c', column='#b5b5b5',
           part='#6b7c8c', block='#ffffff', xiao='#dde7f3', removed='#d1495b', added='#2a6fdb', sensor='#f29e4c',
           warn='#c62828', text='#1f2933', dim='#55606b')


def path_d(poly, k, ox, oy):
    return 'M' + ' L'.join('%.1f,%.1f' % (ox + k * x, oy + k * y) for x, y in poly) + ' Z'


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def column_polys(data):
    out = {}
    for c in ('TL', 'BL', 'TR', 'BR'):
        ch = max(chains(data, '0.02', c), key=len)
        cx = -0.29 if c[1] == 'L' else 54.79
        cy = -0.29 if c[0] == 'T' else 29.79
        out[c] = ch + [(cx, cy)]
    return out


def conflict_summary(new):
    """Parts that must move (inside the removed area), tracks and vias to reroute, items below the rule."""
    move, near, tracks, vias = [], [], 0, 0
    for c in new:
        kind, name, v = c[0], c[1], c[2]
        ref = name.split(' ')[0]
        if kind in ('courtyard', 'pad'):
            if v < 0 and ref not in move:
                move.append(ref)
            elif v >= 0 and kind == 'pad' and ref not in move:
                near.append('%s pad %s %.3f mm' % (ref, name.split(' ')[1], v))
        elif kind == 'track':
            tracks += len(c[5])
        elif kind == 'via':
            vias += len(c[5])
    near = [n for n in near if n.split(' ')[0] not in move]
    move.sort(key=lambda r: (r.rstrip('0123456789'), int(r[len(r.rstrip('0123456789')):] or 0)))
    return move, near, tracks, vias


def summary_text(new):
    move, near, tracks, vias = conflict_summary(new)
    out = []
    out.append('Must move: ' + (', '.join(move) if move else 'no part'))
    if tracks or vias:
        out[-1] += '; reroute %d track segment%s, %d via%s' % (tracks, 's' * (tracks != 1), vias, 's' * (vias != 1))
    if near:
        out.append('Below the 0.25 mm copper-to-edge rule: ' + ', '.join(near))
    return out


class Panel:
    def __init__(self, key, data, parts, rings, res, k, compact, pid):
        self.key, self.data, self.parts, self.rings, self.res = key, data, parts, rings, res
        self.k, self.compact, self.pid = k, compact, pid
        self.head = 34 if compact else 64
        self.ox, self.oy = (10 if compact else 24) + 3.0 * k, self.head + 3.0 * k
        self.W = int(k * 61 + (20 if compact else 34))
        self.H0 = int(self.head + k * 36.5)
        self.fs = 9.5 if compact else 12
        self.o = []

    def P(self, x, y):
        return self.ox + self.k * x, self.oy + self.k * y

    def d(self, poly):
        return path_d(poly, self.k, self.ox, self.oy)

    def text(self, x, y, s, size=None, colr=None, anchor='start', bold=False, rotate=None, px=False):
        if not px:
            x, y = self.P(x, y)
        extra = ' font-weight="700"' if bold else ''
        if rotate is not None:
            extra += ' transform="rotate(%g %.1f %.1f)"' % (rotate, x, y)
        self.o.append('<text x="%.1f" y="%.1f" font-size="%.1f" text-anchor="%s" fill="%s"%s>%s</text>'
                      % (x, y, size or self.fs, anchor, colr or COL['text'], extra, esc(s)))

    def block(self, x0, y0, x1, y1, label, fill=COL['block'], stroke=COL['part'], size=None, dash=None, bold=False):
        a, b = self.P(x0, y0)
        c, d = self.P(x1, y1)
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        self.o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" fill-opacity="0.85" stroke="%s" stroke-width="1"%s/>'
                      % (a, b, c - a, d - b, fill, stroke, da))
        if label:
            s = size or self.fs
            self.text((a + c) / 2, (b + d) / 2 + s * 0.35, label, s, anchor='middle', bold=bold, px=True)

    def hdim(self, x0, x1, y, label, off):
        a, b = self.P(x0, y)
        c, _ = self.P(x1, y)
        yy = b + off
        self.o.append('<path d="M%.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="0.8" marker-start="url(#%sarr)" marker-end="url(#%sarr)"/>'
                      % (a, yy, c, yy, COL['dim'], self.pid, self.pid))
        self.o.append('<path d="M%.1f,%.1f V%.1f M%.1f,%.1f V%.1f" stroke="%s" stroke-width="0.4" stroke-dasharray="2 2"/>'
                      % (a, b, yy, c, b, yy, COL['dim']))
        self.text((a + c) / 2, yy - 3, label, self.fs * 0.85, COL['dim'], 'middle', px=True)

    def vdim(self, y0, y1, x, label, off):
        a, b = self.P(x, y0)
        _, d = self.P(x, y1)
        xx = a + off
        self.o.append('<path d="M%.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="0.8" marker-start="url(#%sarr)" marker-end="url(#%sarr)"/>'
                      % (xx, b, xx, d, COL['dim'], self.pid, self.pid))
        self.o.append('<path d="M%.1f,%.1f H%.1f M%.1f,%.1f H%.1f" stroke="%s" stroke-width="0.4" stroke-dasharray="2 2"/>'
                      % (a, b, xx, a, d, xx, COL['dim']))
        self.text(xx - 4, (b + d) / 2, label, self.fs * 0.85, COL['dim'], 'middle', rotate=-90, px=True)

    def build(self):
        key, res, parts, o, pid, k = self.key, self.res, self.parts, self.o, self.pid, self.k
        compact, fs = self.compact, self.fs
        title, sub = next((t, s) for kk, t, s in OPTIONS if kk == key)
        poly, today_poly = res[key]['poly'], res['A']['poly']
        # defs: hatches, masks, arrows
        o.append('<defs>')
        for name, colr in (('rem', COL['removed']), ('add', COL['added'])):
            o.append('<pattern id="%s%s" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)">'
                     '<rect width="5" height="5" fill="%s" fill-opacity="0.15"/><line x1="0" y1="0" x2="0" y2="5" stroke="%s" stroke-width="1.6"/></pattern>'
                     % (pid, name, colr, colr))
        full = '<rect x="0" y="0" width="%d" height="%d" fill="white"/>' % (self.W, self.H0)
        o.append('<mask id="%smrem" maskUnits="userSpaceOnUse">%s<path d="%s" fill="black"/></mask>' % (pid, full, self.d(poly)))
        o.append('<mask id="%smadd" maskUnits="userSpaceOnUse">%s<path d="%s" fill="black"/></mask>' % (pid, full, self.d(today_poly)))
        o.append('<marker id="%sarr" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                 '<path d="M0,1 L10,5 L0,9 z" fill="%s"/></marker>' % (pid, COL['dim']))
        o.append('</defs>')
        self.text(10, 18 if compact else 24, title, 13 if compact else 18, bold=True, px=True)
        if not compact:
            self.text(10, 44, sub, 12.5, COL['dim'], px=True)
        # case wall band, USB opening, columns with lid screw holes
        x0, y0 = self.P(-2.5, -2.5)
        x1, y1 = self.P(57.0, 32.0)
        i0, j0 = self.P(-0.29, -0.29)
        i1, j1 = self.P(54.79, 29.79)
        o.append('<path d="M%.1f,%.1f H%.1f V%.1f H%.1f Z M%.1f,%.1f V%.1f H%.1f V%.1f Z" fill="%s" fill-rule="evenodd" stroke="%s" stroke-width="0.8"/>'
                 % (x0, y0, x1, y1, x0, i0, j0, j1, i1, j0, COL['case'], COL['case_line']))
        ux, uy = self.P(54.79, 14.75 - 6.5)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="white" stroke="%s" stroke-width="0.6" stroke-dasharray="3 2"/>'
                 % (ux, uy, k * 2.2, k * 13, COL['case_line']))
        if not compact:
            self.text(55.9, 14.75, 'USB-C opening', 9.5, COL['dim'], 'middle', rotate=90)
        for c, cp in column_polys(self.data).items():
            o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.8"/>' % (self.d(cp), COL['column'], COL['case_line']))
            sx, sy = self.P(1.5 if c[1] == 'L' else 53.0, 1.5 if c[0] == 'T' else 28.0)
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="white" stroke="%s" stroke-width="0.6"/>' % (sx, sy, k * 1.19, COL['case_line']))
        # board, removed and added areas, today's outline
        o.append('<path d="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (self.d(poly), COL['board'], COL['board_line']))
        if key != 'A':
            o.append('<path d="%s" fill="url(#%srem)" mask="url(#%smrem)" stroke="none"/>' % (self.d(today_poly), pid, pid))
            o.append('<path d="%s" fill="url(#%sadd)" mask="url(#%smadd)" stroke="none"/>' % (self.d(poly), pid, pid))
            o.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.8" stroke-dasharray="4 3" stroke-opacity="0.7"/>' % (self.d(today_poly), COL['text']))
        if key == 'B' and not compact:
            o.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.2" stroke-dasharray="1.5 2.5"/>' % (self.d(res["B'"]['poly']), '#1b5e20'))
            self.text(46.0, 31.3, "B' (dotted): R1 on the two tab tips, notches to y = 6.2", 9.5, '#1b5e20', 'middle')
        # bosses below the board
        for cx, cy, r in self.rings:
            bx, by = self.P(cx, cy)
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-width="0.9" stroke-dasharray="3 2"/>' % (bx, by, k * r, COL['case_line']))
        # all other courtyards, faint
        e = key == 'E'
        for ref, p in parts.items():
            if not p['courtyard'] or ref in ('U1', 'J1', 'J2', 'J3', 'J4') or (e and ref in E_REMOVE):
                continue
            o.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.5" stroke-opacity="0.55"/>' % (self.d(p['courtyard']), COL['part']))
        # XIAO module (PCB 30.22..51.18 x 5.85..23.65, fit.md) and USB-C receptacle
        self.block(30.22, 5.85, 51.18, 23.65, '', fill=COL['xiao'])
        self.block(45.35, 10.28, 52.70, 19.22, 'USB-C', size=fs * 0.85)
        self.text(37.6, 14.75, 'XIAO ESP32S3', fs, anchor='middle', bold=True)
        if not compact:
            self.text(37.6, 15.95, 'U1 at (40.7, 14.75), Wio above', 10, COL['dim'], 'middle')
        for ref in ('J2', 'J3', 'J4'):
            c = parts[ref]['courtyard']
            xs, ys = [q[0] for q in c], [q[1] for q in c]
            self.block(min(xs), min(ys), max(xs), max(ys), ref, size=fs * 0.9, bold=True)
        if not compact:
            for ref, lab, y in (('J2', 'front end', 20.3), ('J3', 'speed', 21.4), ('J4', 'debug', 25.5)):
                c = parts[ref]['courtyard']
                self.text(sum(q[0] for q in c) / 4, y, lab, 9.5, COL['dim'], 'middle')
        if e:
            for it in e_parts():
                xs, ys = [q[0] for q in it['courtyard']], [q[1] for q in it['courtyard']]
                lab = {'U5': 'U5' if compact else 'IIS3DWB', 'C9': 'C', 'C10': 'C', 'J5': 'J5'}[it['ref']]
                self.block(min(xs), min(ys), max(xs), max(ys), lab, fill=COL['sensor'], stroke='#a35a12',
                           size=fs * (0.75 if it['ref'] == 'U5' else 0.8), bold=it['ref'] in ('U5', 'J5'))
            u = self.P(14.0, 20.4)
            for net in ('SCK_IO', 'MOSI_IO', 'MISO', 'CS1_IO'):
                pad = next(pd for pd in parts['U1']['pads'] if pd['net'] == net)
                q = self.P(*pad['c'])
                o.append('<path d="M%.1f,%.1f L%.1f,%.1f" stroke="#a35a12" stroke-width="0.9" stroke-dasharray="5 3" fill="none" stroke-opacity="0.8"/>' % (u[0], u[1], q[0], q[1]))
            if not compact:
                self.text(27.3, 31.3, 'Dashed: SPI (SCK, MOSI, MISO, CS1) from U5 to XIAO D8, D10, D9, D3; series resistors R6, R7, R8 stay', 9.5, '#a35a12', 'middle')
                self.text(15.2, 8.4, 'J5 cable sensor (opt.)', 9.5, '#a35a12', 'middle')
                self.text(16.3, 22.75, 'U5 centre 6.1 mm from H2', 9.5, '#a35a12')
        else:
            self.block(7.1, 1.6, 17.0, 27.9, '', fill='none', stroke='#7a4fa3', dash='5 3')
            c = parts['J1']['courtyard']
            xs, ys = [q[0] for q in c], [q[1] for q in c]
            self.block(min(xs), min(ys), max(xs), max(ys), 'J1', size=fs * 0.85, bold=True, fill='#efe6f7', stroke='#7a4fa3')
            self.text(12.05, 26.9, 'vibration PCB' if not compact else 'vib. PCB', 9.5 if not compact else 8, '#7a4fa3', 'middle')
        # holes and test points
        for ref in ('H1', 'H2'):
            hp = parts[ref]['pads'][0]
            hx, hy = self.P(*hp['c'])
            o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="white" stroke="%s" stroke-width="1"/>' % (hx, hy, k * 1.3, COL['text']))
            if not compact:
                self.text(hx + k * 1.6, hy + 4, ref, 10, px=True)
        for ref, p in parts.items():
            if ref.startswith('TP'):
                tx, ty = self.P(*p['at'])
                o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#c9a227" stroke="#7d6510" stroke-width="0.5"/>' % (tx, ty, k * 0.42))
        # new conflicts
        if key != 'A':
            new, old = conflicts(res, key, parts)
            for c in new:
                if c[0] == 'courtyard':
                    o.append('<path d="%s" fill="%s" fill-opacity="0.25" stroke="%s" stroke-width="1.3"/>' % (self.d(parts[c[1]]['courtyard']), COL['warn'], COL['warn']))
                    continue
                for it in c[5]:
                    if it['kind'] == 'track':
                        a, b = self.P(*it['a']), self.P(*it['b'])
                        o.append('<path d="M%.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="2" stroke-linecap="round"/>' % (a[0], a[1], b[0], b[1], COL['warn']))
                    elif it['kind'] == 'via':
                        a = self.P(*it['c'])
                        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (a[0], a[1], max(2.5, k * 0.3), COL['warn']))
                    else:
                        o.append('<path d="%s" fill="%s" stroke="none"/>' % (self.d(it['poly']), COL['warn']))
        # column clearance labels
        cc = res[key]['columns']
        for c in ('TL', 'BL', 'TR', 'BR'):
            v = cc[c]
            lx, ly = 2.7 if c[1] == 'L' else 51.8, 4.2 if c[0] == 'T' else 25.6
            bad = v < COLUMN_TARGET or (c[1] == 'R' and v - PHYSICAL < COLUMN_TARGET)
            colr = COL['warn'] if bad else COL['text']
            self.text(lx, ly, 'overlap' if v < 0 else '%.2f' % v, fs * 0.95, colr, 'middle', bold=True)
            if c[1] == 'R' and v >= 0 and not compact:
                self.text(lx, ly + 12 / k, 'phys. ~%.2f' % (v - PHYSICAL), 9, colr, 'middle')
        # dimensions
        if not compact:
            xs = [p[0] for p in poly]
            self.hdim(min(xs), max(xs), 32.0, '%.1f mm' % (max(xs) - min(xs)), 8)
            self.vdim(0, WIDTH, -2.5, '29.5 mm', -6)
            if key in ('B', 'E'):
                self.hdim(0, L_NOTCH, L_NOTCH, '7.0', 14)
                self.vdim(0, L_NOTCH, L_NOTCH, '7.0', 14)
                self.vdim(0, Y_RIGHT, X_RIGHT, '6.25', -4)
                self.hdim(X_RIGHT, LENGTH, Y_RIGHT, '5.1', 12)
            if key == 'C':
                self.hdim(L_NOTCH, X_RIGHT, 0, '40.5 mm rectangle', 26)
                self.vdim(Y_RIGHT, WIDTH - Y_RIGHT, LENGTH, '17.0', 14)
            if key == 'A':
                self.vdim(7.25, 22.25, LENGTH, '15.0', 14)
            if key in ('F1', 'F2'):
                self.hdim(0, 1.5 + F_R, 0, '7.0', -14)
                self.hdim(LENGTH - 5.1, LENGTH, 0, '5.1', -14)
                self.vdim(0, 1.5 + F_R, 0, '7.0', 14)
                self.text(4.3, 8.9, 'R%.1f' % F_R, 10, COL['board_line'], 'middle', bold=True)
                self.text(4.3, 21.6, 'R%.1f' % F_R, 10, COL['board_line'], 'middle', bold=True)
            if key == 'F1':
                ty = 1.5 + math.sqrt(F_R ** 2 - (53.0 - LENGTH) ** 2)
                self.vdim(ty, WIDTH - ty, LENGTH, '%.1f' % (WIDTH - 2 * ty), 14)
                self.text(48.0, 9.0, 'R%.1f about the column axis' % F_R, 10, COL['board_line'], 'middle', bold=True)
                self.text(48.6, 21.4, 'tab tip %.0f° (not 90°)' % tip_angle_f1(), 10, COL['warn'], 'middle', bold=True)
            if key == 'F2':
                self.vdim(F2_YT, WIDTH - F2_YT, LENGTH, '%.1f' % (WIDTH - 2 * F2_YT), 14)
                self.text(48.4, 9.0, 'R%.0f inside corner' % F2_RHO, 10, COL['board_line'], 'middle', bold=True)
                self.text(48.6, 21.4, 'sharp 90° tab tips', 10, COL['board_line'], 'middle', bold=True)
        # numbers
        A, B, rem, add = res[key]['area']
        lines = ['Area %.0f mm²  (%+.0f mm², %+.1f %%)' % (B, B - A, 100 * (B - A) / A)]
        if key != 'A':
            lines[0] += ', removed %.0f, added %.0f' % (abs(rem), abs(add))
        v = min(cc[c] for c in ('TL', 'BL', 'TR', 'BR'))
        if v < 0:
            lines.append('Overlaps all four Hammond columns by up to %.1f mm (BOPLA only)' % -v)
        else:
            lines.append('Columns: left %.2f, right %.2f (phys. ~%.2f), walls %.2f mm'
                         % (min(cc['TL'], cc['BL']), min(cc['TR'], cc['BR']), min(cc['TR'], cc['BR']) - PHYSICAL, cc['walls']))
        if key != 'A':
            lines.extend(summary_text(conflicts(res, key, parts)[0]))
        else:
            lines.append('XIAO courtyard already overhangs the flanks (R7)')
        if key == 'F1':
            lines.append('Tab tips %.0f°: the R%.1f arc meets the tab end x = 52.6 before it turns horizontal' % (tip_angle_f1(), F_R))
        ty = self.H0 + (4 if compact else 10)
        wrap = 76 if compact else 118
        out_lines = []
        for ln in lines:
            while len(ln) > wrap:
                cut = ln.rfind(', ', 0, wrap) + 1 or ln.rfind(' ', 0, wrap) + 1 or wrap
                out_lines.append(ln[:cut])
                ln = '    ' + ln[cut:].lstrip()
            out_lines.append(ln)
        for i, ln in enumerate(out_lines):
            self.text(10, ty + i * (fs + 4), ln, fs, COL['board_line'] if i == 0 else COL['text'], bold=i == 0, px=True)
        self.H = ty + len(out_lines) * (fs + 4)
        return '\n'.join(o), self.W, self.H


def legend(x, y, fs=11):
    o = []
    items = [('board', 'board outline (option)'), ('removed', 'removed against today'), ('added', 'added against today'),
             ('column', 'case columns and walls at the boss seat'), ('boss', 'bosses below the board'),
             ('today', 'today\'s outline'), ('warn', 'new conflict: part, pad, track or via'), ('tp', 'test point')]
    for i, (kind, lab) in enumerate(items):
        yy = y + i * (fs + 7)
        top = yy - fs + 2
        if kind == 'board':
            o.append('<rect x="%g" y="%g" width="22" height="%g" fill="%s" stroke="%s" stroke-width="1.4"/>' % (x, top, fs, COL['board'], COL['board_line']))
        elif kind in ('removed', 'added', 'warn'):
            colr = COL[kind]
            o.append('<rect x="%g" y="%g" width="22" height="%g" fill="%s" fill-opacity="0.25" stroke="%s"/>' % (x, top, fs, colr, colr))
        elif kind == 'column':
            o.append('<rect x="%g" y="%g" width="22" height="%g" fill="%s" stroke="%s"/>' % (x, top, fs, COL['column'], COL['case_line']))
        elif kind == 'boss':
            o.append('<circle cx="%g" cy="%g" r="%g" fill="none" stroke="%s" stroke-dasharray="3 2"/>' % (x + 11, yy - fs / 2 + 2, fs / 2, COL['case_line']))
        elif kind == 'today':
            o.append('<path d="M%g,%g h22" stroke="%s" stroke-dasharray="4 3"/>' % (x, yy - fs / 2 + 2, COL['text']))
        else:
            o.append('<circle cx="%g" cy="%g" r="3.5" fill="#c9a227" stroke="#7d6510" stroke-width="0.5"/>' % (x + 11, yy - fs / 2 + 2))
        o.append('<text x="%g" y="%g" font-size="%g" fill="%s">%s</text>' % (x + 30, yy, fs, COL['text'], esc(lab)))
    return '\n'.join(o), y + len(items) * (fs + 7)


def svg_doc(body, w, h, title='', desc=''):
    head = '<title>%s</title>\n<desc>%s</desc>\n' % (esc(title), esc(desc)) if title else ''
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %.0f %.0f" width="%.0f" height="%.0f" '
            'font-family="Segoe UI, Helvetica, Arial, sans-serif">\n%s<rect width="100%%" height="100%%" fill="white"/>\n%s\n</svg>\n'
            % (w, h, w, h, head, body))


FILES = {'A': 'A-today.svg', 'B': 'B-90deg-notches.svg', 'C': 'C-rectangle-hammond.svg', 'D': 'D-rectangle-bopla.svg',
         'E': 'E-sensor-on-carrier.svg'}
DESC = {
    'A': 'Top view of the V1 carrier of 2026-12-21 in the Hammond case. Concave arcs follow the four corner columns with 0.56 mm clearance.',
    'B': 'Top view with rectangular notches around the four columns. Clearance 0.55 mm left and 0.35 mm right in the model. Two XIAO pads and one via are too close to the new edge.',
    'C': 'Top view of a rectangle from x = 7.0 to 47.5 mm with the USB tab. The connector J3 and its protection diodes lie in the removed area.',
    'D': 'Top view of a plain 52.6 x 29.5 mm rectangle. It overlaps all four case columns, so it fits only a case without columns.',
    'E': 'Top view of outline B with the IIS3DWB, its capacitors and a cable connector placed on the carrier near mounting hole H2.',
}


def write_svgs(data, parts, rings, res):
    for key, fn in FILES.items():
        body, w, h = Panel(key, data, parts, rings, res, 14, False, key).build()
        note = ['Top view, carrier coordinates in mm, case model at the boss seat (z = 0). Column numbers: clearance from',
                'the board edge to the column in the model (target 0.30 mm); "phys." subtracts 0.1 mm for the narrower',
                'physical USB-end columns. Simplified sketch, not a layout.']
        for i, n in enumerate(note):
            body += '\n<text x="10" y="%.0f" font-size="10.5" fill="%s">%s</text>' % (h + 18 + i * 14, COL['dim'], esc(n))
        leg, ly = legend(w - 290, h + 70, 10.5)
        (HERE / fn).write_text(svg_doc(body + '\n' + leg, w, ly + 4, next(t for k, t, s in OPTIONS if k == key), DESC[key]), encoding='utf8', newline='\n')
    f1, w1, h1 = Panel('F1', data, parts, rings, res, 14, False, 'F1').build()
    f2, w2, h2 = Panel('F2', data, parts, rings, res, 14, False, 'F2').build()
    body = f1 + '\n<g transform="translate(0,%d)">%s</g>' % (h1 + 20, f2)
    h = h1 + 20 + h2
    note = ['Owner request: every outline corner at most 90°. F1 keeps cutouts concentric with the columns; F2 keeps a',
            'rectangular USB tab with sharp tips. Both have no inside corners (all curves R4 or larger), so the router radius',
            'does not matter. Column numbers: model clearance in mm; "phys." subtracts 0.1 mm at the USB end.']
    for i, n in enumerate(note):
        body += '\n<text x="10" y="%.0f" font-size="10.5" fill="%s">%s</text>' % (h + 18 + i * 14, COL['dim'], esc(n))
    leg, ly = legend(max(w1, w2) - 290, h + 70, 10.5)
    (HERE / 'F-max-90deg.svg').write_text(svg_doc(body + '\n' + leg, max(w1, w2), ly + 4, 'F  Every corner at most 90 degrees: variants F1 and F2',
        'Two top views. F1: cutouts concentric with the columns, tab tips 94 degrees. F2, the chosen one: R4 inside corners, straight tab edges, sharp 90 degree tips, 0.50 mm to the right columns.'), encoding='utf8', newline='\n')
    cells = [Panel(key, data, parts, rings, res, 7.0, True, 'o' + key).build() for key in ('A', 'B', 'C', 'D', 'E', 'F1', 'F2')]
    cw = max(c[1] for c in cells)
    ch = max(c[2] for c in cells) + 14
    o = ['<text x="10" y="30" font-size="20" font-weight="700" fill="%s">V1 carrier outline options: 90° corners instead of curved corner cutouts</text>' % COL['text']]
    for i, (body, w, h) in enumerate(cells):
        o.append('<g transform="translate(%d,%d)">%s</g>' % ((i % 2) * (cw + 10), 46 + (i // 2) * ch, body))
    x, y = cw + 20, 46 + 3 * ch
    o.append('<text x="%d" y="%d" font-size="13" font-weight="700" fill="%s">Legend</text>' % (x + 10, y + 18, COL['text']))
    leg, ly = legend(x + 10, y + 40, 10.5)
    o.append(leg)
    notes = ['Numbers at the columns: board-to-column clearance in the',
             'model in mm (target 0.30). The real USB-end columns stand',
             'about 0.1 mm closer per side. Hammond 1551WH model, z = 0.',
             "Recommendation: F2 for the owner's 'max. 90°' request",
             "(else B'); D only for a board that never goes into the",
             'Hammond case.']
    for i, n in enumerate(notes):
        o.append('<text x="%d" y="%d" font-size="10.5" fill="%s">%s</text>' % (x + 10, ly + 10 + i * 15, COL['dim'], esc(n)))
    (HERE / 'options.svg').write_text(svg_doc('\n'.join(o), 2 * cw + 10, 46 + 4 * ch, 'V1 carrier outline options A to F2',
        'Seven small top views of the carrier in the case with area, column clearance and the parts that would have to move. F2 adds 17.5 mm2, moves no part and was chosen.'), encoding='utf8', newline='\n')


def report(data, feats, parts, res, rings):
    print('Case columns (Hammond 1551WH model, carrier coordinates):')
    for lv in ('0.02', '1.60', '3.20', '6.40', '9.60'):
        for c in ('TL', 'BL', 'TR', 'BR'):
            print('  z=%s %s %s' % (lv, c, describe_column(data, lv, c)))
    print('  bosses (z = -0.5):', rings)
    print()
    for key in ('A', 'B', "B'", 'C', 'C1', 'D', 'E', 'F1', 'F2'):
        r = res[key]
        A, B, rem, add = r['area']
        cc = r['columns']
        print('%-3s area %.1f mm2 (%+.1f, %+.1f %%), removed %.1f, added %.1f' % (key, B, B - A, 100 * (B - A) / A, rem, add))
        print('    columns (model): ' + ', '.join('%s %.3f' % (c, cc[c]) for c in ('TL', 'BL', 'TR', 'BR')) +
              '; right physical ~%.3f; walls %.3f' % (min(cc['TR'], cc['BR']) - PHYSICAL, cc['walls']))
        print('    boss support: ' + ', '.join('(%.2f, %.2f) %.0f %%' % (x, y, 100 * v) for (x, y), v in r['boss'].items()))
        crt, cu = r['board']
        for ref in ('H1', 'H2'):
            print('    %s hole edge to outline: %.2f' % (ref, next(v for v, it in cu if it['kind'] == 'hole' and it['ref'] == ref)))
        if key == 'A':
            print('    courtyards outside today: ' + ', '.join('%s %.2f' % (k, v) for k, v in crt.items() if v < 0))
            print('    min copper to edge today: %.2f' % min(v for v, it in cu))
            continue
        new, old = conflicts(res, key, parts)
        for c in new:
            print('    NEW %-9s %-26s x%-2d clearance %6.3f (today %5.2f)' % (c[0], c[1], len(c[5]) if len(c) > 5 else 1, max(c[2], -9.99), c[3]))
        for c in old:
            print('    old %-9s %-26s clearance %6.2f (today %5.2f)' % (c[0], c[1], c[2], c[3]))
    print()
    occ = [(r, p['courtyard']) for r, p in parts.items() if p['courtyard'] and r not in E_REMOVE]
    Bo = Outline('B', res['B']['poly'])
    for e in e_parts():
        hits = [r for r, c in occ if rect_overlap(e['courtyard'], c, 0.1)]
        hits += [x['ref'] for x in e_parts() if x['ref'] != e['ref'] and rect_overlap(e['courtyard'], x['courtyard'], 0.1)]
        edge = min(Bo.signed(p) for p in e['courtyard'])
        dh = min(math.dist(e['at'], h) for h in ((9.75, 4.75), (9.75, 24.75)))
        print('E %-4s at (%.2f, %.2f): overlaps %s, edge %.2f mm, centre to nearest hole %.2f mm' % (e['ref'], e['at'][0], e['at'][1], hits or 'none', edge, dh))
    print('E reference: U1 on today\'s daughterboard is %.2f mm from H1' % math.dist((10.4, 10.5), (9.75, 4.75)))


def main():
    data, feats, parts, copper, rings, res = analyse()
    report(data, feats, parts, res, rings)
    write_svgs(data, parts, rings, res)


if __name__ == '__main__':
    main()
