"""Systematic fit of the supplied Seeed 2.4 GHz FPC antenna A-02 (37.4 x 17.5 mm) in the 1551WHFL case.

Run with FreeCAD's console:  freecadcmd antenna_a02_fit.py   (FreeCAD 26.3)

Mounting as decided on 2026-12-21: the lid (with flanges) is bolted to the machine, the floor faces outward. The
machine surface is taken at the lid's outer face, z = 15.8 (carrier frame). The XIAO sits with its PCB end 0.1 mm
from the inner end wall (physical test). The IIS3DWB is no longer on the carrier.

Checked:
1. flat radiator in horizontal planes (on the floor, on spacers between floor and carrier, on the carrier underside,
   at mid height above the parts, under the lid) at every angle 0..179.5 degrees (0.5 degree steps) and every
   position (0.25 mm grid), against the case and lid sections at that height;
2. bent and folded radiators (FPC bent with an inner radius >= 1 mm, see BEND_RS) placed against the case solids in
   3D: channel on the floor between the boss rows, U across the floor up both long walls, L on a long wall with a
   flap under the lid lip, a flat plate leaning on a long wall, L on the end wall opposite the USB with a flap over
   the carrier.
For each 3D candidate it reports the smallest distance to the case, lid, gasket and screws (must be >= 0), how far the
carrier edge must be cut back, the distance to the XIAO and to the carrier copper (board volume) and the distance to
the machine plane. Writes antenna_a02.json. Changes no other file. Model frame: FreeCAD y = -carrier y.
"""
import json
import math
import sys
from pathlib import Path

import FreeCAD as App
import numpy as np
import Part

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path(r'C:\Users\PaulBrand\Desktop\esp32-s3_stevalmki_project\hardware\v1\verification\layout-study-esp32s3')
sys.path.insert(0, str(HERE))
import layout_study as ls  # noqa: E402

V1 = HERE.parents[1]
ENC = V1 / '3d' / 'enclosure'
L, W, T = 37.4, 17.5, 0.3          # radiator, thickness with adhesive (assumption; not in the datasheet)
DX = 3.512                          # XIAO PCB end 0.1 mm from the inner end wall
MACHINE_Z = 15.8                    # lid outer face = machine side
FLOOR_TOP, FLOOR_OUT = -4.0, -6.2


def V(x, y, z):
    return App.Vector(x, -y, z)


def boxc(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y1, z0))


def section_pts(shape, z, step=0.08):
    sec = shape.section(Part.makePlane(80, 60, App.Vector(-10, -45, z)))
    pts = []
    for e in sec.Edges:
        pts += [(p.x, -p.y) for p in e.discretize(max(2, int(e.Length / step)))]
    return pts


def obb_margin_grid(pts, L, W, angles, cxs, cys):
    """Best margin of an L x W rectangle against obstacle points over all angles and centres; returns
    (margin, cx, cy, angle_deg). Margin < 0 means overlap depth."""
    P = np.asarray(pts)
    best = (-1e9, None, None, None)
    CX, CY = np.meshgrid(cxs, cys, indexing='ij')
    C = np.stack([CX.ravel(), CY.ravel()], 1)
    for a in angles:
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        dxs = P[None, :, 0] - C[:, None, 0]
        dys = P[None, :, 1] - C[:, None, 1]
        u = dxs * ca + dys * sa
        v = -dxs * sa + dys * ca
        du, dv = np.abs(u) - L / 2, np.abs(v) - W / 2
        out = np.hypot(np.maximum(du, 0), np.maximum(dv, 0))
        ins = (du <= 0) & (dv <= 0)
        m = np.where(ins, np.maximum(du, dv), out).min(1)
        i = int(np.argmax(m))
        if m[i] > best[0]:
            best = (float(m[i]), float(C[i, 0]), float(C[i, 1]), a)
    return best


def profile_solid(mid, length, axis, origin):
    """Thin plate of thickness T along a 2D mid-line [(u, w)], extruded by `length`.
    axis 'x': u = carrier y, w = z, extruded along +x from origin x. axis 'y': u = carrier x, w = z, extruded along
    +carrier y from origin y."""
    n = len(mid)
    left, right = [], []
    for i in range(n):
        a = mid[max(i - 1, 0)]
        b = mid[min(i + 1, n - 1)]
        du, dw = b[0] - a[0], b[1] - a[1]
        d = math.hypot(du, dw)
        nu, nw = -dw / d, du / d
        left.append((mid[i][0] + nu * T / 2, mid[i][1] + nw * T / 2))
        right.append((mid[i][0] - nu * T / 2, mid[i][1] - nw * T / 2))
    poly = left + right[::-1] + [left[0]]
    if axis == 'x':
        pts = [V(origin, u, w) for u, w in poly]
        vec = App.Vector(length, 0, 0)
    else:
        pts = [V(u, origin, w) for u, w in poly]
        vec = App.Vector(0, -length, 0)
    return Part.Face(Part.makePolygon(pts)).extrude(vec)


