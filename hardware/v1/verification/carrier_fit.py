"""Carrier Rev A with its cables, antenna and fasteners in the actual enclosure STEP models.

Checks the shapes that the renders show: 3d/make_accessories.py builds them from the manufacturer drawings and
3d/wire_shapes.py relaxes the wires as elastic strands. The populated board is carrier/carrier.step.
Exports accessories/case.step, the enclosure with this board's openings.

Run under FreeCAD 26.3 console with PCB_V1_REPO set to hardware/v1. Dimensions are in mm.
"""
import csv
import json
import math
import os
import sys
import time
from pathlib import Path

import FreeCAD as App
import numpy as np
import Part

ROOT = Path(os.environ['PCB_V1_REPO'])
PROJ = Path(os.environ.get('PCB_V1_OUTPUT', ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / '3d'))
App._accessories_ran = True
import make_accessories as acc
from carrier_rev_a import BOTTOM, CABLE_BORE, CABLE_ENTRIES, EDGE, SLOT
from wire_shapes import ANT_Z


def vector(x, y, z):
    return App.Vector(x, -y, z)


def box(x, y, z, width, depth, height):
    return Part.makeBox(width, depth, height, vector(x, y + depth, z))


def board_solid():
    edges = []
    for a, b in zip(EDGE, EDGE[1:]):
        start, end = vector(*a[-2:], 0), vector(*b[-2:], 0)
        edges.append(Part.Arc(start, vector(*b[:2], 0), end).toShape()
                     if len(b) == 4 else Part.makeLine(start, end))
    x, y, w, h = SLOT
    slot = box(x - (w-h)/2, y - h/2, -1, w - h, h, 4).fuse(
        [Part.makeCylinder(h/2, 4, vector(x + s*(w-h)/2, y, -1)) for s in (-1, 1)])
    return Part.Face(Part.Wire(edges)).extrude(vector(0, 0, 1.6)).cut(slot)


FACES = {}
FAR = 3.0


def faces(shape):
    """Faces of a shape with their bounding boxes, cached because every body is compared several times."""
    key = shape.hashCode()
    if key not in FACES:
        list_ = shape.Faces
        boxes = np.array([(b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax) for b in (f.BoundBox for f in list_)])
        FACES[key] = list_, boxes
    return FACES[key]


def gap(a, b):
    """Exact smallest distance, face by face in the order of the box distance, and the overlap volume.

    Bodies more than FAR apart are reported as FAR."""
    best = nearest(faces(a), faces(b))
    nested = any(s.isInside(v.Point, 1e-6, False) for x, y in ((a, b), (b, a)) for s in y.Solids
                 for v in (t.Vertexes[0] for t in x.Solids) if s.BoundBox.isInside(v.Point))
    overlap = a.common(b).Volume if best < 1e-5 or nested else 0
    return {'gap_mm': round(best, 3), 'overlap_mm3': round(overlap, 4)}


def nearest(a, b, limit=FAR):
    """Exact smallest distance of two (elements, boxes) lists, searched in the order of the box distance."""
    (fa, ba), (fb, bb) = a, b
    apart = np.maximum(np.maximum(ba[:, None, :3] - bb[None, :, 3:], bb[None, :, :3] - ba[:, None, 3:]), 0)
    apart = np.linalg.norm(apart, axis=2)
    best = limit
    for k in np.argsort(apart, axis=None):
        i, j = divmod(int(k), len(fb))
        if apart[i, j] >= best or best < 1e-5:
            break
        best = min(best, fa[i].distToShape(fb[j])[0])
    return best


def centre_line(nodes):
    """Wire centre line as short straight edges with their boxes."""
    points = [App.Vector(*p) for p in nodes]
    edges = [Part.makeLine(p, q) for p, q in zip(points, points[1:])]
    n = np.array(nodes)
    return edges, np.hstack([np.minimum(n[:-1], n[1:]), np.maximum(n[:-1], n[1:])])


def load(name):
    return Part.read(str(ROOT / '3d' / 'enclosure' / (name + '.step')))


