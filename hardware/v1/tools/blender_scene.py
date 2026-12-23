"""Blender side of render_blender.py: builds the scene from the GLB exports and renders views.

Run by render_blender.py as: blender -b --factory-startup -P blender_scene.py -- GLB_DIR OUT_DIR SAMPLES [view ...]
"""
import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
GLB, OUT, SAMPLES, WANTED = Path(args[0]), Path(args[1]), int(args[2]), args[3:]
# Tracks under the solder mask: the mask follows the copper relief. A top-down map of each copper
# layer drives a bump of RELIEF height on the mask, and the mask over copper is a little lighter and
# glossier, as on real black boards. RELIEF_PX sets the map resolution, RELIEF_BLUR the soft shoulder.
RELIEF, RELIEF_PX, RELIEF_BLUR = 25e-6, 60, 2.5  # m, pixels per mm, pixels
MASK, MASK_CU = (0.012, 0.013, 0.014, 1), (0.055, 0.05, 0.042, 1)  # mask colour, mask over copper

# name: (parts shown, azimuth, elevation, zoom, flip, size, f-stop, extra)
# parts: c carrier (SPI build), d carrier (DMS build), v daughterboard, s M8 socket, harnesses, antenna and screws,
# a antenna with coax only, m M8 socket only, p mated M8 cable plug, u USB cap, e enclosure base, l enclosure lid,
# C and V the bare carrier and daughterboard without solder mask and parts (routing views)
# extra: target (board coordinates to aim at, optional height in mm), bare (darkened laminate)
W, H = 2400, 1500  # 16:10 at 2400 px; the daughterboard views use 1950 x 1500
VIEWS = {
    "assembly-front": ("cs", 48, 38, 1.4, False, (W, H), 40, {"target": (24, 9, 4)}),
    "carrier-front": ("c", -38, 32, 1.5, False, (W, H), 40, {}),
    "assembly-rear": ("cs", 142, 32, 1.62, False, (W, H), 40, {}),
    "assembly-top": ("cs", -90, 89, 1.35, False, (W, H), 64, {}),
    "carrier-top": ("c", -90, 89, 1.3, False, (W, H), 64, {}),
    "carrier-dms-top": ("d", -90, 89, 1.3, False, (W, H), 64, {}),
    "carrier-bottom": ("c", -90, 89, 1.3, True, (W, H), 64, {}),
    "enclosure-open": ("cse", 140, 50, 1.22, False, (W, H), 40, {}),
    "enclosure-top": ("cse", -90, 89, 1.45, False, (W, H), 64, {}),
    "enclosure-floor": ("ame", -90, 89, 1.45, False, (W, H), 64, {}),
    "enclosure-closed": ("cselp", 128, 30, 1.75, False, (W, H), 40, {"target": (14, 12, 4)}),
    "enclosure-usb": ("csel", 28, 24, 2.3, False, (W, H), 40, {"target": (52, 12, 5)}),
    "enclosure-usb-cap": ("cselu", 28, 24, 2.3, False, (W, H), 40, {"target": (52, 12, 5)}),
    "m8-socket": ("cse", 203, 24, 5.0, False, (W, H), 60, {"target": (-6, 14.75, 4)}),
    "vibration": ("v", -20, 40, 1.3, False, (1950, H), 32, {}),
    "vibration-bottom": ("v", -20, 40, 1.3, True, (1950, H), 32, {}),
    "p4-detail": ("cs", 118, 42, 2.9, False, (W, H), 55, {"target": (10.5, 14.0, 6)}),
    "logo": ("v", -25, 30, 2.9, False, (W, H), 22, {"target": (13.0, 21.0)}),
    # Background of overview.svg (overview.py): free space around the case for the labels
    "overview": ("cse", -90, 73, 1.0, False, (W, H), 90, {"target": (25.5, 13.0, 2), "width": 114, "points": True, "nickel": 0.42}),
    "layout-top": ("C", -90, 89, 1.3, False, (W, H), 64, {"bare": True}),
    "layout-bottom": ("C", -90, 89, 1.3, True, (W, H), 64, {"bare": True}),
}
# Finish of the accessory colours in 3d/make_accessories.py (COLOUR, sRGB): colour, metallic, roughness, texture
ACCESSORY = {
    (0.72, 0.72, 0.70): ((0.80, 0.78, 0.74), 1.0, 0.24),   # nickel plating
    (0.90, 0.70, 0.25): ((1.00, 0.76, 0.34), 1.0, 0.25),   # gold plating
    (0.55, 0.56, 0.58): ((0.62, 0.62, 0.64), 1.0, 0.32),   # steel
    (0.05, 0.05, 0.05): ((0.012, 0.012, 0.013), 0.0, 0.38),
    (0.09, 0.09, 0.10): ((0.016, 0.016, 0.018), 0.0, 0.62),
    (0.88, 0.84, 0.72): ((0.80, 0.74, 0.58), 0.0, 0.42),   # PicoBlade housing
    (0.20, 0.21, 0.23): ((0.045, 0.048, 0.055), 0.0, 0.70),
    (0.10, 0.08, 0.06): ((0.018, 0.015, 0.012), 0.0, 0.35),   # antenna film
    (0.70, 0.40, 0.20): ((0.95, 0.55, 0.36), 1.0, 0.35),
    (0.36, 0.18, 0.08): ((0.13, 0.045, 0.016), 0.0, 0.40),
    (0.93, 0.93, 0.93): ((0.82, 0.82, 0.80), 0.0, 0.40),
    (0.08, 0.25, 0.75): ((0.012, 0.075, 0.50), 0.0, 0.40),
    (0.48, 0.49, 0.50): ((0.24, 0.25, 0.26), 0.0, 0.40),
    (0.92, 0.42, 0.62): ((0.78, 0.18, 0.36), 0.0, 0.40),
    (0.75, 0.07, 0.06): ((0.50, 0.010, 0.008), 0.0, 0.40),
    (0.92, 0.76, 0.08): ((0.80, 0.50, 0.012), 0.0, 0.40),
    (0.10, 0.45, 0.16): ((0.015, 0.17, 0.03), 0.0, 0.40),
    (0.14, 0.14, 0.16): ((0.024, 0.024, 0.027), 0.0, 0.55),   # heat shrink
}
# Label targets of the overview: board x, y and height above the underside in mm
POINTS = {
    "P1": (31.9, 6.6, 7.3), "P1 cable": (33.1, -24.8, 6.2), "P2": (20.55, 6.7, 7.3), "P2 cable": (21.4, -24.8, 6.2),
    "P4 1": (14.9, 19.6, 1.6), "P4 6": (14.9, 9.6, 1.6), "P5": (23.0, 11.0, 4.1), "M8": (-8.0, 14.75, 7.7), "M8 left": (-11.2, 14.75, 2.9),
    "ANT": (17.9, 21.95, 1.6), "U12": (30.0, 27.0, 1.6), "U3": (42.0, 26.65, 2.4), "U2": (29.5, 14.8, 2.5),
    "XIAO": (43.0, 12.0, 5.6), "USB": (53.5, 14.75, 7.0), "case left": (-2.6, 32.0, 9.8), "case right": (57.1, 32.0, 9.8),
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


def accessory_colours():
    """COLOUR of 3d/make_accessories.py, read as text because that module needs FreeCAD."""
    text = (Path(__file__).resolve().parents[1] / "3d" / "make_accessories.py").read_text("utf8")
    return eval(re.search(r"^COLOUR = (\{.*?^\})", text, re.M | re.S).group(1))


COLOUR = accessory_colours()


def finish(mat, seen):
    """Physical material of an accessory part, found by its STEP colour."""
    if mat is None or mat.name in seen:
        return
    seen.add(mat.name)
    p = principled(mat)
    rgb = [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in p.inputs["Base Color"].default_value[:3]]
    key = min(ACCESSORY, key=lambda k: sum((a - b) ** 2 for a, b in zip(k, rgb)))
    assert max(abs(a - b) for a, b in zip(key, rgb)) < 0.03, (mat.name, rgb)
    colour, metallic, roughness = ACCESSORY[key]
    setp(p, "Base Color", (*colour, 1)); setp(p, "Metallic", metallic); setp(p, "Roughness", roughness)
    setp(p, "Alpha", 1.0); setp(p, "Specular IOR Level", 0.45)


def smooth(objs):
    """Round parts look round: smooth shading except at edges sharper than 35 degrees."""
    for o in objs:
        o.data.shade_smooth()
        o.data.set_sharp_from_angle(angle=math.radians(35))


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
        s.cycles.samples, s.cycles.use_denoising, s.cycles.filter_width = min(SAMPLES, 8), False, RELIEF_BLUR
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
    s.render.resolution_percentage = int(os.environ.get("RENDER_PERCENT", "100"))
    s.render.image_settings.file_format = "JPEG"
    s.render.image_settings.quality = 92
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"


def shade_socket(socket, factor):
    """Darken the nickel of the M8 socket outside the wall: it fades into the light ground of the overview."""
    for o in socket:
        if "|nickel" not in o.name:
            continue
        nt, p = o.data.materials[0].node_tree, principled(o.data.materials[0])
        for link in list(p.inputs["Base Color"].links):
            nt.links.remove(link)
        if factor == 1:
            continue
        base = p.inputs["Base Color"].default_value
        split, less, mix = (nt.nodes.new(f"ShaderNode{n}") for n in ("SeparateXYZ", "Math", "Mix"))
        less.operation, less.inputs[1].default_value, mix.data_type = "LESS_THAN", -0.0026, "RGBA"
        mix.inputs["A"].default_value, mix.inputs["B"].default_value = base, (*(c * factor for c in base[:3]), 1)
        nt.links.new(nt.nodes.new("ShaderNodeNewGeometry").outputs["Position"], split.inputs[0])
        nt.links.new(split.outputs["X"], less.inputs[0])
        nt.links.new(less.outputs[0], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], p.inputs["Base Color"])


