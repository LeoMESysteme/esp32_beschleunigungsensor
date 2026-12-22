"""Detailed 3D models of the Rev A cables, connectors, antenna and fasteners (run with FreeCAD's freecadcmd).

Writes accessories/*.step with one colour per solid, sd_nand.step for U7, and is imported by
verification/carrier_fit.py, so the drawn cables are the ones whose clearances are checked.

Sources for the dimensions:
- M8 socket: Binder 76 6018 0111 00006-0200 datasheet, pages 1 and 3 (dimension drawing, pin image, panel cut).
- M8 cable plug: Binder 77 3505 0000 50706-0500 datasheet, page 1.
- PicoBlade: Molex SD-53398-032 for the header; the 51021 housing is fitted to the header cavity of the KiCad
  model and stands 1.0 mm above the header (estimate, no 51021 drawing at hand).
- SD NAND: CSNP4GCR01-DPW datasheet, pages 5 and 6.
- Antenna: Seeed 318020968, flat on the case floor with one corner cut off (fit.md; no STEP model exists).
- Screws: Hammond 1551WHFL drawing (number 2 self-tapping, 4.8 mm).
Not in a drawing: thread detail, latch detail and grommet shape. They are for the picture only.
Wire shapes come from wire_shapes.py: run that first after a change to connectors or cable entries.

Frame: x right, y = -(board y), z = 0 at the carrier underside. Dimensions in mm.
Usage: freecadcmd hardware/v1/3d/make_accessories.py
"""
import json
import math
import os
import re
import sys
from pathlib import Path

import FreeCAD as App
import Part

HERE = Path(os.environ['PCB_V1_REPO']) / '3d' if 'PCB_V1_REPO' in os.environ else Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tools'))
sys.path.insert(0, str(HERE))
from carrier_rev_a import CABLE_BORE, CABLE_ENTRIES
from wire_shapes import (ANT_AT, ANT_CUT, ANT_L, ANT_T, ANT_TOP, ANT_W, ANT_Z, AXIS_Y, AXIS_Z, FEED, MATED, P1_WIRES,
                         P2_WIRES, TOP, UFL, WALL_IN, WALL_OUT, bom, contact, lead_hole, place)

# Colours are also the material key in tools/blender_scene.py (ACCESSORY). Keep both lists aligned.
COLOUR = {
    'nickel': (0.72, 0.72, 0.70), 'gold': (0.90, 0.70, 0.25), 'steel': (0.55, 0.56, 0.58),
    'black': (0.05, 0.05, 0.05), 'rubber': (0.09, 0.09, 0.10), 'ivory': (0.88, 0.84, 0.72),
    'silicone': (0.20, 0.21, 0.23), 'fpc': (0.10, 0.08, 0.06), 'copper': (0.70, 0.40, 0.20),
    'brown': (0.36, 0.18, 0.08), 'white': (0.93, 0.93, 0.93), 'blue': (0.08, 0.25, 0.75),
    'grey': (0.48, 0.49, 0.50), 'pink': (0.92, 0.42, 0.62), 'red': (0.75, 0.07, 0.06),
    'yellow': (0.92, 0.76, 0.08), 'green': (0.10, 0.45, 0.16), 'shrink': (0.14, 0.14, 0.16),
}
WASHER = 0.5                       # raises the clamped thickness from 2.22 to 2.72 mm (Binder: 2.5 to 3.5)
M8_WIRES = ('brown', 'white', 'blue', 'black', 'grey', 'pink')


def V(x, y, z):
    return App.Vector(x, -y, z)


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y1, z0))


def cyl(d, x0, x1, y=AXIS_Y, z=AXIS_Z):
    return Part.makeCylinder(d / 2, x1 - x0, V(x0, y, z), App.Vector(1, 0, 0))


def hexagon(af, x0, x1, y=AXIS_Y, z=AXIS_Z, across=None):
    """Hexagon prism along x with a flat on top; `across` turns the corners down to that diameter."""
    r = af / math.sqrt(3)
    pts = [V(x0, y + r * math.cos(math.radians(60 * i)), z + r * math.sin(math.radians(60 * i))) for i in range(7)]
    solid = Part.Face(Part.makePolygon(pts)).extrude(App.Vector(x1 - x0, 0, 0))
    return solid.common(cyl(across, x0, x1, y, z)) if across else solid


