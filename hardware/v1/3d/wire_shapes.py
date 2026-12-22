"""Shapes of the cable wires inside the Rev A enclosure (needs numpy and scipy, both in FreeCAD's Python).

Every wire is relaxed as a stiff strand of fixed length between its clamped ends. The boxes in obstacles() keep it
off the board, the connectors, the XIAO, the walls and the lid. Bends and the room needed are therefore those of a
wire of that length, not a drawn guess. make_accessories.py turns the result into solids.

Usage: <FreeCAD>/bin/python.exe hardware/v1/3d/wire_shapes.py     (writes accessories/wires.json, about 20 s)
"""
import csv
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.interpolate import make_interp_spline
from scipy.optimize import minimize

HERE = Path(os.environ['PCB_V1_REPO']) / '3d' if 'PCB_V1_REPO' in os.environ else Path(__file__).resolve().parent
PROJ = Path(os.environ.get('PCB_V1_OUTPUT', HERE.parent))
sys.path.insert(0, str(HERE.parent / 'tools'))
from carrier_rev_a import BOTTOM, CABLE_ENTRIES, SLOT

AXIS_Y, AXIS_Z = 14.75, 2.90       # M8 axis on the board
# Seats of flange and washer on the left end wall. Its 1.5 degree draft leaves a 0.3 mm wedge under the flange.
WALL_OUT, WALL_IN = -2.72, -0.21
TOP = 1.6                          # carrier top side
MATED = TOP + 5.7                  # top of a mated 51021 housing
ROW = 1.375                        # contact row of the 53398 header, from the footprint origin
WIRE_M8, WIRE_CRIMP, WIRE_THIN, COAX = 1.30, 0.95, 0.80, 1.13   # outer diameters
P1_WIRES = ('red', 'black', 'yellow', 'green', None)   # 3.3 V, GND, A, B, unused
P2_WIRES = (None, 'red', None, 'black', None)          # BAT+ on 2, GND on 4
# Free wire lengths, from a sweep: longer wires press against the lid, shorter ones bend tighter.
# The M8 leads must let the board stand upright on the case rim while they are soldered.
M8_LEAD, P1_LENGTH, P2_LENGTH = 24.0, (14.4, 13.1, 11.8, 10.5), (12.0, 11.0)
UFL = (35.46, 10.02)               # XIAO U.FL centre with U1 at x = 44.212 (Seeed STEP)
# Antenna A-02 (37.4 x 17.5 mm) glued to the case floor, cable side up, turned by 180 degrees against the photo in
# fit.md: photo point (u, v) lies at (ANT_AT[0] - u, ANT_AT[1] - v). One corner is cut off beside a screw boss.
ANT_L, ANT_W, ANT_CUT, ANT_T = 37.4, 17.5, (29.6, 14.4), .3
ANT_AT = (42.0, 21.9)
ANT_Z = -3.84                      # underside; the raised floor marking ends at -3.85
ANT_TOP = ANT_Z + ANT_T
FEED, FEED_DIR = (18.3, 9.2), (.93, .37)      # end of the coax jacket on the antenna and its direction (u, v)
CABLE = 65.0                       # coax length of the Seeed A-02


def bom():
    with (PROJ / 'carrier' / 'bom.csv').open(encoding='utf8') as file:
        return {r['Reference']: (float(r['X mm']), float(r['Y mm']), float(r['Angle deg'])) for r in csv.DictReader(file)}


def place(at, u, v):
    """Footprint coordinates (u, v) of a part at (x, y, angle) in the board frame."""
    x, y, a = at
    a = math.radians(a)
    return x + u * math.cos(a) + v * math.sin(a), y - u * math.sin(a) + v * math.cos(a)


def lead_hole(at, i):
    """Centre of solder hole i of the M8 leads (footprint Leads6)."""
    return place(at, (i - 2.5) * 2.0, 0)


def contact(at, n, i):
    return place(at, (i - (n - 1) / 2) * 1.25, ROW)


