"""Can the XIAO ESP32S3 sit with its PCB end against the inner face of the USB end wall?

Run with FreeCAD's console:  freecadcmd xiao_wall_fit.py   (FreeCAD 26.3)
Moves the Seeed XIAO STEP (V1 position: footprint centre (40.70, 14.75), PCB x 30.22-51.18) in +x by dx and
measures, for every dx, the distance of each XIAO solid to the case bottom (corner columns, wall fillets, end
wall). Also slices the case at the XIAO PCB height and at its component height to give the clear width between
the two USB-end columns. Writes xiao_wall.json next to this script. Changes no other file.

Model frame: FreeCAD x = carrier x, FreeCAD y = -carrier y, z = carrier z (boss seat 0, carrier top 1.6).
"""
import json
import math
from pathlib import Path

import FreeCAD as App
import Part

try:
    HERE = Path(__file__).resolve().parent
except NameError:  # freecadcmd may run the file without __file__
    HERE = Path(r'C:\Users\PaulBrand\Desktop\esp32-s3_stevalmki_project\hardware\v1\verification\layout-study-esp32s3')
V1 = HERE.parents[1]
INNER_WALL = 54.79           # inner face of the USB end wall at the boss seat (case model)
OUTER_WALL = 57.01           # outer face, wall 2.22 mm


def main():
    case = Part.read(str(V1 / '3d' / 'enclosure' / 'case_bottom.step')).Solids[0]
    xiao = Part.read(str(V1 / '3d' / 'XIAO-ESP32S3.step'))
    m = App.Matrix(1, 0, 0, 38.896, 0, 0, -1, -20.862, 0, 1, 0, 1.85, 0, 0, 0, 1)
    xiao = xiao.transformGeometry(m)
    xs = xiao.Solids
    pcb = max(xs, key=lambda s: s.Volume if s.BoundBox.ZLength < 1.3 else 0)
    usb = max(xs, key=lambda s: s.BoundBox.XMax)
    bb = pcb.BoundBox
    out = dict(pcb_bb=[round(v, 3) for v in (bb.XMin, bb.XMax, -bb.YMax, -bb.YMin, bb.ZMin, bb.ZMax)],
               usb_bb=[round(v, 3) for v in (usb.BoundBox.XMin, usb.BoundBox.XMax, -usb.BoundBox.YMax,
                                              -usb.BoundBox.YMin, usb.BoundBox.ZMin, usb.BoundBox.ZMax)])
    print('XIAO PCB', out['pcb_bb'], 'USB', out['usb_bb'])
    # XIAO PCB outline at mid thickness: corner radius
    zmid = (bb.ZMin + bb.ZMax) / 2
    sec = pcb.section(Part.makePlane(80, 80, App.Vector(10, -50, zmid)))
    pts = [(p.x, -p.y) for e in sec.Edges for p in e.discretize(max(3, int(e.Length / 0.02)))]
    xe = max(p[0] for p in pts)
    prof = {}
    for d in (0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0):
        ys = [p[1] for p in pts if abs(p[0] - (xe - d)) < 0.02]
        if ys:
            prof[d] = round(max(ys) - min(ys), 3)
    out['pcb_width_vs_distance_from_end'] = prof
    print('XIAO PCB width at distance from its USB end:', prof)
    # case slices: clear width between the USB-end columns
    near = case.common(Part.makeBox(14, 40, 20, App.Vector(44, -35, -6)))
    gaps = {}
    for z in (round(bb.ZMin + 0.02, 2), round(zmid, 2), round(bb.ZMax - 0.02, 2), 3.5, 4.85, 6.0):
        row = {}
        sec = near.section(Part.makePlane(30, 50, App.Vector(40, -40, z)))
        for e in sec.Edges:
            for p in e.discretize(max(3, int(e.Length / 0.02))):
                x, y = round(p.x, 1), -p.y
                if 47.0 <= x <= 54.8:
                    lo, hi = row.get(x, (-1e9, 1e9))
                    if y < 14.75:
                        lo = max(lo, y)
                    else:
                        hi = min(hi, y)
                    row[x] = (lo, hi)
        gaps[z] = {x: round(hi - lo, 3) for x, (lo, hi) in sorted(row.items()) if lo > -1e8 and hi < 1e8}
    out['column_gap'] = {str(z): {str(x): g for x, g in r.items() if abs(x * 10 % 5) < 1e-6} for z, r in gaps.items()}
    for z, r in gaps.items():
        print('z %.2f:' % z, ', '.join('%.1f:%.2f' % (x, g) for x, g in r.items() if abs(x * 10 % 5) < 1e-6))
    # sweep dx: distance of the XIAO solids to the case, top (y < 14.75) and bottom half separately
    halves = dict(top=near.common(Part.makeBox(14, 14.75 + 5, 20, App.Vector(44, -14.75, -6))),
                  bottom=near.common(Part.makeBox(14, 20, 20, App.Vector(44, -35, -6))))
    sweep = []
    dmax = INNER_WALL - bb.XMax
    steps = [round(i * 0.25, 2) for i in range(int(dmax / 0.25) + 1)] + [round(dmax - 0.2, 3), round(dmax - 0.1, 3), round(dmax, 3)]
    for dx in sorted(set(steps)):
        mv = App.Matrix()
        mv.move(App.Vector(dx, 0, 0))
        pcb_s = pcb.transformGeometry(mv)
        row = dict(dx=dx, pcb_end=round(bb.XMax + dx, 3), usb_front=round(usb.BoundBox.XMax + dx, 3))
        for name, h in halves.items():
            row['pcb_' + name] = round(pcb_s.distToShape(h)[0], 3)
            row['pcb_overlap_' + name] = round(pcb_s.common(h).Volume, 4)
        comp = Part.makeCompound([s.transformGeometry(mv) for s in xs if s is not pcb])
        row['parts_min'] = round(comp.distToShape(near)[0], 3)
        sweep.append(row)
        print(row)
    out['sweep'] = sweep
    # largest dx with the PCB clear of the case by >= 0 and >= 0.1 mm
    for need in (0.0, 0.1, 0.2):
        ok = [r for r in sweep if min(r['pcb_top'], r['pcb_bottom']) >= need and r['parts_min'] >= need
              and r['pcb_overlap_top'] == 0 and r['pcb_overlap_bottom'] == 0]
        out['max_dx_clear_%.1f' % need] = max(ok, key=lambda r: r['dx']) if ok else None
    (HERE / 'xiao_wall.json').write_text(json.dumps(out, indent=1), encoding='utf8', newline='\n')
    print('wrote xiao_wall.json')


if not getattr(App, '_xiao_wall_ran', False):
    App._xiao_wall_ran = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED')