def thread(d, x0, x1, pitch, depth, y=AXIS_Y, z=AXIS_Z):
    """External thread drawn as closed ridges (no helix)."""
    n = int((x1 - x0) / pitch)
    pts = [(x0, 0), (x0, d / 2 - depth)]
    for i in range(n):
        pts += [(x0 + (i + .5) * pitch, d / 2), (x0 + (i + 1) * pitch, d / 2 - depth)]
    pts += [(x1, d / 2 - depth), (x1, 0), (x0, 0)]
    if pts[-3][0] - pts[-4][0] < 1e-6:
        del pts[-3]
    face = Part.Face(Part.makePolygon([App.Vector(px, -y, z + pr) for px, pr in pts]))
    return face.revolve(V(0, y, z), App.Vector(1, 0, 0), 360)


def wire(points, d, start=None, end=None):
    """Round wire along a smooth curve. start and end are optional tangent vectors (board frame)."""
    curve = Part.BSplineCurve()
    args = {}
    if start and end:
        args = {'InitialTangent': V(*start), 'FinalTangent': V(*end)}
    curve.interpolate([V(*p) for p in points], **args)
    edge = curve.toShape()
    a, b = curve.FirstParameter, curve.LastParameter
    circle = Part.Wire(Part.makeCircle(d / 2, curve.value(a), curve.tangent(a)[0]))
    solid = Part.Wire(edge).makePipeShell([circle], True, True)
    solid = solid if solid.ShapeType == 'Solid' else Part.Solid(solid)
    return solid, edge


def fbox(at, u0, u1, v0, v1, z0, z1):
    (a, b), (c, d) = place(at, u0, v0), place(at, u1, v1)
    return box(min(a, c), max(a, c), min(b, d), max(b, d), z0, z1)


# ------------------------------------------------------------------------------------------- connectors

def housing(at, n):
    """Molex 51021 receptacle, mated: body in the header cavity, latch ridges, open wire funnels on top."""
    half = (n - 1) * .625 + .875
    body = fbox(at, -half, half, .12, 2.12, TOP + 1.1, MATED)
    grip = fbox(at, -half + .25, half - .25, -.18, .12, TOP + 3.1, MATED)
    ridge = fbox(at, -half, half, .02, .12, MATED - .35, MATED)
    solid = body.fuse([grip, ridge])
    for i in range(n):
        x, y = contact(at, n, i)
        solid = solid.cut(box(x - .52, x + .52, y - .52, y + .52, MATED - 1.4, MATED + 1))
    for i in range(n - 1):   # moulded ribs between the circuits
        u = (i - (n - 2) / 2) * 1.25
        solid = solid.cut(fbox(at, u - .09, u + .09, -.3, -.02, TOP + 3.4, MATED - .5))
    return solid.removeSplitter()


def m8_socket():
    """Binder series 718 flange socket: 8.5 mm in front of the wall, 7.5 mm M8 x 0.5 thread behind it."""
    front, seat = WALL_OUT - 8.5, WALL_OUT
    shell = cyl(9.7, front, seat - 2.0)
    shell = shell.makeChamfer(.35, [e for e in shell.Edges if abs(e.BoundBox.XMin - front) < 1e-6 and e.BoundBox.XLength < 1e-6])
    # Internal M8 x 1 thread for the cable plug, 45 degree lead-in: 6.92 mm crests, 8.0 mm roots.
    pts = [(front - 1, 0), (front - 1, 4.15), (front, 4.15), (front + .45, 3.7), (front + .45, 3.46)]
    for i in range(5):
        pts += [(front + .55 + i, 3.46), (front + 1.0 + i, 4.0), (front + 1.1 + i, 4.0), (front + 1.5 + i, 3.46)]
    pts += [(front + 6.0, 3.46), (front + 6.0, 0), (front - 1, 0)]
    pts = [q for q, r in zip(pts, pts[1:] + [None]) if q != r]
    bore = Part.Face(Part.makePolygon([App.Vector(px, -AXIS_Y, AXIS_Z + pr) for px, pr in pts])).revolve(
        V(0, AXIS_Y, AXIS_Z), App.Vector(1, 0, 0), 360)
    shell = shell.fuse(hexagon(10.0, seat - 2.0, seat, across=11.5))
    rear = thread(8.0, seat, seat + 7.5, .5, .27)
    for s in (-1, 1):   # two flats, 7 mm across, behind the wall seat
        rear = rear.cut(box(seat - .1, seat + 7.6, AXIS_Y + s * 4.5 - 1, AXIS_Y + s * 4.5 + 1, AXIS_Z - 5, AXIS_Z + 5))
    shell = shell.fuse(rear).cut(Part.makeCompound([bore, cyl(6.1, seat + 6.4, seat + 8)]))
    # The plug's threaded sleeve enters the ring gap between thread and insert, so the insert is about 6 mm wide
    # and set back by 2 mm (no figures in the datasheet). Contact positions are scaled from its pin image.
    insert = cyl(6.0, front + 2.0, front + 6.0)
    key = cyl(1.3, front, front + 6.0, z=AXIS_Z - 2.85)
    contacts, holes = [], []
    # Pin image on the mating side, seen from the outside: 1 lower right, then clockwise 2, 3, 4, 5; 6 centre.
    for angle in (-44, -136, 157, 90, 23, None):
        r = 0 if angle is None else 1.98
        a = math.radians(angle or 0)
        y, z = AXIS_Y + r * math.cos(a), AXIS_Z + r * math.sin(a)
        holes.append(cyl(.95, front, front + 5.0, y, z))
        contacts.append(cyl(.95, front + 2.2, front + 5.0, y, z).cut(cyl(.68, front, front + 4.8, y, z)))
    insert = insert.cut(Part.makeCompound([key, *holes]))
    ring = Part.makeTorus(4.25, .5, V(seat - .1, AXIS_Y, AXIS_Z), App.Vector(1, 0, 0)).cut(
        shell.fuse(box(seat, seat + 3, 5, 25, -5, 12)))
    washer = cyl(12.0, WALL_IN, WALL_IN + WASHER).cut(cyl(8.2, WALL_IN - 1, WALL_IN + 2))
    nut = hexagon(10.0, WALL_IN + WASHER, WALL_IN + WASHER + 2.5, across=11.4).cut(cyl(8.02, WALL_IN - 1, 6))
    potting = cyl(6.1, seat + 6.4, seat + 7.4)
    return {'body': (shell, 'nickel'), 'insert': (insert, 'black'), 'contacts': (Part.makeCompound(contacts), 'gold'),
            'seal': (ring, 'rubber'), 'washer': (washer, 'steel'), 'nut': (nut, 'nickel'), 'potting': (potting, 'black')}


