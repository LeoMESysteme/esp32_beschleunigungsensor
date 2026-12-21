"""Blender side of render_blender.py: builds the scene from the GLB exports and renders views.

Run by render_blender.py as: blender -b --factory-startup -P blender_scene.py -- GLB_DIR OUT_DIR SAMPLES [view ...]
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
GLB, OUT, SAMPLES, WANTED = Path(args[0]), Path(args[1]), int(args[2]), args[3:]
STACK_GAP = 0.0015  # mated height of the DF40 pair in metres (assign_models.STACK_GAP)
# Tracks under the solder mask: the mask follows the copper relief. A top-down map of each copper
# layer drives a bump of RELIEF height on the mask, and the mask over copper is a little lighter and
# glossier, as on real black boards. RELIEF_PX sets the map resolution, RELIEF_BLUR the soft shoulder.
RELIEF, RELIEF_PX, RELIEF_BLUR = 25e-6, 60, 2.5  # m, pixels per mm, pixels
MASK, MASK_CU = (0.012, 0.013, 0.014, 1), (0.055, 0.05, 0.042, 1)  # mask colour, mask over copper

# name: (parts shown, azimuth, elevation, zoom, flip, size, f-stop, extra)
# parts: c carrier, v daughterboard, s spacers, e enclosure base, l enclosure lid,
# C and V the bare carrier and daughterboard without solder mask and parts (routing views)
# extra: target (board coordinates to aim at), beside (daughterboard next to the carrier)
W, H = 2400, 1500  # 16:10 at 2400 px; the daughterboard views use 1950 x 1500
VIEWS = {
    "assembly-front": ("cvs", -38, 32, 1.5, False, (W, H), 40, {}),
    "carrier-front": ("c", -38, 32, 1.5, False, (W, H), 40, {}),
    "assembly-rear": ("cvs", 142, 32, 1.5, False, (W, H), 40, {}),
    "assembly-top": ("cvs", -90, 89, 1.3, False, (W, H), 64, {}),
    "carrier-bottom": ("c", -90, 89, 1.3, True, (W, H), 64, {}),
    "enclosure-open": ("cvse", -38, 38, 1.4, False, (W, H), 40, {}),
    "enclosure-closed": ("cvsel", -38, 30, 1.4, False, (W, H), 40, {}),
    "vibration": ("v", -20, 40, 1.3, False, (1950, H), 32, {}),
    "vibration-bottom": ("v", -20, 40, 1.3, True, (1950, H), 32, {}),
    "j1-detail": ("c", -35, 40, 3.6, False, (W, H), 22, {"target": (14.8, 14.8)}),
    "logo": ("v", -25, 30, 2.9, False, (W, H), 22, {"target": (13.0, 21.0)}),
    "layout-top": ("CV", -90, 89, 1.5, False, (W, H), 64, {"beside": True}),
    "layout-bottom": ("CV", -90, 89, 1.5, True, (W, H), 64, {"beside": True}),
}
KIND = {}  # material name: copper, silk, mask, fr4 or part



def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load(name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(GLB / f"{name}.glb"))
    objs = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    for o in objs:
        if o.parent is None:
            o.parent = root
    return root, [o for o in objs if o.type == "MESH"]


def bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def principled(mat):
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat and mat.use_nodes else None


def setp(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def restyle(mat, seen):
    """Replace KiCad's flat colours by physical materials, keyed on the exported colour."""
    if mat is None or mat.name in seen:
        return
    seen.add(mat.name)
    p = principled(mat)
    if p is None:
        return
    KIND[mat.name] = "part"
    r, g, b, _ = p.inputs["Base Color"].default_value
    a = p.inputs["Alpha"].default_value  # KiCad exports the mask with alpha 0.83
    metal = p.inputs["Metallic"].default_value
    mat.blend_method = "OPAQUE" if hasattr(mat, "blend_method") else None
    setp(p, "Alpha", 1.0)
    # KiCad exports exposed copper as grey or yellow metal: the boards are ENIG, so gold.
    if metal > 0.5 and ((abs(r - 0.70) < 0.02 and abs(g - 0.61) < 0.02 and b < 0.02) or (abs(r - 0.5) < 0.01 and abs(g - 0.5) < 0.01)):
        setp(p, "Base Color", (1.0, 0.76, 0.34, 1)); setp(p, "Metallic", 1.0); setp(p, "Roughness", 0.32)
        KIND[mat.name] = "copper"
    elif r > 0.95 and g > 0.95 and b > 0.95:  # silkscreen
        setp(p, "Base Color", (0.92, 0.92, 0.9, 1)); setp(p, "Roughness", 0.55); setp(p, "Specular IOR Level", 0.3)
        KIND[mat.name] = "silk"
    elif r < 0.05 and abs(r - g) < 0.005 and a < 0.9:  # solder mask, black and glossy
        setp(p, "Base Color", MASK); setp(p, "Roughness", 0.22)
        setp(p, "Coat Weight", 0.6); setp(p, "Coat Roughness", 0.08)
        KIND[mat.name] = "mask"
    elif abs(r - 0.427) < 0.01 and abs(g - 0.455) < 0.01:  # FR4 board edge
        setp(p, "Base Color", (0.28, 0.25, 0.14, 1)); setp(p, "Roughness", 0.7)
        KIND[mat.name] = "fr4"
    else:
        lum = (r + g + b) / 3
        neutral = max(r, g, b) - min(r, g, b) < 0.15
        if lum > 0.4 and neutral:  # tin terminals, pins, shields
            setp(p, "Metallic", 0.9); setp(p, "Roughness", 0.3)
        else:  # plastic and ceramic bodies
            setp(p, "Roughness", 0.45); setp(p, "Specular IOR Level", 0.4)


