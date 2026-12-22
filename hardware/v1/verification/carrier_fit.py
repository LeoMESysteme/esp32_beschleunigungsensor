"""Carrier Rev A installation envelopes in the actual enclosure STEP models.

Run under FreeCAD 26.3 console with PCB_V1_BUILD and PCB_V1_REPO set.
The enclosure openings and harness are envelope models. Dimensions are in mm.
"""
import csv
import json
import math
import os
import sys
from pathlib import Path

import FreeCAD as App
import Part

ROOT = Path(os.environ['PCB_V1_REPO'])
BUILD = Path(os.environ['PCB_V1_BUILD'])
PROJ = Path(os.environ.get('PCB_V1_OUTPUT', ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
from carrier_rev_a import BOTTOM, CABLE_BORE, CABLE_ENTRIES, EDGE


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
    return Part.Face(Part.Wire(edges)).extrude(vector(0, 0, 1.6))


def gap(a, b):
    distance = a.distToShape(b)[0]
    overlap = a.common(b).Volume if distance < 1e-5 else 0
    return {'gap_mm': round(distance, 3), 'overlap_mm3': round(overlap, 4)}


def load(name):
    return Part.read(str(ROOT / '3d' / 'enclosure' / (name + '.step')))


def pipe(points, radius):
    pieces = []
    for p, q in zip(points, points[1:]):
        a, b = vector(*p), vector(*q)
        pieces.append(Part.makeCylinder(radius, (b-a).Length, a, b-a))
    pieces.extend(Part.makeSphere(radius, vector(*p)) for p in points[1:-1])
    return Part.makeCompound(pieces)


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


def vertical_bend(x, y, start_height, radius, axis):
    """Quarter turn from roughly horizontal toward the vertical PicoBlade housing."""
    points = []
    for i in range(13):
        angle = math.pi*i/24
        delta = radius*(math.sin(angle)-1)
        z = start_height+radius*math.cos(angle)
        points.append((x+delta, y, z) if axis=='x' else (x, y+delta, z))
    return points


def main():
    with (PROJ / 'carrier' / 'bom.csv').open(encoding='utf8') as file:
        bom = {row['Reference']: row for row in csv.DictReader(file)}
    def at(ref):
        row = bom[ref]
        return float(row['X mm']), float(row['Y mm'])

    upper = load('case_lid')
    gasket = load('case_gasket_screws')
    # Model the 9 x 3.4 mm USB opening from the physical test and an M8 round pilot.
    # The Binder D-flat and chamfer remain part of the production machining drawing.
    base = load('case_bottom')
    # The mechanical reference comes from the earlier GSV assembly. Reconstruct the
    # straight sections at its five legacy holes before applying this drilling pattern.
    front, front_windows = straight_wall(base, -3.4, [(10.45,14.05),(25.45,29.05),(40.45,44.05)])
    back, back_windows = straight_wall(base, 29.0, [(13.55,18.95),(41.55,46.95)])
    openings = [*front_windows, *back_windows, box(54.65, 10.25, 2.75, 4, 9.0, 3.4),
                Part.makeCylinder(8.1/2, 4.5, vector(-3, 14.75, 2.9), vector(1, 0, 0))]
    for hole_x, hole_z in CABLE_ENTRIES.values():
        openings.append(Part.makeCylinder(CABLE_BORE/2, 4.3, vector(hole_x, -3.6, hole_z), vector(0, 1, 0)))
    case = Part.makeCompound([base.cut(Part.makeCompound(openings)), *front, *back])
    drill_areas = base.cut(Part.makeCompound(openings[len(front_windows)+len(back_windows):]))
    print('Case variants prepared', flush=True)
    carrier = board_solid()
    x, y = at('U1')
    xiao = Part.read(str(ROOT / '3d' / 'XIAO-ESP32S3.step'))
    matrix = App.Matrix(1, 0, 0, x-1.804, 0, 0, -1, -y-6.112, 0, 1, 0, 1.85, 0, 0, 0, 1)
    xiao = xiao.transformGeometry(matrix)
    metal = Part.makeCylinder(4.0, 7.5, vector(-2.51, 14.75, 2.9), vector(1, 0, 0))
    # AF7 on the rear barrel per Binder. A larger AF10 (Ø11.55 across corners)
    # nut/washer envelope is used next to the wall on the inside.
    nut = Part.makeCylinder(5.78, 2.8, vector(-.29, 14.75, 2.9), vector(1, 0, 0))
    spaced_nut = nut.copy()
    spaced_nut.translate(vector(.5, 0, 0))
    x4, y4 = at('P4')
    a4 = float(bom['P4']['Angle deg'])
    mated = connector_envelope(x4, y4, a4, 10.0, 4.0, 1.6, 5.7)
    mates = {}
    cable_routes = {}
    jackets = {}
    for ref, (hole_x, hole_z) in CABLE_ENTRIES.items():
        px, py = at(ref)
        angle = float(bom[ref]['Angle deg'])
        mates[ref] = connector_envelope(px, py, angle, 8.8, 4.0, 1.6, 5.7)
        # The jacket ends inside the wall. The individual wires turn into the housing.
        jackets[ref] = Part.makeCylinder(1.5, 5.0, vector(hole_x, -4.7, hole_z), vector(0, 1, 0))
        bend = vertical_bend(px, py, 7.3, 2, 'y')
        cable_routes[ref] = pipe([(hole_x, -.05, hole_z), (hole_x, .8, hole_z+.6), *bend], .65)
    guide_wires = []
    for i in range(6):
        # At 90 degrees, contact 1 is at the +y end of the P4 row.
        pin_y = y4 + (2.5-i)*1.25
        points = [(5.05, 14.75+(2.5-i)*.49, 2.9),
                  (7.4, 14.9+(2.5-i)*.90, 7.0),
                  *vertical_bend(x4, pin_y, 7.3, 3, 'x')]
        guide_wires.append(pipe(points, .43))
    lead = Part.makeCompound(guide_wires)
    splices = box(8.15, 12.0, 7.0, 4.5, 7.4, 2.7)
    withdrawal = connector_envelope(x4, y4, a4, 10.0, 4.0, 7.3, 3.5)
    # KiCad review models omit the lid so the mated plug and wire envelope are visible.
    case.exportStep(str(BUILD / 'case-machining-preview.step'))
    flange = Part.makeCylinder(5.75, 1.8, vector(-4.31, 14.75, 2.9), vector(1, 0, 0))
    socket = Part.makeCylinder(4.0, 4.5, vector(-8.81, 14.75, 2.9), vector(1, 0, 0))
    Part.makeCompound([flange, socket, metal, spaced_nut]).exportStep(str(BUILD / 'm8-preview.step'))
    connector_envelope(x4, y4, a4, 9.2, 3.2, 4.8, 2.5).exportStep(str(BUILD / 'p4-mate-preview.step'))
    colors = ['brown', 'white', 'blue', 'black', 'grey', 'pink']
    for color, wire in zip(colors, guide_wires):
        wire.exportStep(str(BUILD / f'wire-{color}.step'))
    for ref in CABLE_ENTRIES:
        px, py = at(ref)
        angle = float(bom[ref]['Angle deg'])
        connector = connector_envelope(px, py, angle, 8.0, 3.2, 4.8, 2.5)
        Part.makeCompound([connector, cable_routes[ref], jackets[ref]]).exportStep(
            str(BUILD / f'{ref.lower()}-cable-preview.step'))
    box(-4, -3, 0, 8, 6, .8).exportStep(str(ROOT / '3d' / 'sd_nand_envelope.step'))
    print('KiCad review models exported', flush=True)

    checks = {
        'carrier_case': gap(carrier, drill_areas), 'carrier_lid': gap(carrier, upper),
        'XIAO_case': gap(xiao, drill_areas), 'XIAO_lid': gap(xiao, upper),
        'M8_barrel_carrier': gap(metal, carrier), 'M8_nut_carrier': gap(nut, carrier),
        'M8_nut_case': gap(nut, drill_areas), 'M8_nut_with_0p5mm_spacing_case': gap(spaced_nut, drill_areas),
        'M8_nut_with_0p5mm_spacing_carrier': gap(spaced_nut, carrier), 'P4_lid': gap(mated, upper),
        'P4_gasket': gap(mated, gasket), 'P4_case': gap(mated, drill_areas),
        'P4_P1': gap(mated, mates['P1']), 'P4_P2': gap(mated, mates['P2']),
        'P4_withdrawal_lid': gap(withdrawal, upper), 'P4_wire_lid': gap(lead, upper),
        'P4_wire_case': gap(lead, drill_areas), 'P4_wire_P1': gap(lead, mates['P1']),
        'P4_wire_P2': gap(lead, mates['P2']),
        'splice_lid': gap(splices, upper), 'splice_P2': gap(splices, mates['P2']),
    }
    print('M8 and PCB checked', flush=True)
    for ref, mate in mates.items():
        checks[f'{ref}_mate_case'] = gap(mate, drill_areas)
        checks[f'{ref}_mate_lid'] = gap(mate, upper)
        checks[f'{ref}_harness_lid'] = gap(cable_routes[ref], upper)
        checks[f'{ref}_harness_case'] = gap(cable_routes[ref], drill_areas)
        checks[f'{ref}_harness_XIAO'] = gap(cable_routes[ref], xiao)
        checks[f'{ref}_jacket_bore'] = gap(jackets[ref], drill_areas)
    checks['P1_P2'] = gap(mates['P1'], mates['P2'])
    print('P1 and P2 checked', flush=True)
    for ref, row in bom.items():
        if ref not in BOTTOM:
            continue
        x, y = at(ref)
        if ref == 'U7':
            width, depth, z = 6.1, 8.1, .85
        else:
            width, depth, z = 2.95, 2.45, 1.35
        envelope = box(x-width/2, y-depth/2, -z, width, depth, z)
        checks[f'{ref}_bottom_case'] = gap(envelope, base)
    print(json.dumps(checks, indent=2), flush=True)
    (BUILD / 'fit.json').write_text(json.dumps(checks, indent=2)+'\n', encoding='utf8')



if not getattr(App, '_carrier_rev_a_fit', False):
    App._carrier_rev_a_fit = True
    main()