def solved(name, d=None):
    """Solid and centre line of a wire from accessories/wires.json (wire_shapes.py)."""
    w = json.loads((HERE / 'accessories' / 'wires.json').read_text(encoding='utf8'))[name]
    return wire([tuple(p) for p in w['nodes']], d or w['diameter'])


def m8_leads(at):
    """Six AWG26 leads (1.3 mm) soldered into the plated holes of P4, with the joints on the underside."""
    parts = {}
    for i, colour in enumerate(M8_WIRES):
        x, y = lead_hole(at, i)
        parts[f'lead {i + 1}'] = (solved(f'P4 {i + 1}')[0], colour)
        parts[f'joint {i + 1}'] = (Part.makeCylinder(.25, 2.8, V(x, y, -1.0)).fuse(
            Part.makeCone(.7, .3, .8, V(x, y, -.02), App.Vector(0, 0, -1))), 'nickel')
    return parts


def wall_cable(ref, colours):
    """3 mm round cable through a grommet in the y = 0 wall; single wires run from the jacket into the 51021."""
    hx, hz = CABLE_ENTRIES[ref]
    jacket = Part.makeCylinder(1.5, 25.3, V(hx, -25.2, hz), V(0, 1, 0))
    flange = [Part.makeCylinder(3.6, .9, V(hx, y, hz), V(0, 1, 0)) for y in (-3.55, -.36)]
    sleeve = Part.makeCylinder(CABLE_BORE / 2 - .02, 3.0, V(hx, -3.2, hz), V(0, 1, 0))
    grommet = sleeve.fuse(flange).cut(Part.makeCylinder(1.5, 6, V(hx, -4.5, hz), V(0, 1, 0)))
    parts = {'jacket': (jacket, 'rubber'), 'grommet': (grommet.removeSplitter(), 'silicone')}
    for i, colour in enumerate(colours):
        if colour:
            parts[f'wire {i + 1}'] = (solved(f'{ref} {i + 1}')[0], colour)
    return parts


# --------------------------------------------------------------------------------------------- antenna

def antenna_outline():
    """Radiator outline in the board frame after the corner cut."""
    u, v = ANT_CUT
    return [(ANT_AT[0] - p, ANT_AT[1] - q) for p, q in ((0, 0), (ANT_L, 0), (ANT_L, v), (u, v), (u, ANT_W), (0, ANT_W))]