def arc_pts(c, r, a0, a1, n=12):
    return [(c[0] + r * math.cos(a0 + (a1 - a0) * i / n), c[1] + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def polyline_len(p):
    return sum(math.dist(a, b) for a, b in zip(p, p[1:]))


def trim(mid, total):
    """Cut a mid-line to the given length."""
    out, s = [mid[0]], 0.0
    for a, b in zip(mid, mid[1:]):
        d = math.dist(a, b)
        if s + d >= total:
            f = (total - s) / d
            out.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
            return out
        out.append(b)
        s += d
    return out


def main():
    case = Part.read(str(ENC / 'case_bottom.step')).Solids[0]
    lid = Part.read(str(ENC / 'case_lid.step')).Solids[0]
    gs = Part.read(str(ENC / 'case_gasket_screws.step'))
    xiao = Part.read(str(V1 / '3d' / 'XIAO-ESP32S3.step')).transformGeometry(
        App.Matrix(1, 0, 0, 38.896 + DX, 0, 0, -1, -20.862, 0, 1, 0, 1.85, 0, 0, 0, 1))
    board = Part.Face(Part.makePolygon([V(x, y, 0) for x, y in ls.F2W] + [V(*ls.F2W[0], 0)])).extrude(App.Vector(0, 0, 1.6))
    hard = dict(case=case, lid=lid, gasket_screws=gs)
    res = dict(radiator=[L, W, T], xiao_dx=DX, machine_z=MACHINE_Z, flat={}, bent=[])

    # ------------------------------------------------------------- 1. flat, horizontal planes, all angles
    planes = [('floor (outer side), lying on the floor', FLOOR_TOP + 0.01 + T / 2, False),
              ('on spacers between floor and carrier', -2.0, False),
              ('stuck to the carrier underside', -0.01 - T / 2, False),
              ('mid height on spacers above the parts', 8.45, True),
              ('under the lid (old position)', 13.3 - 0.01 - T / 2, True)]
    for name, z, above in planes:
        pts = section_pts(case, z) + section_pts(lid, z) + sum((section_pts(s, z) for s in gs.Solids), [])
        pts = [p for p in pts if -1.0 < p[0] < 56.0 and -1.0 < p[1] < 31.0]
        if above:  # parts on the carrier taller than the plane: XIAO only (others are placed freely)
            pts += section_pts(xiao, z)
        pts = np.unique(np.round(np.asarray(pts), 1), axis=0)
        sparse = pts[::4]
        coarse = obb_margin_grid(sparse, L, W, [a * 2.0 for a in range(90)], np.arange(14, 42, 1.0), np.arange(9, 21, 1.0))
        a0, cx0, cy0 = coarse[3], coarse[1], coarse[2]
        fine = obb_margin_grid(pts, L, W, [a0 + d * 0.5 for d in range(-6, 7)], np.arange(cx0 - 1.5, cx0 + 1.51, 0.25),
                               np.arange(cy0 - 1.5, cy0 + 1.51, 0.25))
        print(name, 'points', len(pts), 'coarse', coarse, 'fine', fine)
        best = fine  # coarse uses every 4th point only and just seeds the fine search
        # does any position fit if the radiator were smaller? (scale search, axis-aligned and diagonal)
        res['flat'][name] = dict(z=round(z, 2), best_margin=round(best[0], 2), centre=[round(best[1], 2), round(best[2], 2)],
                                 angle=best[3], machine_dist=round(MACHINE_Z - z - T / 2, 2),
                                 floor_out_dist=round(z - T / 2 - FLOOR_OUT, 2), fits=best[0] >= 0)
        print('flat', name, res['flat'][name])

    # ------------------------------------------------------------- 2. bent and folded radiators in 3D
    def check(name, solid, note, board_cut=None):
        d = {k: round(solid.distToShape(v)[0], 3) for k, v in hard.items()}
        ov = {k: round(solid.common(v).Volume, 3) for k, v in hard.items() if d[k] < 1e-6}
        b = board if board_cut is None else board.cut(board_cut)
        db = solid.distToShape(b)[0]
        bov = solid.common(b).Volume if db < 1e-6 else 0.0
        dx_ = solid.distToShape(xiao)[0]
        bb = solid.BoundBox
        row = dict(name=name, note=note, dist=d, overlap_mm3=ov, fits=all(v >= 0.0 for v in d.values()) and not ov,
                   board_dist=round(db, 2), board_overlap=round(bov, 3), board_cut=board_cut is not None,
                   xiao_dist=round(dx_, 2), z_range=[round(bb.ZMin, 2), round(bb.ZMax, 2)],
                   machine_dist_min=round(MACHINE_Z - bb.ZMax, 2), area_check=round(solid.Volume / T, 1))
        res['bent'].append(row)
        print(json.dumps(row))
        return row

    for R in (1.0, 3.0):
        Rm = R + T / 2
        # 2a. channel on the floor between the boss rows (y 7.14..22.36), long axis along x, edges bent up
        th = math.radians(88)
        s = W - 2 * Rm * th
        yc = 14.75
        zb = FLOOR_TOP + 0.02 + T / 2
        # left arc from angle (pi + (pi/2 - th)) to 3pi/2, straight, right arc 3pi/2 to (2pi - (pi/2 - th))
        left = arc_pts((yc - s / 2, zb + Rm), Rm, math.pi + (math.pi / 2 - th), 1.5 * math.pi)
        right = arc_pts((yc + s / 2, zb + Rm), Rm, 1.5 * math.pi, 2 * math.pi - (math.pi / 2 - th))
        mid = left + right
        if s < 0:
            continue
        width = mid[-1][0] - mid[0][0] + T
        for x0 in (0.4, 6.0, 12.0, 16.0):
            check('floor channel R%.0f x0 %.1f' % (R, x0), profile_solid(mid, L, 'x', x0),
                  'edges bent up 88 deg with inner R %.1f; plan width %.2f, height %.2f' % (R, width, max(p[1] for p in mid) - zb + T / 2))
        # 2b. U across the floor between the boss columns (17.5 along x at x 12.5..30.0), up both long walls
        y0, y1 = -0.29 + 0.03 + T / 2, 29.79 - 0.03 - T / 2
        mid = [(y0, 2.0)] + arc_pts((y0 + Rm, zb + Rm), Rm, math.pi, 1.5 * math.pi) + \
              arc_pts((y1 - Rm, zb + Rm), Rm, 1.5 * math.pi, 2 * math.pi) + [(y1, 2.0)]
        flat_len = polyline_len(mid[1:-1])
        up = (L - flat_len) / 2
        mid[0] = (y0, mid[1][1] + up)
        mid[-1] = (y1, mid[-2][1] + up)
        check('U across the floor R%.0f' % R, profile_solid(mid, W, 'x', 12.5),
              'radiator across the floor, %.2f mm up each long wall to z %.2f' % (up, mid[0][1]))
        check('U across the floor R%.0f, carrier edges cut back 0.6 mm' % R, profile_solid(mid, W, 'x', 12.5), 'same',
              board_cut=boxc(12.0, 30.5, -1, 0.6, -1, 3).fuse(boxc(12.0, 30.5, 28.9, 31, -1, 3)))
        # 2c. L on the long wall y = 29.79 with a flap under the lid lip
        yw = 29.79 - 0.03 - T / 2
        zf = 9.8 - 0.1 - T / 2
        zb2 = FLOOR_TOP + 0.6
        mid = [(yw, zb2)] + arc_pts((yw - Rm, zf - Rm), Rm, 0.0, 0.5 * math.pi)
        rest = W - polyline_len(mid)
        mid.append((mid[-1][0] - rest, zf))
        for x0 in (6.6, 8.5):
            check('long wall L, flap under the lid lip, R%.0f, x0 %.1f' % (R, x0), profile_solid(mid, L, 'x', x0),
                  'vertical %.2f mm from z %.2f, flap %.2f mm inward at z %.2f' % (zf - Rm - zb2, zb2, rest, zf),
                  board_cut=boxc(x0 - 0.5, x0 + L + 0.5, 28.9, 31, -1, 3))
        # 2e. L on the end wall opposite the USB (x = -0.29): standing part across y, flap over the carrier along +x
        xw = 0.6 + T / 2
        mid = [(xw, FLOOR_TOP + 0.6)] + arc_pts((xw + Rm, zf - Rm), Rm, math.pi, 0.5 * math.pi)
        rest = L - polyline_len(mid)
        mid.append((mid[-1][0] + rest, zf))
        check('end wall L (x = 0), flap over the carrier, R%.0f' % R, profile_solid(mid, W, 'y', 14.75 - W / 2),
              'standing 0.9 mm off the end wall, flap %.1f mm along x at z %.2f' % (rest, zf),
              board_cut=boxc(-1, 1.6, -1, 31, -1, 3))
    # 2d. flat plate leaning on the long wall, from the floor to the lid underside
    for lean_top in (13.2, 9.7):
        zb2 = FLOOR_TOP + 0.6
        h = lean_top - zb2
        if h >= W:
            continue
        d = math.sqrt(W * W - h * h)
        yb = 29.79 - 0.03 - T / 2
        mid = [(yb, zb2), (yb - d, lean_top)]
        check('plate leaning on the long wall, top at z %.1f' % lean_top, profile_solid(mid, L, 'x', 7.0),
              'bottom edge at the wall, top edge %.2f mm in from the wall' % d,
              board_cut=boxc(6.5, 44.9, 27.0, 31, -1, 3))
    (HERE / 'antenna_a02.json').write_text(json.dumps(res, indent=1), encoding='utf8', newline='\n')
    print('wrote antenna_a02.json')


if not getattr(App, '_a02_ran', False):
    App._a02_ran = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED')