def plastic(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = principled(m)
    setp(p, "Base Color", colour); setp(p, "Roughness", 0.5); setp(p, "Specular IOR Level", 0.4)
    return m


def world(hdri):
    w = bpy.data.worlds.new("studio")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(hdri))
    # Lighting and reflections: the studio HDRI lifted by a bright grey dome, so that flat metal
    # (ENIG pads, the logo) never mirrors the HDRI's dark areas. The camera sees plain grey.
    light = nt.nodes.new("ShaderNodeBackground"); light.inputs["Strength"].default_value = 1.0
    dome = nt.nodes.new("ShaderNodeBackground"); dome.inputs["Color"].default_value = (0.85, 0.86, 0.9, 1)
    dome.inputs["Strength"].default_value = 0.8
    add = nt.nodes.new("ShaderNodeAddShader")
    back = nt.nodes.new("ShaderNodeBackground"); back.inputs["Color"].default_value = (0.78, 0.79, 0.82, 1)
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(env.outputs["Color"], light.inputs["Color"])
    nt.links.new(light.outputs[0], add.inputs[0])
    nt.links.new(dome.outputs[0], add.inputs[1])
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(add.outputs[0], mix.inputs[1])
    nt.links.new(back.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


def kind(o):
    kinds = {KIND.get(sl.material.name) for sl in o.material_slots if sl.material}
    return kinds.pop() if len(kinds) == 1 else "part"


def copper_relief(root, layers, scratch):
    """Give the solder mask of one board the relief and tint of the copper under it.

    Renders each copper side top-down (orthographic, emission, the board body as holdout so
    the other side stays hidden) into a map, maps it onto the mask by UV coordinates taken
    from the same view, and drives the mask's bump and colour with it."""
    s = bpy.context.scene
    copper = [o for o in layers if kind(o) == "copper"]
    body = [o for o in layers if kind(o) == "fr4"]
    masks = [o for o in layers if kind(o) == "mask"]
    if not copper or not masks:
        return
    centre_z = sum(bbox(body)[k].z for k in (0, 1)) / 2
    white = bpy.data.materials.new("relief map")
    white.use_nodes = True
    nt = white.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    cam = bpy.data.objects.new("relief cam", bpy.data.cameras.new("relief cam"))
    s.collection.objects.link(cam)
    hidden = {o: o.hide_render for o in s.objects}
    for o in s.objects:
        o.hide_render = o not in copper + body
    for o in body:
        o.is_holdout = True
    layer = s.view_layers[0]
    saved = (layer.material_override, s.camera, s.render.film_transparent, s.view_settings.view_transform,
             s.view_settings.look, s.render.image_settings.file_format)
    layer.material_override = white
    s.camera = cam
    s.render.film_transparent = True
    s.view_settings.view_transform, s.view_settings.look = "Standard", "None"
    for mask in masks:
        top = bbox([mask])[0].z > centre_z
        lo, hi = bbox([mask])
        w, h = hi.x - lo.x, hi.y - lo.y
        setup_render(round(w * 1000 * RELIEF_PX), round(h * 1000 * RELIEF_PX))
        s.render.image_settings.file_format = "PNG"
        s.view_settings.view_transform, s.view_settings.look = "Standard", "None"
        s.cycles.samples, s.cycles.use_denoising, s.cycles.filter_width = 16, False, RELIEF_BLUR
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = max(w, h)
        cam.data.clip_start, cam.data.clip_end = 1e-4, 1.0
        # Top: looking down, image right = +x, up = +y. Bottom: looking up, right = +x, up = -y.
        cam.location = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z + 0.01 if top else lo.z - 0.01)
        cam.rotation_euler = (0, 0, 0) if top else (math.pi, 0, 0)
        path = scratch / f"relief-{root.name}-{'top' if top else 'bottom'}.png"
        s.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(path))
        img.colorspace_settings.name = "Non-Color"
        uv = mask.data.uv_layers.new(name="relief")
        mw = mask.matrix_world
        for loop in mask.data.loops:
            p = mw @ mask.data.vertices[loop.vertex_index].co
            uv.data[loop.index].uv = ((p.x - lo.x) / w, (p.y - lo.y) / h if top else (hi.y - p.y) / h)
        mat = mask.active_material.copy()
        mask.active_material = mat
        KIND[mat.name] = "mask"
        nt = mat.node_tree
        p = principled(mat)
        tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.interpolation = "Cubic"
        tex.extension = "EXTEND"
        coords = nt.nodes.new("ShaderNodeUVMap"); coords.uv_map = "relief"
        nt.links.new(coords.outputs["UV"], tex.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = RELIEF
        bump.inputs["Strength"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], bump.inputs["Height"])
        for name in ("Normal", "Coat Normal"):
            if name in p.inputs:
                nt.links.new(bump.outputs["Normal"], p.inputs[name])
        tint = nt.nodes.new("ShaderNodeMix"); tint.data_type = "RGBA"
        tint.inputs["A"].default_value, tint.inputs["B"].default_value = MASK, MASK_CU
        nt.links.new(tex.outputs["Color"], tint.inputs["Factor"])
        nt.links.new(tint.outputs["Result"], p.inputs["Base Color"])
        gloss = nt.nodes.new("ShaderNodeMapRange")
        gloss.inputs["To Min"].default_value, gloss.inputs["To Max"].default_value = 0.22, 0.14
        nt.links.new(tex.outputs["Color"], gloss.inputs["Value"])
        nt.links.new(gloss.outputs["Result"], p.inputs["Roughness"])
    for o, v in hidden.items():
        o.hide_render = v
    for o in body:
        o.is_holdout = False
    (layer.material_override, s.camera, s.render.film_transparent, s.view_settings.view_transform,
     s.view_settings.look, s.render.image_settings.file_format) = saved
    bpy.data.objects.remove(cam)