def antenna():
    pts = [V(x, y, ANT_Z) for x, y in antenna_outline()]
    film = Part.Face(Part.makePolygon(pts + pts[:1])).extrude(App.Vector(0, 0, ANT_T))

    def pad(u, v, a, h):
        x, y = ANT_AT[0] - u, ANT_AT[1] - v
        return box(x - a, x + a, y - a, y + a, ANT_TOP, ANT_TOP + h)
    # Solder pads of core and shield, scaled from the photo
    feed = pad(13.6, 7.5, 1.0, .35).fuse([pad(17.2, 8.8, 1.2, .6), box(ANT_AT[0] - 16.2, ANT_AT[0] - 14.4, ANT_AT[1] - 8.4,
                                                                        ANT_AT[1] - 7.9, ANT_TOP, ANT_TOP + .5)])
    ux, uy = UFL
    plug = Part.makeCylinder(1.45, 1.1, V(ux, uy, 3.75)).fuse(box(ux - .8, ux + .8, uy, uy + 2.6, 4.0, 4.85))
    return {'radiator': (film, 'fpc'), 'feed': (feed, 'copper'), 'plug': (plug, 'gold'), 'coax': (solved('coax')[0], 'black')}


# ------------------------------------------------------------------------------------- small parts, outside

def screw(x, y):
    head = Part.makeCylinder(2.1, 1.5, V(x, y, TOP))
    head = head.makeFillet(.7, [e for e in head.Edges if abs(e.BoundBox.ZMin - TOP - 1.5) < 1e-6 and e.BoundBox.ZLength < 1e-6])
    cross = box(x - 1.15, x + 1.15, y - .22, y + .22, TOP + .75, TOP + 3).fuse(box(x - .22, x + .22, y - 1.15, y + 1.15, TOP + .75, TOP + 3))
    return head.fuse(Part.makeCylinder(1.1, 4.8, V(x, y, TOP - 4.8))).cut(cross)


def m8_plug():
    """Binder 77 3505 0000 50706 cable plug, mated: knurled ring, 26 mm moulded grip, 5.6 mm cable."""
    front = WALL_OUT - 8.5
    ring = cyl(10.8, front - 2.9, front - .3)
    ring = ring.cut(Part.makeCompound([cyl(.55, front - 4, front + 1, AXIS_Y + 5.45 * math.cos(math.radians(a)),
                                          AXIS_Z + 5.45 * math.sin(math.radians(a))) for a in range(0, 360, 12)]))
    neck = hexagon(9.0, front - 5.2, front - 2.9, across=9.8)
    grip = cyl(10.8, front - 31.2, front - 5.2)
    grip = grip.makeFillet(1.0, [e for e in grip.Edges if e.BoundBox.XLength < 1e-6])
    cable, _ = wire([(front - 30.5, AXIS_Y, AXIS_Z), (front - 45, AXIS_Y, AXIS_Z), (front - 62, AXIS_Y + 3, AXIS_Z - .5),
                     (front - 78, AXIS_Y + 11, AXIS_Z - 2)], 5.6)
    return {'ring': (ring.fuse(neck), 'nickel'), 'grip': (grip, 'rubber'), 'cable': (cable, 'black')}


def usb_cap(cy=14.743, cz=4.455):
    """Silicone dust cap: stem in the receptacle, flange on the outer wall, pull tab."""
    outer = 57.05
    flange = box(outer, outer + 1.4, cy - 6.2, cy + 6.2, cz - 3.2, cz + 3.2)
    flange = flange.makeFillet(2.6, [e for e in flange.Edges if e.BoundBox.XLength > 1.3])
    stem = box(50.9, outer, cy - 4.1, cy + 4.1, cz - 1.2, cz + 1.2)
    stem = stem.makeFillet(1.15, [e for e in stem.Edges if e.BoundBox.XLength > 2])
    tab = box(outer + .3, outer + 1.4, cy + 6.0, cy + 10.2, cz - 1.6, cz + 1.6)
    tab = tab.makeFillet(1.2, [e for e in tab.Edges if e.BoundBox.XLength > 1])
    return {'cap': (flange.fuse(stem).fuse(tab), 'silicone')}


def sd_nand():
    """8.0 x 6.0 x 0.8 mm LGA body on the footprint origin: laminate, mould, pin 1 dot."""
    def b(x0, x1, y0, y1, z0, z1):
        return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, y0, z0))
    dot = Part.makeCylinder(.32, .03, App.Vector(-2.4, 1.9, .775))
    pads = [b(s * 3.5 - .4, s * 3.5 + .4, y - .35, y + .35, 0, .02) for s in (-1, 1) for y in (1.905, .635, -.635, -1.905)]
    return {'pads': (Part.makeCompound(pads), 'gold'), 'laminate': (b(-4, 4, -3, 3, .02, .22), 'green'),
            'mould': (b(-4, 4, -3, 3, .22, .80).cut(dot), 'black'), 'dot': (dot, 'grey')}