def relax(strands, boxes, seg=.6):
    """Shape of elastic wires: (start, direction, end, direction, length, diameter, way points) -> node arrays.

    Minimises bending energy (sum of squared second differences) with penalties for segment length, penetration of
    the boxes and wire contact. The three nodes at each end are fixed, which clamps position and direction."""
    Q, meta, at = [], [], 0
    for a, da, b, db, length, d, via in strands:
        a, b = np.array(a, float), np.array(b, float)
        da, db = np.array(da, float) / np.linalg.norm(da), np.array(db, float) / np.linalg.norm(db)
        n = max(14, round(length / seg)) + 1
        h = length / (n - 1)
        path = np.array([a, a + da * 2 * h, *via, b - db * 2 * h, b])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        q = make_interp_spline(s, path, k=2)(np.linspace(0, s[-1], n)) if len(path) < 8 else \
            np.stack([np.interp(np.linspace(0, s[-1], n), s, path[:, k]) for k in range(3)], 1)
        for i in range(3):
            q[i], q[-1 - i] = a + da * h * i, b - db * h * i
        Q.append(q)
        meta.append((at, n, h, d / 2))
        at += n
    q0 = np.concatenate(Q)
    free = np.ones(at, bool)
    for s0, n, _, _ in meta:
        free[s0:s0 + 3] = free[s0 + n - 3:s0 + n] = False
    lo, hi = np.array([[b[0], b[2], b[4]] for b in boxes]), np.array([[b[1], b[3], b[5]] for b in boxes])
    rad = np.concatenate([np.full(n, r) for _, n, _, r in meta])
    owner = np.concatenate([np.full(n, i) for i, (_, n, _, _) in enumerate(meta)])

    def energy(x, stiff):
        q = q0.copy()
        q[free] = x.reshape(-1, 3)
        g, e = np.zeros_like(q), 0.
        for s0, n, h, r in meta:
            p, gp = q[s0:s0 + n], g[s0:s0 + n]
            c = p[:-2] - 2 * p[1:-1] + p[2:]
            w = 1 / h ** 3
            e += w * (c ** 2).sum()
            gp[:-2] += 2 * w * c; gp[1:-1] -= 4 * w * c; gp[2:] += 2 * w * c
            v = np.diff(p, axis=0)
            L = np.linalg.norm(v, axis=1, keepdims=True)
            e += 40 * ((L - h) ** 2).sum() / h
            f = 80 * (L - h) / h * v / np.maximum(L, 1e-9)
            gp[1:] += f; gp[:-1] -= f
        for l, u in zip(lo, hi):
            a, b = q - (l - rad[:, None]), (u + rad[:, None]) - q
            inside = ((a > 0) & (b > 0)).all(1) & free
            if inside.any():
                k = np.nonzero(inside)[0]
                depth = np.concatenate([a[k], b[k]], 1)
                j = depth.argmin(1)
                dm = depth.min(1)
                e += stiff * (dm ** 2).sum()
                g[k, j % 3] += 2 * stiff * dm * np.where(j < 3, 1, -1)
        if len(meta) > 1:
            v = q[:, None] - q[None]
            dist = np.linalg.norm(v, axis=2)
            gap = rad[:, None] + rad[None] + .05 - dist
            hit = (gap > 0) & (owner[:, None] < owner[None])
            i, j = np.nonzero(hit)
            if len(i):
                e += stiff * (gap[i, j] ** 2).sum()
                f = (2 * stiff * gap[i, j] / np.maximum(dist[i, j], 1e-6))[:, None] * v[i, j]
                np.add.at(g, i, -f)
                np.add.at(g, j, f)
        else:                         # a single coax touches itself where it crosses its own loop
            v = q[:, None] - q[None]
            dist = np.linalg.norm(v, axis=2)
            far = np.abs(np.arange(at)[:, None] - np.arange(at)[None]) > 6
            i, j = np.nonzero(far & (dist < 2 * rad[0] + .05) & (np.arange(at)[:, None] < np.arange(at)[None]))
            if len(i):
                gp = 2 * rad[0] + .05 - dist[i, j]
                e += stiff * (gp ** 2).sum()
                f = (2 * stiff * gp / np.maximum(dist[i, j], 1e-6))[:, None] * v[i, j]
                np.add.at(g, i, -f)
                np.add.at(g, j, f)
        return e, g[free].ravel()
    x = q0[free].ravel()
    for stiff in (.05, .5, 5, 50, 300):
        x = minimize(energy, x, args=(stiff,), jac=True, method='L-BFGS-B', options={'maxiter': 700, 'maxcor': 30}).x
    q = q0.copy()
    q[free] = x.reshape(-1, 3)
    return [q[s0:s0 + n] for s0, n, _, _ in meta]