def write_points(name, cam, top):
    """Picture positions (0 to 1, from the upper left) of POINTS."""
    from bpy_extras.object_utils import world_to_camera_view
    bpy.context.view_layer.update()
    found = {}
    for key, (x, y, z) in POINTS.items():
        p = world_to_camera_view(bpy.context.scene, cam, Vector((x / 1000, -y / 1000, top + (z - 1.6) / 1000)))
        found[key] = [round(p.x, 5), round(1 - p.y, 5)]
    (OUT / f"photo-{name}.json").write_text(json.dumps(found, indent=1), "utf8")


def main():
    clear()
    s = bpy.context.scene
    blender_dir = Path(bpy.app.binary_path).parent
    hdri = next(blender_dir.glob("*/datafiles/studiolights/world/studio.exr"))
    world(hdri)
    seen = set()
    roots, meshes = {}, {}
    for name in ("carrier", "dms", "vibration", "accessories"):
        roots[name], meshes[name] = load(name)
        for o in meshes[name]:
            for slot in o.material_slots:
                (finish if name == "accessories" else restyle)(slot.material, seen)
        if name == "accessories":
            smooth(meshes[name])
    bpy.context.view_layer.update()

    # Board layers (copper, mask, silkscreen, body) are the meshes directly under the GLB root;
    # parts sit under one empty per reference.
    layers = {n: [o for o in meshes[n] if o.parent and o.parent.parent == roots[n]] for n in ("carrier", "dms", "vibration")}
    for n in ("carrier", "dms", "vibration"):
        if any(n[0] in VIEWS[view][0] for view in WANTED or VIEWS):
            copper_relief(roots[n], layers[n], GLB)
    def by_ref(ref):
        """Accessory meshes of one assembly footprint: A1 inside, A2 enclosure, A3 M8 plug, A4 USB cap."""
        return sorted([o for o in meshes["accessories"] if o.parent.name.split(".")[0] == ref],
                      key=lambda o: o.parent.name)
    harness, plug, cap = by_ref("A1"), by_ref("A3"), by_ref("A4")
    # The socket and the screws come from finer OBJ meshes, placed on their coarse GLB version.
    antenna, socket = [harness[4]], []
    coarse = {"m8-socket": [harness[0]], "screws": [harness[5]]}
    for name, old in coarse.items():
        before = set(bpy.data.objects)
        bpy.ops.wm.obj_import(filepath=str(GLB / f"{name}.obj"), forward_axis="Y", up_axis="Z")
        new = [o for o in bpy.data.objects if o not in before]
        bpy.context.view_layer.update()
        shift = (bbox(old)[0] + bbox(old)[1] - bbox(new)[0] - bbox(new)[1]) / 2
        for o in new:
            o.location += shift
            colour, metallic, roughness = ACCESSORY[COLOUR[o.name.split("|")[1].split(".")[0]]]
            m = plastic(o.name, (*colour, 1))
            setp(principled(m), "Metallic", metallic); setp(principled(m), "Roughness", roughness)
            o.data.materials.clear()
            o.data.materials.append(m)
            o.parent = roots["accessories"]
        smooth(new)
        harness = [o for o in harness if o not in old] + new
        if name == "m8-socket":
            socket = new
        for o in old:
            o.hide_render = True
    case, lid, gasket = by_ref("A2")
    grey = plastic("case", (0.23, 0.24, 0.26, 1))
    for o in (case, lid):
        o.data.materials.clear()
        o.data.materials.append(grey)
    # One mesh holds the gasket and the four lid screws: the gasket is the part that spans the enclosure.
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = gasket
    gasket.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6)
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    sealing = list(bpy.context.selected_objects)
    rubber = plastic("gasket", (0.02, 0.02, 0.022, 1))
    steel = plastic("steel", (0.62, 0.62, 0.64, 1))
    setp(principled(steel), "Metallic", 1.0); setp(principled(steel), "Roughness", 0.3)
    for o in sealing:
        o.data.materials.clear()
        o.data.materials.append(rubber if max(o.dimensions) > 0.03 else steel)
    # The Hirose DF40 models carry no colour; the DF40 housing is black (Hirose product photos).
    lcp = plastic("df40", (0.015, 0.015, 0.016, 1))
    def ancestors(o):
        while o.parent:
            o = o.parent
            yield o
    for o in meshes["vibration"]:
        if any(a.name.split(".")[0] == "J1" for a in ancestors(o)):
            o.data.materials.clear(); o.data.materials.append(lcp)
    groups = {"c": meshes["carrier"], "d": meshes["dms"], "p": plug, "u": cap, "v": meshes["vibration"], "s": harness,
              "a": antenna, "m": socket, "e": [case], "l": [lid, *sealing],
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
        for o, m in bodies.items():
            o.data.materials[0] = laminate if extra.get("bare") else m
        shade_socket(socket, extra.get("nickel", 1))
        bpy.context.view_layer.update()
        lo, hi = bbox(shown)
        floor.location = (0, 0, lo.z - 0.0002)
        centre = (lo + hi) / 2
        if "target" in extra:  # board coordinates in mm from the board origin (100, 80)
            tx, ty, *height = extra["target"]
            centre = Vector((tx / 1000, -ty / 1000, height[0] / 1000 if height else lo.z + 0.0017))
        radius = (hi - lo).length / 2 / zoom
        setup_render(w, h)
        d = Vector((math.cos(math.radians(el)) * math.cos(math.radians(az)),
                    math.cos(math.radians(el)) * math.sin(math.radians(az)),
                    math.sin(math.radians(el))))
        fov = 2 * math.atan(18 / cam.data.lens * min(1, h / w))
        dist = radius / math.tan(fov / 2) * 1.05
        if "width" in extra:  # picture width in mm at the target
            dist = extra["width"] / 1000 / 2 * cam.data.lens / 18
        cam.location = centre + d * dist
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        cam.data.clip_start = dist / 100
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = dist
        cam.data.dof.aperture_fstop = fstop
        s.render.filepath = str(OUT / f"photo-{name}.jpg")
        bpy.ops.render.render(write_still=True)
        if extra.get("points"):
            write_points(name, cam, bbox([o for o in layers["carrier"] if kind(o) == "fr4"])[1].z)
        print("rendered", name, flush=True)


if __name__ == "__main__":  # sensor-head/tools/scene.py reuses the materials and the studio
    main()
