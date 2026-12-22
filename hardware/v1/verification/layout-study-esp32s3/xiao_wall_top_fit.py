"""Top-down data for the XIAO against the end wall (owner's physical test, 2026-12-21).

Run with FreeCAD's console:  freecadcmd xiao_wall_top_fit.py   (FreeCAD 26.3)

Case: Hammond 1551WH bottom from the STEP model with the 9 x 3.4 mm shell cut of Herr Kabelitz's machining drawing
(centred y 14.75, z 4.45, corner radius 1.0 assumed). XIAO at +1.80 mm (model clearance) and with its PCB end 0.1 mm
from the inner wall (physical test). Writes column sections at PCB height and at component height (4.85 mm), the
XIAO outline and the clearances to xiao_wall_top.json. Changes no other file. Model frame: FreeCAD y = -carrier y.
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
WI, WO, YC, ZC = 54.79, 57.01, 14.75, 4.45
CUT = (9.0, 3.4)
V1_PCB_END, V1_USB_FRONT = 51.178, 52.705


def boxc(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, -y1, z0))


def slot_cut(w, h):
    """Obround-cornered through-cut (corner radius 1.0) in the end wall."""
    r = 1.0
    core = boxc(WI - 0.5, WO + 0.5, YC - w / 2 + r, YC + w / 2 - r, ZC - h / 2, ZC + h / 2)
    core = core.fuse(boxc(WI - 0.5, WO + 0.5, YC - w / 2, YC + w / 2, ZC - h / 2 + r, ZC + h / 2 - r))
    for y in (YC - w / 2 + r, YC + w / 2 - r):
        for z in (ZC - h / 2 + r, ZC + h / 2 - r):
            core = core.fuse(Part.makeCylinder(r, WO - WI + 1.0, App.Vector(WI - 0.5, -y, z), App.Vector(1, 0, 0)))
    return core


def section_pts(shape, z, x0=43.0, x1=58.5, step=0.03):
    sec = shape.section(Part.makePlane(x1 - x0, 34, App.Vector(x0, -32.5, z)))
    out = []
    for e in sec.Edges:
        out.append([(round(p.x, 3), round(-p.y, 3)) for p in e.discretize(max(2, int(e.Length / step)))])
    return out


def main():
    case = Part.read(str(V1 / '3d' / 'enclosure' / 'case_bottom.step')).Solids[0]
    xiao = Part.read(str(V1 / '3d' / 'XIAO-ESP32S3.step'))
    m = App.Matrix(1, 0, 0, 38.896, 0, 0, -1, -20.862, 0, 1, 0, 1.85, 0, 0, 0, 1)
    xs = xiao.transformGeometry(m).Solids
    near_box = boxc(40, 60, -2, 32, -6.3, 12)
    base = case.common(near_box)
    cut = slot_cut(*CUT)
    cases = {'A': base.cut(cut)}
    out = dict(params=dict(cut=CUT, yc=YC, zc=ZC))
    pcb = max(xs, key=lambda s: s.Volume if s.BoundBox.ZLength < 1.3 else 0)
    usb = max(xs, key=lambda s: s.BoundBox.XMax)
    runs = {}
    for name, cname, dx in (('model clearance, +1.80', 'A', 1.80),
                            ('physical test, PCB end 0.1 mm from the wall', 'A', round(WI - 0.1 - V1_PCB_END, 3))):
        mv = App.Matrix()
        mv.move(App.Vector(dx, 0, 0))
        c = cases[cname]
        rows = []
        for s in xs:
            t = s.transformGeometry(mv)
            d = t.distToShape(c)[0]
            ov = t.common(c).Volume if d < 1e-6 else 0.0
            bb = t.BoundBox
            rows.append(dict(bb=[round(v, 2) for v in (bb.XMin, bb.XMax, -bb.YMax, -bb.YMin, bb.ZMin, bb.ZMax)],
                             dist=round(d, 3), overlap=round(ov, 4), pcb=s is pcb, usb=s is usb))
        worst = min(rows, key=lambda r: (r['dist'], -r['overlap']))
        front = V1_USB_FRONT + dx
        runs[name] = dict(case=cname, dx=dx, pcb_end=round(V1_PCB_END + dx, 3), usb_front=round(front, 3),
                          recess=round(WO - front, 3), into_wall=round(front - WI, 3),
                          min_dist=worst['dist'], worst_bb=worst['bb'], worst_overlap=worst['overlap'],
                          pcb_dist=next(r['dist'] for r in rows if r['pcb']),
                          usb_dist=next(r['dist'] for r in rows if r['usb']),
                          collisions=[r['bb'] for r in rows if r['dist'] < 1e-6])
        print(name, {k: v for k, v in runs[name].items() if k != 'collisions'}, 'collisions:', len(runs[name]['collisions']))
    out['runs'] = runs
    # slices for the zoom sketches
    zp = round((pcb.BoundBox.ZMin + pcb.BoundBox.ZMax) / 2, 2)
    out['slices'] = {}
    for cname in ('A',):
        for z in (zp, 4.85):
            out['slices']['%s@%.2f' % (cname, z)] = section_pts(cases[cname], z)
    sec = pcb.section(Part.makePlane(40, 40, App.Vector(20, -35, zp)))
    out['xiao_pcb_outline'] = [[(round(p.x, 3), round(-p.y, 3)) for p in e.discretize(max(2, int(e.Length / 0.05)))] for e in sec.Edges]
    out['xiao_parts'] = [dict(bb=[round(v, 3) for v in (s.BoundBox.XMin, s.BoundBox.XMax, -s.BoundBox.YMax, -s.BoundBox.YMin,
                                                        s.BoundBox.ZMin, s.BoundBox.ZMax)], usb=s is usb)
                         for s in xs if s is not pcb and s.BoundBox.ZMin > 2.0 and s.Volume > 0.05]
    out['z_pcb'] = zp
    (HERE / 'xiao_wall_top.json').write_text(json.dumps(out), encoding='utf8', newline='\n')
    print('wrote xiao_wall_top.json')


if not getattr(App, '_xwt_ran', False):
    App._xwt_ran = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED')