def setup_render(w, h):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = SAMPLES
    s.cycles.filter_width = 1.5
    s.cycles.use_denoising = True
    s.cycles.denoiser = "OPENIMAGEDENOISE"
    s.cycles.max_bounces = 8
    s.render.resolution_x, s.render.resolution_y = w, h
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 92
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"


def main():
    clear()
    s = bpy.context.scene
    blender_dir = Path(bpy.app.binary_path).parent
    hdri = next(blender_dir.glob("*/datafiles/studiolights/world/studio.exr"))
    world(hdri)
    seen = set()
    roots, meshes = {}, {}
    for name in ("carrier", "vibration", "accessories"):
        roots[name], meshes[name] = load(name)
        for o in meshes[name]:
            for slot in o.material_slots:
                restyle(slot.material, seen)
    bpy.context.view_layer.update()

    # Board bodies: the meshes with the FR4 edge colour. Stack the daughterboard on the carrier.
    def body(objs):
        return [o for o in objs if any(abs(principled(sl.material).inputs["Base Color"].default_value[0] - 0.28) < 0.01
                                       for sl in o.material_slots if principled(sl.material))]
    c_lo, c_hi = bbox(body(meshes["carrier"]) or meshes["carrier"])
    v_lo, _ = bbox(body(meshes["vibration"]) or meshes["vibration"])
    # Board layers (copper, mask, silkscreen, body) are the meshes directly under the GLB root;
    # parts sit under one empty per reference.
    layers = {n: [o for o in meshes[n] if o.parent and o.parent.parent == roots[n]] for n in ("carrier", "vibration")}
    for n in ("carrier", "vibration"):
        copper_relief(roots[n], layers[n], GLB)
    roots["vibration"].location.z += c_hi.z + STACK_GAP - v_lo.z
    stacked = roots["vibration"].location.copy()
    bpy.context.view_layer.update()

    # Accessories: small parts are spacers, large ones the enclosure; the lid is the highest.
    spacers, case = [], []
    for o in meshes["accessories"]:
        lo, hi = bbox([o])
        (spacers if (hi - lo).length < 0.01 else case).append(o)
    lid = max(case, key=lambda o: bbox([o])[1].z + bbox([o])[0].z) if case else None
    grey = plastic("case", (0.55, 0.57, 0.6, 1))
    metal = plastic("spacer", (0.8, 0.8, 0.8, 1)); setp(principled(metal), "Metallic", 1.0); setp(principled(metal), "Roughness", 0.25)
    for o in case:
        o.data.materials.clear(); o.data.materials.append(grey)
    for o in spacers:
        o.data.materials.clear(); o.data.materials.append(metal)
    # The Hirose DF40 models carry no colour; the DF40 housing is black (Hirose product photos).
    lcp = plastic("df40", (0.015, 0.015, 0.016, 1))
    def ancestors(o):
        while o.parent:
            o = o.parent
            yield o
    for o in meshes["carrier"] + meshes["vibration"]:
        if any(a.name.split(".")[0] == "J1" for a in ancestors(o)):
            o.data.materials.clear(); o.data.materials.append(lcp)
    groups = {"c": meshes["carrier"], "v": meshes["vibration"], "s": spacers,
              "e": [o for o in case if o is not lid], "l": [lid] if lid else [],
              "C": [o for o in layers["carrier"] if kind(o) != "mask"],
              "V": [o for o in layers["vibration"] if kind(o) != "mask"]}
    # Routing views show the laminate dark, so that the gold copper stands out without the mask.
    bodies = {o: o.data.materials[0] for n in layers for o in layers[n] if kind(o) == "fr4"}
    laminate = plastic("laminate", (0.03, 0.05, 0.06, 1)); setp(principled(laminate), "Roughness", 0.6)

    # Floor and lights.
    bpy.ops.mesh.primitive_plane_add(size=3)
    floor = bpy.context.object
    floor.data.materials.append(plastic("floor", (0.8, 0.81, 0.84, 1)))
    sun = bpy.data.objects.new("key", bpy.data.lights.new("key", "SUN"))
    sun.data.energy = 2.0
    sun.data.angle = math.radians(12)
    sun.rotation_euler = Euler((math.radians(40), 0, math.radians(-60)))
    s.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    s.collection.objects.link(cam)
    s.camera = cam
    cam.data.lens = 70

    everything = [o for objs in groups.values() for o in objs]
    for name in WANTED or VIEWS:
        parts, az, el, zoom, flip, (w, h), fstop, extra = VIEWS[name]
        shown = [o for k in parts for o in groups[k]]
        for o in everything:
            o.hide_render = o not in shown
        # Bottom views turn the boards over instead of moving the camera under the floor.
        for r in roots.values():
            r.rotation_euler = Euler((math.pi if flip else 0, 0, 0))
        # Routing views lay the daughterboard flat beside the carrier, 4 mm right of the tab.
        roots["vibration"].location = (stacked.x + 0.0495, stacked.y, 0) if extra.get("beside") else stacked
        for o, m in bodies.items():
            o.data.materials[0] = laminate if extra.get("beside") else m
        bpy.context.view_layer.update()
        lo, hi = bbox(shown)
        floor.location = (0, 0, lo.z - 0.0002)
        centre = (lo + hi) / 2
        if "target" in extra:  # board coordinates in mm from the board origin (100, 80)
            tx, ty = extra["target"]
            centre = Vector((tx / 1000, -ty / 1000, lo.z + 0.0017))
        radius = (hi - lo).length / 2 / zoom
        setup_render(w, h)
        d = Vector((math.cos(math.radians(el)) * math.cos(math.radians(az)),
                    math.cos(math.radians(el)) * math.sin(math.radians(az)),
                    math.sin(math.radians(el))))
        fov = 2 * math.atan(18 / cam.data.lens * min(1, h / w))
        dist = radius / math.tan(fov / 2) * 1.05
        cam.location = centre + d * dist
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        cam.data.clip_start = dist / 100
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = dist
        cam.data.dof.aperture_fstop = fstop
        s.render.filepath = str(OUT / f"photo-{name}.jpg")
        bpy.ops.render.render(write_still=True)
        print("rendered", name, flush=True)


main()