def obstacles(at):
    """Solid boxes (x0, x1, y0, y1, z0, z1) that the wires must go around: board, headers, module, case, lid."""
    def fb(ref, u0, u1, v0, v1, z0, z1):
        (a, b), (c, d) = place(at[ref], u0, v0), place(at[ref], u1, v1)
        return min(a, c), max(a, c), min(b, d), max(b, d), z0, z1
    x, y, w, h = SLOT
    w, h = w - .9, h - .3              # rounded slot ends, and 0.15 mm of air beside the coax
    out = [(7, x - w / 2, 0, 29.5, 0, TOP), (x + w / 2, 48.3, 0, 29.5, 0, TOP),
           (7, 48.3, 0, y - h / 2, 0, TOP), (7, 48.3, y + h / 2, 29.5, 0, TOP),
           (-9, 65, -9, 40, -9, ANT_TOP),                                                   # floor and antenna
           (14.1, 15.7, 8.8, 20.4, -1.1, 0),                                                # solder joints of P4
           (7.5, 14.0, 7.7, 20.8, 1, 2.3), (19.3, 33.7, 12.0, 28.6, 1, 2.9), (17.2, 20.6, 14, 20.5, 1, 2.9),
           (7.6, 11.9, 2.6, 6.9, 1, 3.2), (7.6, 11.9, 22.6, 26.9, 1, 3.2),                  # parts, screw heads
           (33.73, 54.69, 5.86, 23.64, 1, 2.85), (37.38, 47.98, 8.45, 21.05, 2, 4.85),
           (-9, 65, -9, 40, 12.99, 20), (-9, 65, -9, 1.75, 9.8, 20), (-9, 65, 27.75, 40, 9.8, 20), (-9, 65, 29.15, 40, -9, 20),
           (13.6, 27.7, .4, 2.7, 1, 3.4), (21.0, 25.0, 10.1, 11.9, 1, 6.6), (WALL_IN - 1, 3.1, 8.9, 20.6, -4, 8.7)]
    for ref in BOTTOM:                                                                       # parts underneath
        px, py = at[ref][:2]
        out.append((px - 4, px + 4, py - 4, py + 4, -.95, 0) if ref == 'U7' else (px - 1.4, px + 1.4, py - 1.2, py + 1.2, -1.4, 0))
    for px in (9.75, 44.75):
        out += [(px - 2.45, px + 2.45, py - 2.45, py + 2.45, -4, 0) for py in (4.75, 24.75)]   # screw bosses
    for ref, half in (('P1', 5.7), ('P2', 5.7)):
        out.append(fb(ref, -half, half, -1.1, 2.6, 1, 4.5))
        out.append(fb(ref, -half + 1.7, half - 1.7, -.2, 2.6, 1, MATED - .02))
    return out


def radius(q, reach=1.0):
    """Smallest bend radius from circles through points about `reach` mm apart."""
    h = np.linalg.norm(q[1] - q[0])
    k = max(1, round(reach / h))
    a, b, c = q[:-2 * k], q[k:-k], q[2 * k:]
    la, lb, lc = (np.linalg.norm(x, axis=1) for x in (b - c, a - c, a - b))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    return float((la * lb * lc / np.maximum(4 * area, 1e-9)).min())


