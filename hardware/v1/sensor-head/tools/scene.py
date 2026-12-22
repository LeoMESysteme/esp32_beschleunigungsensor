"""Blender side of render.py. Reuses materials, studio light and render settings of ../../tools/blender_scene.py."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / 'tools'), str(Path(__file__).resolve().parent)]
import blender_scene as B  # noqa: E402
import params as P  # noqa: E402

W, H = 2400, 1500
# parts, azimuth, elevation, distance in mm, target (head frame, mm), f-stop
MECH = ('base', 'stud', 'glue', 'pins', 'cap', 'clip', 'jacket', 'braid', 'strands', 'cores', 'stubs')
VIEWS = {
    'board': (('board',), -110, 58, 52, (0, 0, .4), 90),
    'head-open': (('board', 'head', 'ground', 'solder', *MECH), 228, 58, 92, (3.0, 0, 7.5), 90),
    'section': (('cut-board', 'cut-head', 'ground', 'cut-solder', *('cut-' + k for k in MECH)), -80, 11, 100, (4.5, 0, 3.2), 120),
}


def material(name, colour, metallic=0.0, rough=.4, alpha=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = B.principled(m)
    B.setp(p, 'Base Color', (*colour, 1)), B.setp(p, 'Metallic', metallic), B.setp(p, 'Roughness', rough), B.setp(p, 'Specular IOR Level', .45)
    if alpha is not None:
        B.setp(p, 'Transmission Weight', alpha), B.setp(p, 'IOR', 1.12)
    return m


def round_edge(o, radius=P.PCB_D / 2000):
    """KiCad exports the round outline as a coarse polygon: put more points on the true circle."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    mw, inv = o.matrix_world, o.matrix_world.inverted()
    dist = lambda v: math.hypot(*(mw @ v.co).xy)  # noqa: E731
    rim = [e for e in bm.edges if all(abs(dist(v) - radius) < 2e-5 for v in e.verts) and (mw @ e.verts[0].co - mw @ e.verts[1].co).xy.length > 1e-4]
    new = bmesh.ops.subdivide_edges(bm, edges=rim, cuts=7)['geom_inner']
    for v in (g for g in new if isinstance(g, bmesh.types.BMVert)):
        w = mw @ v.co
        k = radius / math.hypot(w.x, w.y)
        v.co = inv @ Vector((w.x * k, w.y * k, w.z))
    bm.to_mesh(o.data)
    bm.free()


# Colour of the cut faces: matt, so that the section plane reads at once. Other parts keep their own colour.
CUT = {'head': (.115, .15, .18), 'base': (.045, .055, .068), 'stud': (.014, .018, .024), 'clip': (.02, .025, .03), 'glue': (.75, .27, .01), 'cap': (.05, .30, .55)}


def face_cut(o, colour):
    """Give the faces in the plane y = 0 a matt material."""
    if colour is None:
        colour = B.principled(o.data.materials[0]).inputs['Base Color'].default_value[:3]
    name = 'cut ' + ' '.join(f'{v:.3f}' for v in colour)
    o.data.materials.append(bpy.data.materials.get(name) or material(name, colour, 0, .8))
    for f in o.data.polygons:
        if abs(f.normal.y) > .99 and abs(f.center.y) < 1e-6:
            f.material_index = 1


def halve(objects):
    """Copies cut at y = 0 with closed cut faces. The exported board is a set of closed meshes."""
    out = []
    for o in objects:
        ys = [(o.matrix_world @ v.co).y for v in o.data.vertices]
        if not ys or max(ys) < 0:
            continue
        c = o.copy()
        c.data = o.data.copy()
        bpy.context.scene.collection.objects.link(c)
        if min(ys) < 0:
            bm = bmesh.new()
            bm.from_mesh(c.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-9)
            inv = c.matrix_world.inverted()
            origin, normal = inv @ Vector((0, 0, 0)), (inv.to_3x3() @ Vector((0, -1, 0))).normalized()
            cut = bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=origin, plane_no=normal, clear_outer=True)['geom_cut']
            edges = [e for e in cut if isinstance(e, bmesh.types.BMEdge)]
            if edges:
                bmesh.ops.triangle_fill(bm, edges=edges, use_beauty=True)
            bm.to_mesh(c.data)
            bm.free()
        out.append(c)
    return out


def linear(c):
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)


