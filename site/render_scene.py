"""Blender side of render.py. Uses the scene, cameras and materials of hardware/v1/tools/blender_scene.py unchanged and only
replaces the moment of rendering: transparent background with a shadow, no depth of field, and for every picture the visible
outline of each part and the projection of the board plane, all from the same camera.

Run by render.py as: blender -b --factory-startup -P render_scene.py -- GLB_DIR OUT_DIR SAMPLES [view ...]
"""
import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "hardware/v1/tools/blender_scene.py"
WIDTH = json.loads(os.environ["SITE_WIDTHS"])          # picture width in pixels per view
BORDER = {name: (.1, .92, .08, .92) for name in ("carrier-top", "carrier-dms-top", "carrier-bottom", "layout-top", "layout-bottom")}
ONLY_SHAPES = os.environ.get("SITE_SHAPES") == "1"


def shoot(name, cam, shown, groups, floor):
    s = bpy.context.scene
    folder = Path(sys.argv[sys.argv.index("--") + 2])
    s.render.resolution_percentage = 100
    s.render.resolution_x, s.render.resolution_y = WIDTH[name], WIDTH[name] * 5 // 8
    cam.data.dof.use_dof = False
    bpy.context.view_layer.update()
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except TypeError:
            continue
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            s.cycles.device = "GPU"
            print("device", kind, [d.name for d in gpus], flush=True)
            break
    if not ONLY_SHAPES:
        s.render.film_transparent = True
        floor.is_shadow_catcher = True
        s.render.image_settings.file_format = "PNG"
        s.render.image_settings.color_mode = "RGBA"
        s.render.threads_mode, s.render.threads = "FIXED", int(os.environ.get("SITE_THREADS", "12"))
        if BORDER.get(name):                                # only the part of the picture with something in it
            s.render.use_border = True
            s.render.border_min_x, s.render.border_max_x, s.render.border_min_y, s.render.border_max_y = BORDER[name]
        s.render.filepath = str(folder / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        s.render.use_border = False
    shapes(name, cam, shown, groups, floor, folder)


def owner(o, groups):
    """Reference of a board part, or a name for the parts around the board. USB is the receptacle of the XIAO (U1)."""
    for key, label in (("e", "case"), ("l", "lid"), ("p", "plug"), ("u", "cap")):
        if o in groups[key]:
            return label
    if o in groups["s"]:
        at = groups["s"].index(o)
        return ("P4 cable", "P1 cable", "P2 cable", "antenna")[at] if at < 4 else o.name.split("|")[0]
    mesh, chain = o, []
    while o.parent:
        o = o.parent
        chain.append(o.name.split(".")[0])
    if len(chain) > 2 and chain[-3] == "U1" and min((mesh.matrix_world @ Vector(c)).x for c in mesh.bound_box) > .0495:
        return "USB"
    return chain[-3] if len(chain) > 2 else None        # mesh, [parts of the model], reference, board, file


def shapes(name, cam, shown, groups, floor, folder):
    """Every part in its own flat colour, one sample per pixel: the colours are numbers."""
    s, layer = bpy.context.scene, bpy.context.view_layer
    flat = bpy.data.materials.get("number") or bpy.data.materials.new("number")
    flat.use_nodes = True
    nt = flat.node_tree
    nt.nodes.clear()
    info, em, out = (nt.nodes.new(n) for n in ("ShaderNodeObjectInfo", "ShaderNodeEmission", "ShaderNodeOutputMaterial"))
    nt.links.new(info.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    names, found = [], {}
    for o in shown:
        label = owner(o, groups) or "board"
        if label not in found:
            names.append(label)
            found[label] = len(names)
        n = found[label]
        o.color = ((n % 16) * 17 / 255, (n // 16) * 17 / 255, 1, 1)
    keep = (s.cycles.samples, s.cycles.filter_width, s.cycles.use_denoising, s.view_settings.view_transform, s.view_settings.look, s.render.film_transparent,
            s.render.image_settings.file_format, s.render.resolution_x, s.render.resolution_y)
    s.cycles.samples, s.cycles.filter_width, s.cycles.use_denoising = 1, .01, False
    s.view_settings.view_transform, s.view_settings.look = "Raw", "None"
    s.render.film_transparent, s.render.image_settings.file_format = True, "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.resolution_x, s.render.resolution_y = 3200, 2000
    floor.hide_render = True
    layer.material_override = flat
    s.render.filepath = str(folder / f"{name}-numbers.png")
    bpy.ops.render.render(write_still=True)
    layer.material_override = None
    floor.hide_render = False
    (s.cycles.samples, s.cycles.filter_width, s.cycles.use_denoising, s.view_settings.view_transform, s.view_settings.look, s.render.film_transparent,
     s.render.image_settings.file_format, s.render.resolution_x, s.render.resolution_y) = keep
    # Board plane to picture: where the corners of the board's upper (or lower) face appear.
    body = [o for o in shown if o in groups["bodies"]]
    plane = {}
    if body:
        o = body[0]
        for top in (True, False):
            z = (max if top else min)(v.co.z for v in o.data.vertices)
            y = [v.co.y for v in o.data.vertices]
            plane["F" if top else "B"] = [[mm_x, mm_y, *project(s, cam, groups["matrix"](mm_x, mm_y, top))] for mm_x, mm_y in ((7, 0), (54, 0), (54, 29.5), (7, 29.5))]
    (folder / f"{name}.json").write_text(json.dumps({"names": names, "plane": plane}), "utf8")


def project(s, cam, point):
    p = world_to_camera_view(s, cam, point)
    return [round(p.x, 6), round(1 - p.y, 6)]


if os.name == "nt":                                     # other work on the PC goes first
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
text = TOOL.read_text("utf8")
old = "        bpy.ops.render.render(write_still=True)\n        if extra.get(\"points\"):"
assert text.count(old) == 1 and text.rstrip().endswith("\nmain()"), "blender_scene.py has changed, adapt render_scene.py"
text = text.replace(old, """        lowest = {top: (max if top else min)(p.z for o in bodies if o in shown for p in (o.matrix_world @ v.co for v in o.data.vertices)) for top in (True, False)} if any(o in shown for o in bodies) else {}
        face = lambda x, y, top: Vector((x / 1000, (y if flip else -y) / 1000, lowest[top != flip]))
        shoot(name, cam, shown, {**groups, "bodies": bodies, "matrix": face}, floor)
        if False:""")
text = text.rstrip()[:-len("main()")]
scope = {"__name__": "scene", "__file__": str(TOOL), "shoot": shoot}
exec(compile(text, str(TOOL), "exec"), scope)
if ONLY_SHAPES:
    scope["copper_relief"] = lambda *a: None
scope["RELIEF_PX"] = 100
scope["main"]()
