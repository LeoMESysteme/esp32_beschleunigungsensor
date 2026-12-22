"""Geometric fit of the Seeed 2.4 GHz FPC antenna A-02 and its 1.13 mm cable in the Hammond 1551WH case model.

Run with FreeCAD's console:  freecadcmd antenna_fit.py   (FreeCAD 26.3)
Reads the case STEP parts (hardware/v1/3d/enclosure), the Seeed XIAO ESP32S3 STEP and placement.json (written by
layout_study.py, variant A). Writes antenna.json next to this script. Changes no other file.

Model frame: FreeCAD x = carrier x, FreeCAD y = -carrier y, z = carrier z (boss seat 0, carrier top 1.6).
The radiator is a 37.4 x 17.5 x 0.3 mm plate; the cable a chain of 1.13 mm cylinders along a path with straight
pieces and arcs of the minimum bend radius (layout_study.cable_routes).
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
except NameError:  # freecadcmd may run the file without __file__
    HERE = Path(r'C:\Users\PaulBrand\Desktop\esp32-s3_stevalmki_project\hardware\v1\verification\layout-study-esp32s3')
sys.path.insert(0, str(HERE))
import layout_study as ls  # noqa: E402  (standard library only)

V1 = HERE.parents[1]
ENC = V1 / '3d' / 'enclosure'


def V(x, y, z):
    return App.Vector(x, -y, z)


def boxc(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y1, z0))


def cyl_z(c, r, z0, z1):
    return Part.makeCylinder(r, z1 - z0, V(c[0], c[1], z0))


def load():
    case = Part.read(str(ENC / 'case_bottom.step')).Solids[0]
    lid = Part.read(str(ENC / 'case_lid.step')).Solids[0]
    gs = Part.read(str(ENC / 'case_gasket_screws.step'))
    xiao = Part.read(str(V1 / '3d' / 'XIAO-ESP32S3.step'))
    # STEP (x, y, z) -> model (x + 38.896, -z - 20.862, y + 1.85): footprint at (40.70, 14.75), USB-C towards +x,
    # PCB underside on the carrier top (offset and rotation of assign_models.py).
    m = App.Matrix(1, 0, 0, 38.896 + ls.XIAO_DX, 0, 0, -1, -20.862, 0, 1, 0, 1.85, 0, 0, 0, 1)
    xiao = xiao.transformGeometry(m)
    return case, lid, gs, xiao


def board_solid():
    pts = [V(x, y, 0) for x, y in ls.F2] + [V(*ls.F2[0], 0)]
    return Part.Face(Part.makePolygon(pts)).extrude(App.Vector(0, 0, ls.BOARD_T))


def slice_points(shape, z, step=0.1):
    out = []
    for w in shape.slice(App.Vector(0, 0, 1), z):
        pts = []
        for e in w.Edges:
            for p in e.discretize(max(2, int(e.Length / step))):
                pts.append((round(p.x, 3), round(-p.y, 3)))
        out.append(pts)
    return out


def rect_margin(rect, pts):
    """Smallest distance from obstacle points (N x 2 array) to the rectangle; negative if a point lies inside."""
    x0, x1, y0, y1 = rect
    x, y = pts[:, 0], pts[:, 1]
    dx = np.maximum(np.maximum(x0 - x, x - x1), 0)
    dy = np.maximum(np.maximum(y0 - y, y - y1), 0)
    outside = np.hypot(dx, dy)
    inside = -np.minimum(np.minimum(x - x0, x1 - x), np.minimum(y - y0, y1 - y))
    ins = (dx == 0) & (dy == 0)
    return float(np.min(np.where(ins, inside, outside)))


def obb_margin(cx, cy, ang, L, W, pts):
    ca, sa = math.cos(ang), math.sin(ang)
    u = (pts[:, 0] - cx) * ca + (pts[:, 1] - cy) * sa
    v = -(pts[:, 0] - cx) * sa + (pts[:, 1] - cy) * ca
    du, dv = np.abs(u) - L / 2, np.abs(v) - W / 2
    out = np.hypot(np.maximum(du, 0), np.maximum(dv, 0))
    ins = (du <= 0) & (dv <= 0)
    return float(np.min(np.where(ins, np.maximum(du, dv), out)))


def min_dist(a, shapes):
    return min(a.distToShape(s)[0] for s in shapes)


def cable_shapes(pts, r):
    out = []
    for a, b in zip(pts, pts[1:]):
        va, vb = V(*a), V(*b)
        d = vb - va
        if d.Length < 1e-6:
            continue
        out.append(Part.makeCylinder(r, d.Length, va, d))
    return out


def main():
    case, lid, gs, xiao = load()
    board = board_solid()
    pl = json.loads((HERE / 'placement.json').read_text(encoding='utf8'))['A']
    xs = xiao.Solids
    shield = next(s for s in xs if abs(s.BoundBox.XLength - 10.6) < 0.05)
    xpcb = max(xs, key=lambda s: s.Volume)
    usb = [s for s in xs if s.BoundBox.XMax > 50.5 + ls.XIAO_DX and s.BoundBox.ZLength > 3.0]
    blocks = {b[0]: b for b in pl['blocks']}
    hdrs = [boxc(b[3], b[4], b[5], b[6], 1.6, 1.6 + b[7]) for b in pl['blocks'] if b[2] == 'conn']
    u5b = blocks['U5']
    u5 = boxc(u5b[3] + 0.55, u5b[4] - 0.55, u5b[5] + 0.05, u5b[6] - 0.05, 1.6, 2.43)
    ufl = ls.XIAO_UFL
    plug = boxc(ufl[0] - 1.3, ufl[0] + 1.3, ufl[1] - 1.0, ufl[1] + 1.0, 2.85, 5.35)
    res = dict(bend_r=ls.BEND_R, candidates=[])

    # ------------------------------------------------------------------ lid: free area at the radiator height
    z1 = 13.3 - 0.01
    z0 = z1 - ls.ANT_T
    zm = (z0 + z1) / 2
    lidpts = slice_points(lid, zm) + slice_points(lid, z0 + 0.02)
    screwpts = [p for s in gs.Solids for p in sum(slice_points(s, zm), [])]
    obst0 = [p for p in [q for w in lidpts for q in w] + screwpts if -1 < p[0] < 56 and -1 < p[1] < 31]
    obst0 = np.array(obst0)
    print('lid obstacle points', len(obst0))

    def spacer_pts(r):
        return [(c[0] + r * math.cos(t / 36 * math.pi), c[1] + r * math.sin(t / 36 * math.pi))
                for c in (ls.RB1, ls.RB2) for t in range(72)] if r > 0 else []

    def search(r, need):
        sp = spacer_pts(r)
        obst = np.vstack([obst0, np.array(sp)]) if sp else obst0
        found, bestm = [], (-1e9, None)
        x = 0.0
        while x <= 18.0:
            y = 4.0
            while y <= 9.0:
                rect = (x, x + ls.ANT_L, y, y + ls.ANT_W)
                m = rect_margin(rect, obst)
                if m > bestm[0]:
                    bestm = (m, rect)
                if m >= need:
                    ov = max(0, min(rect[1], ls.XIAO_SHIELD[1]) - max(rect[0], ls.XIAO_SHIELD[0])) * \
                        max(0, min(rect[3], ls.XIAO_SHIELD[3]) - max(rect[2], ls.XIAO_SHIELD[2]))
                    found.append((ov, -m, rect))
                y += 0.2
            x += 0.2
        return obst, found, bestm
    # press spacer at the right bosses (decision D2): the radiator window depends on its diameter
    sweep = []
    for r in (2.5, 2.0, 1.75, 1.5, 1.25, 1.0, 0.0):
        _, found, bestm = search(r, 0.2)
        sweep.append(dict(spacer_d=2 * r, best_margin=round(bestm[0], 2), best_rect=[round(v, 2) for v in bestm[1]],
                          positions=len(found)))
        print('spacer d %.1f: best margin %.2f at %s, %d positions >= 0.2 mm' % (2 * r, bestm[0], bestm[1], len(found)))
    res['spacer_sweep'] = sweep
    # The spacer presses the carrier at the right bosses (44.75, 4.75 / 24.75). The XIAO PCB edge is at y 5.86, so a
    # spacer centred on the boss may be at most 2.2 mm in diameter: design value 2.0 mm (pin or foam pad).
    design_r = 1.0
    obst, cands, _ = search(design_r, 0.2)
    res['design_spacer_d'] = 2 * design_r
    print('lid: %d feasible radiator positions (margin >= 0.3 mm)' % len(cands))
    routes_ok = []
    for ov, negm, rect in sorted(cands, key=lambda c: c[1])[:400]:
        for exit_dir in ((-1, 0), (0, 1)):
            for rt in ls.cable_routes(rect, ufl, exit_dir, z0 - ls.CABLE_D / 2):
                if rt['length'] > ls.CABLE_LEN_MIN:
                    continue
                top = [(p[0], p[1]) for p in rt['pts'] if p[2] > 11.5]
                mtop = min(float(np.min(np.hypot(obst[:, 0] - px, obst[:, 1] - py))) for px, py in top[::2]) if top else 9
                if mtop < ls.CABLE_D / 2 + 0.2:
                    continue
                routes_ok.append((ov, rt['length'], negm, rect, exit_dir, rt))
                break
        if len(routes_ok) > 60:
            break
    routes_ok.sort(key=lambda r: (round(r[2], 1), r[1]))   # largest margin to the lid first, then shortest cable
    chosen = None
    for ov, L, negm, rect, exit_dir, rt in routes_ok[:25]:
        cab = cable_shapes(rt['pts'][1:-1], ls.CABLE_D / 2)
        spacers = [cyl_z(c, design_r, 1.6, 13.3) for c in (ls.RB1, ls.RB2)] if design_r > 0 else []
        obs3d = [case, lid, board, xpcb, shield] + usb + spacers + hdrs + [s for s in gs.Solids]
        comp = Part.makeCompound(cab)
        # ignore the first and last 1.5 mm (plug body and radiator contact)
        dmin = min_dist(comp, obs3d)
        if dmin >= 0.1:
            chosen = (ov, L, -negm, rect, exit_dir, rt, dmin)
            break
        print('route rejected, 3D clearance %.2f' % dmin)
    assert chosen, 'no collision-free lid route found'
    ov, L, margin, rect, exit_dir, rt, dmin = chosen
    plate = boxc(rect[0], rect[1], rect[2], rect[3], z0, z1)
    dist = dict(
        radiator_to_case_parts=round(min_dist(plate, [case, gs]), 2),
        radiator_to_lid_obstacles_2d=round(margin, 2),
        radiator_to_carrier_top=round(min_dist(plate, [board]), 2),
        radiator_to_xiao_pcb=round(min_dist(plate, [xpcb]), 2),
        radiator_to_shield=round(min_dist(plate, [shield]), 2),
        radiator_to_usb_c=round(min_dist(plate, usb), 2),
        radiator_to_iis3dwb=round(min_dist(plate, [u5]), 2),
        radiator_to_picoblade_plugs=round(min_dist(plate, hdrs), 2),
        radiator_to_spacers=round(min_dist(plate, spacers), 2) if spacers else None,
        shield_overlap_mm2=round(ov, 1),
        cable_min_clearance_3d=round(dmin, 2),
        cable_length_needed=round(L, 1), cable_length_min=ls.CABLE_LEN_MIN,
        cable_slack=round(ls.CABLE_LEN_MIN - L, 1))
    # the same route with R = 7 mm (Samtec 6.8 mm) for a conservative cable
    r7 = ls.cable_routes(rect, ufl, exit_dir, z0 - ls.CABLE_D / 2, R=7.0)
    dist['length_with_R7'] = round(min(r['length'] for r in r7), 1)
    res['lid'] = dict(rect=rect, z0=round(z0, 2), z1=round(z1, 2), exit=exit_dir, distances=dist,
                      route=dict(pts=[[round(c, 3) for c in p] for p in rt['pts']], feed=rt['feed'], length=round(L, 1),
                                 s_run=round(rt['s_run'], 2), s_angle=round(rt['s_angle'], 1), segs=rt['segs']),
                      free_polys=[], obstacle_polys=[])
    # drawing aids: lid slice at the radiator height (outer and inner wires)
    for w in lid.slice(App.Vector(0, 0, 1), zm):
        poly = [(round(p.x, 2), round(-p.y, 2)) for p in w.discretize(400)]
        bb = w.BoundBox
        (res['lid']['free_polys'] if bb.XLength < 57 else res['lid']['obstacle_polys']).append(poly)
    for s in gs.Solids:
        for w in s.slice(App.Vector(0, 0, 1), zm):
            res['lid']['obstacle_polys'].append([(round(p.x, 2), round(-p.y, 2)) for p in w.discretize(80)])
    res['candidates'].append(dict(
        name='Lid inside, above the board', fits=True,
        short='radiator %.1f-%.1f x %.1f-%.1f; %.1f mm to the shield, %.1f to the carrier, %.1f to the IIS3DWB; cable %.0f of %.0f mm'
              % (rect[0], rect[1], rect[2], rect[3], dist['radiator_to_shield'], dist['radiator_to_carrier_top'],
                 dist['radiator_to_iis3dwb'], L, ls.CABLE_LEN_MIN)))
    print('lid:', json.dumps(dist))

    # ------------------------------------------------------------------ floor below the board (z -4.0)
    fz0, fz1 = -4.0 + 0.01, -4.0 + 0.01 + ls.ANT_T
    floorpts = np.array([p for w in slice_points(case, (fz0 + fz1) / 2) for p in w if -1 < p[0] < 56 and -1 < p[1] < 31])
    print('floor obstacle points', len(floorpts))
    bestf = (-1e9, None)
    for ang_d in range(0, 180, 3):
        a = math.radians(ang_d)
        cx = 15.0
        while cx <= 40.0:
            cy = 10.0
            while cy <= 19.5:
                m = obb_margin(cx, cy, a, ls.ANT_L, ls.ANT_W, floorpts)
                if m > bestf[0]:
                    bestf = (m, (cx, cy, ang_d))
                cy += 0.5
            cx += 0.5
    # largest scaled copy of the radiator that fits on the floor
    scale = 1.0
    while scale > 0.5:
        ok = False
        for ang_d in range(0, 180, 5):
            for cx in [15 + 1.0 * i for i in range(26)]:
                for cy in [11 + 0.5 * i for i in range(14)]:
                    if obb_margin(cx, cy, math.radians(ang_d), ls.ANT_L * scale, ls.ANT_W * scale, floorpts) >= 0.3:
                        ok = True
                        break
                if ok:
                    break
            if ok:
                break
        if ok:
            break
        scale -= 0.02
    res['floor'] = dict(best_margin=round(bestf[0], 2), at=bestf[1], fits_scale=round(scale, 2),
                        fits_size=(round(ls.ANT_L * scale, 1), round(ls.ANT_W * scale, 1)))
    res['candidates'].append(dict(
        name='Floor below the board', fits=bestf[0] >= 0,
        short='best position still overlaps a boss by %.2f mm; only a radiator up to %.1f x %.1f mm fits; 4.0 mm under the carrier copper'
              % (-bestf[0], ls.ANT_L * scale, ls.ANT_W * scale) if bestf[0] < 0 else 'fits with %.2f mm' % bestf[0]))
    print('floor:', res['floor'])

    # ------------------------------------------------------------------ walls
    walls = []
    # long wall y = 29.5 side, plate standing, long side along x, between the columns, just above the carrier
    for name, pl_ in (
            ('Long side wall, above the board (y = 29.5 side)', boxc(8.5, 8.5 + ls.ANT_L, 29.79 - 0.31, 29.79 - 0.01, 1.7, 1.7 + ls.ANT_W)),
            ('Long side wall, full height from the floor', boxc(8.5, 8.5 + ls.ANT_L, 29.79 - 0.31, 29.79 - 0.01, -3.99, -3.99 + ls.ANT_W)),
            ('End wall opposite USB-C (x = 0)', boxc(-0.29 + 0.01, -0.29 + 0.31, 14.75 - ls.ANT_W / 2, 14.75 + ls.ANT_W / 2, -3.99, -3.99 + ls.ANT_L)),
            ('End wall opposite USB-C, lying (long side across)', boxc(-0.29 + 0.01, -0.29 + 0.31, 14.75 - ls.ANT_L / 2, 14.75 + ls.ANT_L / 2, 1.7, 1.7 + ls.ANT_W))):
        hits = {}
        for oname, o in (('case', case), ('lid', lid), ('board', board), ('screws', gs)):
            v = pl_.common(o).Volume
            if v > 1e-3:
                hits[oname] = round(v, 1)
        walls.append(dict(name=name, overlap_mm3=hits))
        res['candidates'].append(dict(name=name, fits=not hits,
                                      short='collides: ' + ', '.join('%s %.0f mm³' % kv for kv in hits.items()) if hits else 'fits'))
    # available heights for reference
    res['walls'] = dict(results=walls, height_above_board=round(9.78 - 1.6, 2), height_below_board=4.0,
                        cavity_height_floor_to_lid=round(13.3 + 4.0, 2), end_wall_width_between_columns=15.66,
                        side_gap_board_wall=0.29)
    print('walls:', json.dumps(walls))
    (HERE / 'antenna.json').write_text(json.dumps(res, indent=1), encoding='utf8', newline='\n')
    print('wrote antenna.json')


if not getattr(App, '_antenna_fit_ran', False):  # freecadcmd may execute the file twice
    App._antenna_fit_ran = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED')