# ---------------------------------------------------------------------------------------------- export

def coloured_step(parts, path):
    """Export the parts and give every solid its colour (FreeCAD's exportStep writes none)."""
    solids, colours = [], []
    for shape, colour in parts.values():
        for s in shape.Solids:
            solids.append(s)
            colours.append(colour)
    Part.makeCompound(solids).exportStep(str(path))
    text = path.read_text()
    ids = re.findall(r'^(#\d+)\s*=\s*MANIFOLD_SOLID_BREP', text, flags=re.M)
    assert len(ids) == len(colours), (path.name, len(ids), len(colours))
    context = re.search(r"SHAPE_REPRESENTATION\('',\([^)]*\),(#\d+)\)", text).group(1)
    n, lines, styled = max(int(i) for i in re.findall(r'^#(\d+)\s*=', text, flags=re.M)), [], []

    def add(entity):
        nonlocal n
        n += 1
        lines.append(f'#{n} = {entity};')
        return f'#{n}'
    styles = {}
    for name in dict.fromkeys(colours):
        c = add("COLOUR_RGB('',%s,%s,%s)" % COLOUR[name])
        s = add(f"FILL_AREA_STYLE('',({add(chr(70) + 'ILL_AREA_STYLE_COLOUR' + chr(40) + chr(39) * 2 + ',' + c + ')')}))")
        side = add(f"SURFACE_SIDE_STYLE('',({add(f'SURFACE_STYLE_FILL_AREA({s})')}))")
        styles[name] = add(f"PRESENTATION_STYLE_ASSIGNMENT(({add(f'SURFACE_STYLE_USAGE(.BOTH.,{side})')}))")
    for ref, name in zip(ids, colours):
        styled.append(add(f"STYLED_ITEM('color',({styles[name]}),{ref})"))
    add(f"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({','.join(styled)}),{context})")
    head, _ = text.rsplit('ENDSEC;\nEND-ISO-10303-21;', 1)
    path.write_text(head + '\n'.join(lines) + '\nENDSEC;\nEND-ISO-10303-21;\n', newline='\n')
    print(path.name, len(solids), 'solids', flush=True)


def build():
    """All accessory groups as {file name: {part: (shape, colour)}}."""
    at = bom()
    return {
        'm8-socket': m8_socket(),
        'p4-harness': m8_leads(at['P4']),
        'p1-harness': {'housing': (housing(at['P1'], 5), 'ivory'), **wall_cable('P1', P1_WIRES)},
        'p2-harness': {'housing': (housing(at['P2'], 5), 'ivory'), **wall_cable('P2', P2_WIRES)},
        'antenna': antenna(),
        'screws': {ref: (screw(*at[ref][:2]), 'steel') for ref in ('H1', 'H2')},
        'm8-plug': m8_plug(),
        'usb-cap': usb_cap(),
    }


def fine_mesh(parts, path):
    """OBJ in metres with one group per colour and round shapes finer than KiCad's GLB export (for Blender)."""
    lines, offset = [], 1
    for colour in dict.fromkeys(c for _, c in parts.values()):
        lines.append(f'o {path.stem}|{colour}')
        for shape in (s for s, c in parts.values() if c == colour):
            points, facets = shape.tessellate(.006)
            lines += [f'v {p.x / 1000:.8f} {p.y / 1000:.8f} {p.z / 1000:.8f}' for p in points]
            lines += [f'f {a + offset} {b + offset} {c + offset}' for a, b, c in facets]
            offset += len(points)
    path.write_text('\n'.join(lines) + '\n')
    print(path.name, flush=True)


def main():
    if 'PCB_V1_MESH' in os.environ:      # called by tools/render_blender.py
        groups = build()
        for name in ('m8-socket', 'screws'):      # turned metal parts; FreeCAD crashes on the swept wires
            fine_mesh(groups[name], Path(os.environ['PCB_V1_MESH']) / f'{name}.obj')
        print('meshes complete', flush=True)
        return
    out = HERE / 'accessories'
    out.mkdir(exist_ok=True)
    for name, parts in build().items():
        coloured_step(parts, out / f'{name}.step')
    coloured_step(sd_nand(), HERE / 'sd_nand.step')


# carrier_fit.py sets the flag before importing this module, because freecadcmd also runs scripts as modules.
if not getattr(App, '_accessories_ran', False):
    App._accessories_ran = True
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print('FAILED', flush=True)