def strands(at):
    """Groups of wires that touch each other: {group: (names, strands, options)}."""
    out = {}
    exits = [(1.55, -.55), (-1.55, -.75), (-1.55, .95), (0, 1.75), (1.55, 1.05), (0, .15)]
    x0 = WALL_OUT + 7.4
    names, items = [], []
    for i in range(6):
        cx, cy = lead_hole(at['P4'], i)
        ey, ez = AXIS_Y + exits[i][0], AXIS_Z + exits[i][1]
        names.append(f'P4 {i + 1}')
        items.append(((x0 - 1, ey, ez), (1, 0, 0), (cx, cy, TOP + .1), (0, 0, -1), M8_LEAD, WIRE_M8,
                      [(x0 + 3.5, (ey + cy) / 2, 6.0), (cx - 2, cy, 8.5)]))
    out['P4'] = (names, items, {})
    for ref, colours, lengths in (('P1', P1_WIRES, P1_LENGTH), ('P2', P2_WIRES, P2_LENGTH)):
        hx, hz = CABLE_ENTRIES[ref]
        used = [i for i, c in enumerate(colours) if c]
        names, items = [], []
        for k, i in enumerate(used):
            cx, cy = contact(at[ref], 5, i)
            a = 2 * math.pi * k / len(used) + (math.pi / 4 if len(used) > 2 else 0)
            r = .62 if len(used) > 2 else .45
            ex, ez = hx + r * math.cos(a), hz + r * math.sin(a)
            names.append(f'{ref} {i + 1}')
            items.append(((ex, -.2, ez), (0, 1, 0), (cx, cy, MATED - .9), (0, 0, -1), lengths[k], WIRE_THIN,
                          [((ex + cx) / 2, min(cy - .5, 3.0), 9.0 + .3 * k)]))
        out[ref] = (names, items, {})
    # Coax: from the plug beside the XIAO shield in one bow over U12, through the slot and under the board to the feed.
    ux, uy = UFL
    sx, sy = SLOT[:2]
    fx, fy = ANT_AT[0] - FEED[0], ANT_AT[1] - FEED[1]
    zf = ANT_TOP + COAX / 2 + .1
    out['coax'] = (['coax'], [((ux, uy + 2.2, 4.45), (0, 1, 0), (fx, fy, zf), (FEED_DIR[0], FEED_DIR[1], 0), CABLE - 2.2, COAX,
                               [(ux - .5, uy + 8, 5.5), (ux - 4, uy + 13, 7.0), (ux - 10, uy + 14, 7.5), (sx + 3, sy + .8, 5.5),
                                (sx + .3, sy, 1.5), (sx - .6, sy, -.4), (sx - 1.0, sy - 3, zf + .3), (sx, sy - 8, zf),
                                (fx - 3, fy - 1.2, zf)])], {'seg': .8, 'ceiling': 10.8})
    return out


def solve(job):
    names, items, options = job
    boxes = obstacles(bom())
    boxes.append((-9, 65, -9, 40, options.get('ceiling', 12.7), 20))   # keep the coax loop low, the rest 0.3 mm off the lid
    shapes = relax(items, boxes, options.get('seg', .6))
    return [(n, item[5], q.round(4).tolist(), radius(q)) for n, item, q in zip(names, items, shapes)]


def main():
    result = {}
    with ProcessPoolExecutor(4) as pool:
        for group in pool.map(solve, strands(bom()).values()):
            for name, d, q, r in group:
                length = float(np.linalg.norm(np.diff(np.array(q), axis=0), axis=1).sum())
                result[name] = {'diameter': d, 'length': round(length, 2), 'bend_radius': round(r, 2), 'nodes': q}
                print(f'{name:5} D {d:.2f}  length {length:5.1f}  bend radius {r:5.2f} mm = {r / d:4.1f} x D  '
                      f'top z {max(p[2] for p in q) + d / 2:5.2f}')
    (HERE / 'accessories').mkdir(exist_ok=True)
    (HERE / 'accessories' / 'wires.json').write_text(json.dumps(result), encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