def straight_wall(section, y, old_holes):
    """Restore the legacy holes using an undrilled cross-section of the same straight wall."""
    sample_x = 20.0
    cross_section = section.common(box(sample_x, y, 2.0, .15, 3.7, 6.1))
    profile = max((face for face in cross_section.Faces if face.BoundBox.XLength < .001),
                  key=lambda face: face.CenterOfMass.x)
    repairs = []
    replacement_windows = []
    for left, right in old_holes:
        patch = profile.copy()
        patch.translate(vector(left - profile.CenterOfMass.x, 0, 0))
        repairs.append(patch.extrude(vector(right-left, 0, 0)))
        replacement_windows.append(box(left, y, 2.0, right-left, 3.7, 6.1))
    return [*repairs], replacement_windows


def connector_envelope(x, y, angle, length, depth, z, height):
    width, length_y = (depth, length) if angle % 180 else (length, depth)
    return box(x-width/2, y-length_y/2, z, width, length_y, height)


def machined_case():
    """Hammond bottom with the openings of this board; the legacy holes of the source model are closed."""
    base = load('case_bottom')          # already carries the close-fitting USB cut (3d/make_parts.py)
    front, front_windows = straight_wall(base, -3.4, [(10.45, 14.05), (25.45, 29.05), (40.45, 44.05)])
    back, back_windows = straight_wall(base, 29.0, [(13.55, 18.95), (41.55, 46.95)])
    openings = [Part.makeCylinder(8.1/2, 4.5, vector(-3, 14.75, 2.9), App.Vector(1, 0, 0))]
    for hole_x, hole_z in CABLE_ENTRIES.values():
        openings.append(Part.makeCylinder(CABLE_BORE/2, 4.3, vector(hole_x, -3.6, hole_z), vector(0, 1, 0)))
    bottom = base.cut(Part.makeCompound([*front_windows, *back_windows])).fuse([*front, *back])
    return bottom.removeSplitter().cut(Part.makeCompound(openings))