def main():
    B.clear()
    mesh = B.GLB
    h = json.loads((mesh / 'heights.json').read_text())
    B.world(next(Path(bpy.app.binary_path).parent.glob('*/datafiles/studiolights/world/studio.exr')))
    metal = {'head': material('aluminium', (.80, .81, .83), 1, .30), 'base': material('magnet base', (.60, .60, .62), 1, .33), 'stud': material('stud', (.5, .5, .52), 1, .3), 'pins': material('dowel', (.7, .7, .72), 1, .2),
             'clip': material('clip', (.72, .72, .72), 1, .22), 'glue': material('glue', (.75, .42, .06), 0, .4), 'jacket': material('jacket', (.012, .012, .014), 0, .55),
             'braid': material('braid', (.85, .62, .40), 1, .35), 'strands': material('tinned copper', (.86, .80, .72), 1, .28),
             'cap': material('printed resin', (.62, .84, .95), 0, .15, .75)}
    groups = {}
    for f in sorted(mesh.glob('*.stl')):
        bpy.ops.wm.stl_import(filepath=str(f), global_scale=.001)
        o = bpy.context.selected_objects[0]
        stem = f.stem.removeprefix('cut-')
        kind = 'cores' if stem.startswith('core') else 'stubs' if stem.startswith('stub') else stem
        key = 'cut-' + kind if stem != f.stem else kind
        o.data.materials.clear()
        if kind in ('cores', 'stubs'):
            colour = stem.split('_')[1]
            o.data.materials.append(bpy.data.materials.get(colour) or material(colour, linear(P.WIRE_RGB[colour]), 0, .38))
        else:
            o.data.materials.append(metal[kind])
        if key != kind:
            face_cut(o, CUT.get(kind))
        B.smooth([o])
        groups.setdefault(key, []).append(o)
    root, board = B.load('board')
    seen = set()
    for o in board:
        for slot in o.material_slots:
            p = B.principled(slot.material)
            r, g, b, _ = p.inputs['Base Color'].default_value
            green = p.inputs['Alpha'].default_value < .95 and g > max(r, b)
            B.restyle(slot.material, seen)
            if green:
                B.setp(p, 'Coat Weight', .5), B.setp(p, 'Coat Roughness', .08), B.setp(p, 'Alpha', 1)
                B.KIND[slot.material.name] = 'mask'
    bpy.context.view_layer.update()
    body = [o for o in board if B.kind(o) == 'fr4']
    lo, hi = B.bbox(body)
    print('board', [round(1000 * v, 3) for v in (*lo, *hi)])
    groups['board'] = board
    for o in board:
        if B.kind(o) in ('fr4', 'mask', 'copper') and max(o.dimensions) > .9 * P.PCB_D / 1000:
            round_edge(o)
    B.MASK, B.MASK_CU = (.003, .060, .022, 1), (.012, .150, .055, 1)
    B.copper_relief(root, [o for o in board if o.parent and o.parent.parent == root], mesh)
    # Solder on the six wire pads
    for x, y in P.WIRE_PADS.values():
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=48, ring_count=24)
        o = bpy.context.object
        o.scale = (P.PAD_L / 2000 * .92, P.PAD_W / 2000 * .92, .00052)
        o.location = (x / 1000, -y / 1000, h['pcb_top'] / 1000)
        o.data.materials.append(metal['strands'])
        B.smooth([o])
        groups.setdefault('solder', []).append(o)
    bpy.context.view_layer.update()
    groups['cut-board'], groups['cut-solder'] = halve(board), halve(groups['solder'])
    # Cut face of the laminate as one plain rectangle: the exported body has too many holes to be closed edge by edge
    lo, hi = B.bbox(body)
    face = bpy.data.meshes.new('laminate cut')
    face.from_pydata([(x, -2e-6, z) for x, z in ((lo.x, lo.z), (hi.x, lo.z), (hi.x, hi.z), (lo.x, hi.z))], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new('laminate cut', face)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(material('laminate cut', (.10, .16, .035), 0, .8))
    o.parent, o.matrix_parent_inverse = root, root.matrix_world.inverted()
    groups['cut-board'].append(o)
    bpy.ops.mesh.primitive_plane_add(size=2)
    floor = bpy.context.object
    floor.data.materials.append(B.plastic('floor', (.62, .64, .67, 1)))
    bpy.ops.mesh.primitive_cylinder_add(radius=.034, depth=.004, vertices=256)
    ground = bpy.context.object
    ground.data.materials.append(material('machine', (.42, .43, .45), 1, .42))
    B.smooth([ground])
    ground.location = (.002, 0, -.00686 - .002)
    groups['ground'] = [ground]
    for loc, size, power in (((-.12, -.16, .22), .16, .32), ((.2, .05, .16), .12, .12)):
        light = bpy.data.lights.new('area', 'AREA')
        light.size, light.energy = size, power
        lamp = bpy.data.objects.new('area', light)
        lamp.location = loc
        lamp.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        bpy.context.scene.collection.objects.link(lamp)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam.data.lens = 85
    every = [o for g in groups.values() for o in g]
    for name in B.WANTED or VIEWS:
        parts, az, el, dist, target, stop = VIEWS[name]
        shown = [o for k in parts for o in groups[k]]
        for o in every:
            o.hide_render = o not in shown
        assembled = 'head' in parts or 'cut-head' in parts
        root.location.z += (h['floor'] + P.GLUE if assembled else 0) / 1000 - B.bbox(body)[0].z
        bpy.context.view_layer.update()
        floor.location = (0, 0, -.00686 - .0041 if assembled else -.0001)
        B.setup_render(W, H)
        d = Vector((math.cos(math.radians(el)) * math.cos(math.radians(az)), math.cos(math.radians(el)) * math.sin(math.radians(az)), math.sin(math.radians(el))))
        cam.location = Vector(target) / 1000 + d * dist / 1000
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        cam.data.clip_start = .001
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance, cam.data.dof.aperture_fstop = dist / 1000, stop
        bpy.context.scene.cycles.max_bounces, bpy.context.scene.cycles.transmission_bounces = 14, 10
        bpy.context.scene.render.filepath = str(B.OUT / f'{name}.jpg')
        bpy.ops.render.render(write_still=True)
        print('rendered', name, flush=True)


main()
