"""Free height between the carrier underside and the case floor (Hammond 1551WH model).

Run with FreeCAD's console:  freecadcmd underside_fit.py   (FreeCAD 26.3)
Casts vertical rays on a 0.5 mm grid over the F2 outline from the boss seat (z = 0, carrier underside) down to
the floor and records the first case surface below. Writes underside.json next to this script. Changes no other
file. Model frame: FreeCAD y = -carrier y.
"""
import json
from pathlib import Path

import FreeCAD as App
import Part

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path(r'C:\Users\PaulBrand\Desktop\esp32-s3_stevalmki_project\hardware\v1\verification\layout-study-esp32s3')
V1 = HERE.parents[1]


def main():
    case = Part.read(str(V1 / '3d' / 'enclosure' / 'case_bottom.step')).Solids[0]
    gs = Part.read(str(V1 / '3d' / 'enclosure' / 'case_gasket_screws.step'))
    below = case.common(Part.makeBox(56, 31, 6.5, App.Vector(-0.6, -30.5, -6.5)))
    step = 0.5
    grid = []
    hist = {}
    y = 0.25
    while y < 29.5:
        x = 0.25
        while x < 52.6:
            ln = Part.makeLine(App.Vector(x, -y, -0.001), App.Vector(x, -y, -6.3))
            sec = below.section(ln)
            zs = [v.Point.z for v in sec.Vertexes]
            top = max(zs) if zs else None
            h = round(-top, 2) if top is not None else None
            grid.append((round(x, 2), round(y, 2), h))
            hist[h] = hist.get(h, 0) + 1
            x += step
        y += step
    # floor features: anything that rises above the floor top (z = -4.0) inside the cavity
    feats = []
    for z in (-3.9, -3.0, -2.0, -1.0, -0.1):
        ws = below.slice(App.Vector(0, 0, 1), z)
        feats.append(dict(z=z, wires=[[round(w.BoundBox.XMin, 2), round(w.BoundBox.XMax, 2), round(-w.BoundBox.YMax, 2),
                                       round(-w.BoundBox.YMin, 2)] for w in ws]))
    screws = []
    for s in gs.Solids:
        bb = s.BoundBox
        if bb.ZMin < 0.5:
            screws.append([round(v, 2) for v in (bb.XMin, bb.XMax, -bb.YMax, -bb.YMin, bb.ZMin, bb.ZMax)])
    out = dict(step=step, grid=grid, height_histogram={str(k): v for k, v in sorted(hist.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))},
               slices=feats, parts_reaching_below_the_seat=screws)
    print('height histogram (mm: count):', out['height_histogram'])
    for f in feats:
        print('slice z %.1f:' % f['z'], f['wires'])
    print('gasket/screw solids reaching below z 0.5:', screws)
    (HERE / 'underside.json').write_text(json.dumps(out), encoding='utf8', newline='\n')
    print('wrote underside.json')


if not getattr(App, '_underside_ran', False):
    App._underside_ran = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED')