def main():
    start = time.time()
    with (PROJ / 'carrier' / 'bom.csv').open(encoding='utf8') as file:
        bom = {row['Reference']: row for row in csv.DictReader(file)}
    lid, gasket, case = load('case_lid'), load('case_gasket_screws'), machined_case()
    case.exportStep(str(ROOT / '3d' / 'accessories' / 'case.step'))
    print('case.step', len(case.Solids), 'solid(s)', f'{time.time() - start:.0f} s', flush=True)
    carrier = board_solid()
    x, y = (float(bom['U1'][k]) for k in ('X mm', 'Y mm'))
    xiao = Part.read(str(ROOT / '3d' / 'XIAO-ESP32S3.step')).transformGeometry(
        App.Matrix(1, 0, 0, x-1.804, 0, 0, -1, -y-6.112, 0, 1, 0, 1.85, 0, 0, 0, 1))
    receptacle = max(xiao.Solids, key=lambda s: s.BoundBox.XMax)
    groups = {name: {k: shape for k, (shape, _) in parts.items()} for name, parts in acc.build().items()}

    print('models built', f'{time.time() - start:.0f} s', flush=True)
    socket, ant = groups['m8-socket'], groups['antenna']
    inside = {
        'M8_nut': socket['nut'], 'M8_thread': socket['body'],
        'antenna': ant['radiator'], 'UFL_plug': ant['plug'],
        'P1_plug': groups['p1-harness']['housing'], 'P2_plug': groups['p2-harness']['housing'],
        'P4_joints': Part.makeCompound([groups['p4-harness'][f'joint {i}'] for i in range(1, 7)]),
    }
    checks = {'carrier_case': gap(carrier, case), 'carrier_lid': gap(carrier, lid),
              'XIAO_case': gap(xiao, case), 'XIAO_lid': gap(xiao, lid), 'USB_receptacle_case': gap(receptacle, case),
              'M8_washer_case': gap(socket['washer'], case)}
    for name, shape in inside.items():
        for other, solid in (('case', case), ('lid', lid), ('gasket', gasket), ('carrier', carrier), ('XIAO', xiao)):
            if (name, other) not in (('UFL_plug', 'XIAO'), ('P4_joints', 'carrier')):      # joined by design
                checks[f'{name}_{other}'] = gap(shape, solid)
    names = list(inside)
    for i, a in enumerate(names):
        for b in names[i+1:]:
            if {a, b} != {'M8_nut', 'M8_thread'}:
                checks[f'{a}_{b}'] = gap(inside[a], inside[b])
    # The antenna is glued to the floor over its 0.15 mm raised marking; the side gap counts bosses and walls only.
    checks['antenna_bosses'] = gap(ant['radiator'], case.common(box(-5, -5, ANT_Z + .05, 70, 40, 3)))
    print('connectors and antenna checked', f'{time.time() - start:.0f} s', flush=True)
    # Wires: distance of the centre line minus the radius. A negative gap is a collision.
    wires = json.loads((ROOT / '3d' / 'accessories' / 'wires.json').read_text(encoding='utf8'))
    lines = {}
    for name, w in wires.items():
        nodes = np.array(w['nodes'])[3:-3] * [1, -1, 1]     # the clamped ends sit in the plug or the wall by design
        lines.setdefault(name.split()[0], []).append((centre_line(nodes), w['diameter'] / 2))
    solids = {'case': case, 'lid': lid, 'gasket': gasket, 'carrier': carrier, 'XIAO': xiao, 'M8_nut': socket['nut'],
              'antenna': ant['radiator'], 'P1_plug': inside['P1_plug'], 'P2_plug': inside['P2_plug'],
              'P4_joints': inside['P4_joints']}
    # Everything the board carries, from the exported assembly (pads and the bare board are in 'carrier')
    populated = Part.read(str(PROJ / 'carrier' / 'carrier.step'))
    parts = [s for s in populated.Solids if max(s.BoundBox.XLength, s.BoundBox.YLength) < 40]
    print('parts', len(parts), 'of', len(populated.Solids), 'z', round(populated.BoundBox.ZMin, 2), round(populated.BoundBox.ZMax, 2))
    solids['parts'] = Part.makeCompound(parts)
    under = Part.makeCompound([s for s in parts if s.BoundBox.ZMin < -.2 and s.BoundBox.XMin < 55])
    checks['underside_parts_case'] = gap(under, case)
    checks['underside_parts_antenna'] = gap(under, ant['radiator'])
    for other, solid in solids.items():
        for group, strands in lines.items():
            if other not in (f'{group}_plug', f'{group}_joints') and (group, other) not in (('coax', 'antenna'), ('P1', 'parts'), ('P2', 'parts')):
                checks[f'{group}_wires_{other}'] = {'gap_mm': round(min(nearest(c, faces(solid)) - r for c, r in strands), 2)}
    names = list(lines)
    for i, a in enumerate(names):
        for b in names[i+1:]:
            checks[f'{a}_wires_{b}_wires'] = {
                'gap_mm': round(min(nearest(p, q) - r - s for p, r in lines[a] for q, s in lines[b]), 2)}
    print('cables and antenna checked', f'{time.time() - start:.0f} s', flush=True)
    for ref, row in bom.items():
        if ref in BOTTOM:
            width, depth, z = (6.1, 8.1, .85) if ref == 'U7' else (2.95, 2.45, 1.35)
            checks[f'{ref}_bottom_case'] = gap(box(float(row['X mm'])-width/2, float(row['Y mm'])-depth/2, -z, width, depth, z), case)
    result = {'gaps': checks, 'wires': {k: {n: w[n] for n in ('diameter', 'length', 'bend_radius')} for k, w in wires.items()}}
    (ROOT / 'verification' / 'fit.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8', newline='\n')
    for name, value in checks.items():
        if value.get('overlap_mm3', 0) > 0 or value['gap_mm'] < .3:
            print('CHECK', name, value, flush=True)
    print(len(checks), 'pairs checked', flush=True)


if not getattr(App, '_carrier_rev_a_fit', False):
    App._carrier_rev_a_fit = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED', flush=True)
