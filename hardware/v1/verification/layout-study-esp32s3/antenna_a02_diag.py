"""Diagnose the A-02 bent-candidate overlaps found by antenna_a02_fit.py and redo the low flat planes with all
obstacle points (the coarse grid of antenna_a02_fit.py seeds from every 4th point and misfired there).
Run: freecadcmd antenna_a02_diag.py  ->  antenna_a02_diag.json"""
import math, json, sys
import FreeCAD as App
App._a02_ran = True
from pathlib import Path
HERE = Path(r'C:/Users/PaulBrand/Desktop/esp32-s3_stevalmki_project/hardware/v1/verification/layout-study-esp32s3')
SRC = str(HERE / 'antenna_a02_fit.py')
g = {'__file__': SRC, '__name__': 'a02'}
exec(open(SRC, encoding='utf8').read(), g)
Part, np = g['Part'], g['np']
V, boxc, section_pts, grid, prof, arc_pts, plen = g['V'], g['boxc'], g['section_pts'], g['obb_margin_grid'], g['profile_solid'], g['arc_pts'], g['polyline_len']
L, W, T, ENC, FLOOR_TOP = g['L'], g['W'], g['T'], g['ENC'], g['FLOOR_TOP']
case = Part.read(str(ENC / 'case_bottom.step')).Solids[0]
lid = Part.read(str(ENC / 'case_lid.step')).Solids[0]
gs = Part.read(str(ENC / 'case_gasket_screws.step'))
hard = dict(case=case, lid=lid, gs=gs)
out = {}

def bbox(s):
    b = s.BoundBox
    return [round(b.XMin, 2), round(b.XMax, 2), round(-b.YMax, 2), round(-b.YMin, 2), round(b.ZMin, 2), round(b.ZMax, 2)]

def diag(name, solid):
    r = {}
    for k, v in hard.items():
        d = solid.distToShape(v)[0]
        if d < 1e-6:
            c = solid.common(v)
            r[k] = dict(vol=round(c.Volume, 3), bbox=bbox(c) if c.Volume > 1e-6 else None, n_solids=len(c.Solids))
        else:
            r[k] = dict(dist=round(d, 3))
    out[name] = r
    print(name, json.dumps(r)); sys.stdout.flush()

R = 3.0; Rm = R + T / 2
th = math.radians(88); s = W - 2 * Rm * th; yc = 14.75
for lift in (0.02, 0.15):
    zb = FLOOR_TOP + lift + T / 2
    mid = arc_pts((yc - s / 2, zb + Rm), Rm, math.pi + (math.pi / 2 - th), 1.5 * math.pi) + arc_pts((yc + s / 2, zb + Rm), Rm, 1.5 * math.pi, 2 * math.pi - (math.pi / 2 - th))
    diag('floor channel R3 x0 6.0 lift %.2f' % lift, prof(mid, L, 'x', 6.0))
zf = 9.8 - 0.1 - T / 2
for gap, zlift in ((0.03, 0.6), (0.3, 0.6), (0.3, 1.0), (0.6, 1.0)):
    yw = 29.79 - gap - T / 2
    zb2 = FLOOR_TOP + zlift
    mid = [(yw, zb2)] + arc_pts((yw - Rm, zf - Rm), Rm, 0.0, 0.5 * math.pi)
    rest = W - plen(mid)
    mid.append((mid[-1][0] - rest, zf))
    diag('long wall L R3 x0 8.5 gap %.2f bottom %.1f' % (gap, zb2), prof(mid, L, 'x', 8.5))
# robust flat search on the low planes (all points)
for name, z in (('floor', FLOOR_TOP + 0.01 + T / 2), ('spacers', -2.0), ('carrier underside', -0.01 - T / 2)):
    pts = section_pts(case, z) + section_pts(lid, z) + sum((section_pts(s_, z) for s_ in gs.Solids), [])
    pts = [p for p in pts if -1.0 < p[0] < 56.0 and -1.0 < p[1] < 31.0]
    pts = np.unique(np.round(np.asarray(pts), 1), axis=0)
    c = grid(pts, L, W, [a * 3.0 for a in range(60)], np.arange(18, 37, 1.0), np.arange(11, 19, 1.0))
    f = grid(pts, L, W, [c[3] + d * 0.5 for d in range(-6, 7)], np.arange(c[1] - 1.5, c[1] + 1.51, 0.25), np.arange(c[2] - 1.5, c[2] + 1.51, 0.25))
    out['flat ' + name] = dict(z=z, points=len(pts), coarse=c, fine=f)
    print('flat', name, len(pts), c, f); sys.stdout.flush()
json.dump(out, open(HERE / 'antenna_a02_diag.json', 'w', encoding='utf8', newline='\n'), indent=1)
print('done')
