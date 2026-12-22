"""Parametric model of the metal head with board, cable, clip and potting: STEP files, drawing, fit and mass.

Runs with FreeCAD's python.exe. All dimensions come from params.py; the board comes from board/sensor-head.step.
Usage: "...\\FreeCAD 26.3\\bin\\python.exe" hardware/v1/sensor-head/tools/head.py [--stud 4.0] [--mesh <folder>]
Writes mechanics/head.step, clip.step, cap.step, assembly.step, drawing.svg, section.svg and verification/fit.json.
With another --stud than the default only the numbers are printed.
"""
import sys

# FreeCAD's start-up script deletes common names (math, json, Path) from the calling module, so it is imported first.
import FreeCAD as App
import Part
import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import params as P  # noqa: E402

HEAD = HERE.parent
V = App.Vector
RHO = {'aluminium': 2.70, 'stainless': 7.95, 'steel': 7.7, 'potting': 1.15, 'board': 1.9, 'copper': 8.96, 'pur': 1.2}   # g/cm3


def cyl(r, z0, z1, x=0, y=0):
    return Part.makeCylinder(r, z1 - z0, V(x, y, z0))


def hexagon(af, z0, z1, chamfer=0.0):
    """Flats on the x axis: the cable leaves through the middle of a flat."""
    r = af / math.sqrt(3)
    pts = [V(r * math.cos(math.radians(30 + 60 * k)), r * math.sin(math.radians(30 + 60 * k)), z0) for k in range(7)]
    s = Part.Face(Part.makePolygon(pts)).extrude(V(0, 0, z1 - z0))
    if chamfer:   # turned 30 degree corner chamfer at both ends
        ro = r + .01
        rf = af / 2 - .2
        dz = (ro - rf) * math.tan(math.radians(30))
        prof = [V(0, 0, z0), V(rf, 0, z0), V(ro, 0, z0 + dz), V(ro, 0, z1 - dz), V(rf, 0, z1), V(0, 0, z1), V(0, 0, z0)]
        s = s.common(Part.Face(Part.makePolygon(prof)).revolve(V(0, 0, 0), V(0, 0, 1), 360))
    return s


def tube(points, r):
    c = Part.BSplineCurve()
    c.interpolate([V(*p) for p in points])
    e = c.toShape()
    w = Part.Wire([e])
    prof = Part.Wire([Part.makeCircle(r, c.value(c.FirstParameter), c.tangent(c.FirstParameter)[0])])
    return w.makePipeShell([prof], True, True), e


CORE_ANGLE = {6: 330, 2: 30, 3: 90, 1: 270, 5: 150, 4: 210}     # assumed order in the cable, seen from the board
# Free bend between jacket and pad: (x, y, height above the board) of two support points per core
LANES = {6: ((2.3, 2.5, 2.35), (.6, 4.2, 1.6)), 2: ((1.6, 1.75, 3.55), (-1.4, 3.05, 2.6)), 3: ((1.6, .35, 4.25), (-1.6, 1.35, 3.3)),
         1: ((1.6, -.35, 2.45), (-1.6, -1.3, 2.75)), 5: ((1.6, -1.75, 3.55), (-1.4, -3.05, 2.6)), 4: ((2.3, -2.5, 2.4), (.2, -3.9, 2.05))}


def core_path(i, h):
    """Support points of one insulated core from inside the jacket to its solder pad."""
    (px, py), a, ring = P.WIRE_PADS[i], math.radians(CORE_ANGLE[i]), 1.25 * .98
    ys, zs = ring * math.cos(a), h['axis'] + ring * math.sin(a)
    side = .15 if i == 4 else 0      # soldered off centre, away from D3
    xe, ze = px + P.PAD_L / 2 + .25, h['pcb_top'] + P.CORE_D / 2 + .08
    return [(7.5, ys, zs), (6.0, ys, zs), (P.JACKET_END - .1, ys, zs)] + [(x, y, h['pcb_top'] + z) for x, y, z in LANES[i]] + [(xe + (.75 if i == 4 else .9), -py + side, ze + {4: .85, 6: .7}.get(i, .1)), (xe, -py + side, ze)]


def press_tool(top):
    """Presses the board on its rim. Feet only where the rim is free, open towards the cable, high enough to stand out of the head."""
    ring = lambda z0, z1: cyl(P.TOOL_RO, z0, z1).cut(cyl(P.TOOL_RI, z0 - 1, z1 + 1))  # noqa: E731
    feet = [Part.makeCylinder(P.TOOL_RO, P.TOOL_FOOT, V(0, 0, top), V(0, 0, 1), b - a) for a, b in P.TOOL_FEET]
    for f, (a, _) in zip(feet, P.TOOL_FEET):
        f.rotate(V(0, 0, 0), V(0, 0, 1), a)
    t = ring(top + P.TOOL_FOOT, top + P.TOOL_BODY)
    for f in feet:
        t = t.fuse(f.cut(cyl(P.TOOL_RI, top - 1, top + 4)))
    t = t.cut(Part.makeBox(20, P.TOOL_SLOT, P.TOOL_BODY - 1.5, V(0, -P.TOOL_SLOT / 2, top)))
    return t.fuse(cyl(P.TOOL_RO, top + P.TOOL_BODY, top + P.TOOL_BODY + 3).cut(cyl(2, top, top + 20))).removeSplitter()


def build(h):
    H, fl, top, ax = h['height'], h['floor'], h['pcb_top'], h['axis']
    s = {}
    # Head: hexagon, pocket, slot with round bottom, blind thread hole with flat bottom
    body = hexagon(P.AF, 0, H, .6)
    body = body.cut(cyl(P.POCKET / 2, fl, H + 1))
    slot = Part.makeBox(20, P.SLOT, H + 1 - ax, V(4, -P.SLOT / 2, ax)).fuse(Part.makeCylinder(P.SLOT / 2, 20, V(4, 0, ax), V(1, 0, 0)))
    slot = slot.fuse(cyl(P.POCKET / 2 - .01, fl + 1, H + 1)).removeSplitter() if False else slot
    body = body.cut(slot)
    # Rounded mouth where the cable leaves
    mouth = Part.makeCone(P.SLOT / 2 + .8, P.SLOT / 2, .8, V(P.AF / 2, 0, ax), V(-1, 0, 0))
    body = body.cut(mouth)
    hole = cyl(P.THREAD_MINOR / 2 + .1, -.01, h['hole'])
    hole = hole.fuse(Part.makeCone(P.COUNTERSINK / 2, P.THREAD_MINOR / 2, (P.COUNTERSINK - P.THREAD_MINOR) / 2, V(0, 0, 0)))
    pins = [(x, -y) for x, y in P.PINS.values()]
    for x, y in pins:
        hole = hole.fuse(cyl(P.PIN_D / 2, fl - P.PIN_DEPTH, fl + .01, x, y))
    body = body.cut(hole).removeSplitter()
    s['pins'] = Part.makeCompound([cyl(P.PIN_D / 2, fl - P.PIN_DEPTH, fl - P.PIN_DEPTH + P.PIN_LEN, x, y) for x, y in pins])
    s['tool'] = press_tool(top)
    s['head'] = body
    s['thread'] = cyl(P.THREAD_D / 2, .15, h['hole'] - P.THREAD_RUNOUT).cut(cyl(P.THREAD_MINOR / 2 + .1, 0, h['hole']))
    # Magnet base 080A27: envelope and stud only, the magnet inside is not documented
    s['base'] = hexagon(19.05, -6.86, 0, .5)
    s['stud'] = cyl(P.THREAD_D / 2 - .12, 0, h['stud'] - .4).fuse(Part.makeCone(P.THREAD_D / 2 - .12, P.THREAD_D / 2 - .52, .4, V(0, 0, h['stud'] - .4)))
    s['glue'] = cyl(P.PCB_D / 2, fl, fl + P.GLUE)
    # Board from KiCad
    b = Part.Shape()
    b.read(str(HEAD / 'board/sensor-head.step'))
    solids = b.Solids
    pcb = max(solids, key=lambda q: q.BoundBox.XLength)
    dz = fl + P.GLUE - pcb.BoundBox.ZMin
    solids = [q.translated(V(0, 0, dz)) for q in solids]
    pcb = max(solids, key=lambda q: q.BoundBox.XLength)
    s['pcb'] = pcb
    parts = [q for q in solids if q.BoundBox.XLength < 10]
    s['parts'] = Part.makeCompound(parts)
    # Cap over the sensor: air inside, so that no potting touches the package
    solid = Part.makeBox(P.CAP_X, P.CAP_Y, P.CAP_Z, V(-P.CAP_X / 2, -P.CAP_Y / 2, top))
    solid = solid.makeFillet(.35, [e for e in solid.Edges if e.BoundBox.ZMin > top + 1 or e.BoundBox.ZLength > 1])
    t = P.CAP_WALL
    s['cap'] = solid.cut(Part.makeBox(P.CAP_X - 2 * t, P.CAP_Y - 2 * t, P.CAP_Z - t, V(-P.CAP_X / 2 + t, -P.CAP_Y / 2 + t, top)))
    # Cable
    x0, x1 = P.JACKET_END, 34.0
    s['jacket'] = Part.makeCylinder(P.CABLE_D / 2, x1 - x0, V(x0, 0, ax), V(1, 0, 0)).cut(Part.makeCylinder(P.CABLE_D / 2 - .6, x1 - x0, V(x0, 0, ax), V(1, 0, 0)))
    s['braid'] = Part.makeCylinder(P.CABLE_D / 2 - .62, x1 - x0 - P.SHIELD_BACK, V(x0 + P.SHIELD_BACK, 0, ax), V(1, 0, 0)).cut(
        Part.makeCylinder(P.CABLE_D / 2 - .85, x1 - x0, V(x0, 0, ax), V(1, 0, 0)))
    angle, ring = CORE_ANGLE, 1.25 * .98
    cores, copper = {}, {}
    for i, (px, py) in P.WIRE_PADS.items():
        cores[i], _ = tube(core_path(i, h), P.CORE_D / 2 * .94)
        copper[i] = Part.makeCylinder(P.STRAND_D / 2, P.PAD_L + .25, V(px + P.PAD_L / 2 + .25, -py + (.15 if i == 4 else 0), top + P.STRAND_D / 2 + .05), V(-1, 0, 0))
    s['cores'], s['copper'] = cores, copper
    # Straight cores inside the visible cable
    s['stubs'] = {i: Part.makeCylinder(P.CORE_D / 2 * .94, x1 - 7.5, V(7.5, ring * math.cos(math.radians(d)), ax + ring * math.sin(math.radians(d))), V(1, 0, 0)) for i, d in angle.items()}
    # U clip: pushed over the jacket from above, bears on the pocket wall beside the slot
    zc = ax + P.CABLE_D / 2 + P.CLIP_TOP
    z0 = top + .3
    clip = Part.makeBox(P.CLIP_T, P.CLIP_W, zc - z0, V(P.CLIP_X, -P.CLIP_W / 2, z0))
    r = P.CLIP_NECK / 2
    clip = clip.cut(Part.makeCylinder(r, 3, V(P.CLIP_X - 1, 0, ax), V(1, 0, 0))).cut(Part.makeBox(3, 2 * r, ax - z0 + .1, V(P.CLIP_X - 1, -r, z0 - .1)))
    s['clip'] = clip
    # Potting: pocket and slot up to 0.2 mm below the rim, minus everything in it
    room = cyl(P.POCKET / 2, fl, H - P.FILL_BELOW_RIM)
    room = room.fuse(slot.common(Part.makeBox(P.AF / 2 - 4 - .8, 20, H - P.FILL_BELOW_RIM, V(4, -10, 0))))
    inner = [s['glue'], s['pcb'], solid, *parts, clip, Part.makeCylinder(P.CABLE_D / 2, x1 - x0, V(x0, 0, ax), V(1, 0, 0)), *cores.values(), *copper.values()]
    s['potting'] = room.cut(inner)
    s['slotted'] = slot
    return s


def fit(s, h):
    """Interference volumes and smallest distances. The clip squeezes the jacket on purpose."""
    hard = {'head': s['head'], 'board': s['pcb'], 'parts': s['parts'], 'clip': s['clip'], 'jacket': s['jacket'], 'cap': s['cap'], 'pins': s['pins']}
    hard.update({f'core {i}': c for i, c in s['cores'].items()})
    names, bad, near = list(hard), {}, {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if {a, b} in ({'board', 'parts'}, {'board', 'cap'}, {'head', 'pins'}):
                continue
            d = hard[a].distToShape(hard[b])[0]
            v = hard[a].common(hard[b]).Volume if d < 1e-4 else 0
            both = f'{a} / {b}'
            if v > 1e-3:
                bad[both] = round(v, 3)
            elif d < .6:
                near[both] = round(d, 2)
    copper = Part.makeCompound(list(s['copper'].values()))
    # The tool may sit off centre against the board and its parts, not against the pocket wall
    moved = [s['tool'].translated(V(P.TOOL_PLAY * math.cos(k * math.pi / 4), P.TOOL_PLAY * math.sin(k * math.pi / 4), 0)) for k in range(8)]
    loose = {k: hard[k] for k in ('parts', 'cap', 'jacket', *(f'core {i}' for i in s['cores']))} | {'soldered strands': copper}
    worst = {k: round(min(m.distToShape(q)[0] for m in moved), 2) for k, q in loose.items()}
    tool = {k: round(s['tool'].distToShape(q)[0], 2) for k, q in {**hard, 'soldered strands': copper}.items() if k not in ('board', 'clip')}
    clash = {k: round(s['tool'].common(q).Volume, 3) for k, q in {**hard, 'soldered strands': copper}.items() if k != 'clip'}
    foot = s['tool'].common(cyl(P.PCB_D / 2, h['pcb_top'], h['pcb_top'] + .1)).Volume / .1
    return {'press_tool': {'overlap_mm3': {k: v for k, v in clash.items() if v > .001}, 'distance_mm': tool, f'distance_with_play_{P.TOOL_PLAY}_mm': worst, 'contact_area_mm2': round(foot, 1)}, 'overlap_mm3': bad, 'closest_mm': dict(sorted(near.items(), key=lambda q: q[1])),
            'stud_to_hole_bottom_mm': round(h['hole'] - h['stud'], 2), 'web_mm': round(h['floor'] - h['hole'], 2),
            'board_to_pocket_wall_mm': (P.POCKET - P.PCB_D) / 2, 'wall_at_flats_mm': (P.AF - P.POCKET) / 2,
            'jacket_below_rim_mm': round(h['height'] - h['axis'] - P.CABLE_D / 2, 2), 'clip_below_rim_mm': round(h['height'] - s['clip'].BoundBox.ZMax, 2),
            'highest_core_below_rim_mm': round(h['height'] - max(c.optimalBoundingBox(True).ZMax for c in s['cores'].values()), 2)}


def physics(s, h):
    """Masses and stiffness estimates."""
    vol = lambda q: q.Volume / 1000  # noqa: E731
    parts = {'head, aluminium': vol(s['head']) * RHO['aluminium'], 'potting': vol(s['potting']) * RHO['potting'],
             'board and parts': vol(s['pcb']) * RHO['board'] + vol(s['parts']) * 2.5,
             'clip': vol(s['clip']) * RHO['stainless']}
    own = sum(parts.values())
    base = vol(s['base']) * RHO['steel']
    steel_head = own - parts['head, aluminium'] + vol(s['head']) * RHO['stainless']
    out = {'mass_g': {k: round(v, 2) for k, v in parts.items()}, 'head_complete_g': round(own, 1), 'head_in_stainless_g': round(steel_head, 1),
           'magnet_base_g_if_solid_steel': round(base, 1)}
    m = (own + base) / 1000
    out['lift_off_g'] = round(54 / m / 9.81)
    out['slip_g_at_mu_0.15'] = round(54 * .15 / m / 9.81)
    out['contact_stiffness_for_6_kHz_N_per_um'] = round((2 * math.pi * 6000) ** 2 * m * 1e-6, 1)
    # Board on its glue layer: spring-mass, epoxy modulus 1 to 3 GPa, Poisson 0.35
    A = math.pi * (P.PCB_D / 2000) ** 2
    mb = parts['board and parts'] / 1000 + .5 * parts['potting'] / 1000
    f = lambda k: round(math.sqrt(k / mb) / (2 * math.pi) / 1000)  # noqa: E731
    E, nu = 1e9, .35
    M = E * (1 - nu) / ((1 + nu) * (1 - 2 * nu))
    out['board_on_glue_kHz'] = {'soft epoxy 1 GPa, along Z': f(M * A / (P.GLUE / 1000)), 'soft epoxy 1 GPa, along X and Y': f(E / (2 * (1 + nu)) * A / (P.GLUE / 1000))}
    # Bending of a bare plate over a bubble, and of the whole board if only its rim were glued
    Ef, rho, nf = 20e9, 1900, .15
    D = Ef * (P.PCB_T / 1000) ** 3 / (12 * (1 - nf ** 2))
    ms = rho * P.PCB_T / 1000
    plate = lambda lam, r: round(lam / (2 * math.pi * (r / 1000) ** 2) * math.sqrt(D / ms) / 1000)  # noqa: E731
    out['board_bending_kHz'] = {'bubble 4 mm under the sensor, clamped edge': plate(10.22, 2), 'bubble 8 mm, clamped edge': plate(10.22, 4),
                                'glued at the rim only, bare board, simply supported': plate(4.94, 7)}
    load = 1.15e3 * (h['height'] - h['pcb_top']) / 1000
    out['board_bending_kHz']['glued at the rim only, carrying the potting as dead mass'] = round(4.94 / (2 * math.pi * .007 ** 2) * math.sqrt(D / (ms + load)) / 1000)
    # Warming by 60 K: aluminium 23 ppm/K, FR4 15 ppm/K
    g = E * 3 / (2 * (1 + nu))
    beta = math.sqrt(g / (P.GLUE / 1000) * (1 / (Ef * P.PCB_T / 1000) + 1 / (70e9 * h['floor'] / 1000)))
    out['warming_60K'] = {'free_strain_difference_ppm': round(8 * 60), 'edge_shear_MPa': round(8e-6 * 60 * g / (P.GLUE / 1000) / beta / 1e6, 1)}
    # Screw joint, 1.5 N m into aluminium
    F = 1.5 / (.2 * P.THREAD_D / 1000)
    eng = min(h['stud'], h['hole'] - P.THREAD_RUNOUT) - (P.COUNTERSINK - P.THREAD_D) / 2 - .4
    out['thread'] = {'engagement_mm': round(eng, 2), 'turns': round(eng / P.THREAD_PITCH, 1), 'preload_N_at_1.5_Nm': round(F),
                     'shear_MPa_in_head': round(F / (math.pi * P.THREAD_D * eng * .8), 0)}
    return out


def threaded(s, h):
    """Head and stud with a real 10-32 helix, for the pictures only. The STEP files keep the plain core hole."""
    p, rmin, rmaj = P.THREAD_PITCH, P.THREAD_MINOR / 2 + .1, P.THREAD_D / 2

    def ridge(r0, r1, z0, z1):      # 60 degree ridge from radius r0 outwards to r1
        helix = Part.makeHelix(p, z1 - z0, r0)
        helix.translate(V(0, 0, z0))
        w0, w1 = p * .44, p * .06
        prof = Part.makePolygon([V(r0 - .05, 0, z0 - w0), V(r1, 0, z0 - w1), V(r1, 0, z0 + w1), V(r0 - .05, 0, z0 + w0), V(r0 - .05, 0, z0 - w0)])
        return Part.Wire(helix.Edges).makePipeShell([prof], True, True)
    deep = h['hole'] - P.THREAD_RUNOUT
    body = s['head'].cut(ridge(rmin, rmaj, .1, deep - p / 2))
    tip = h['stud']
    limit = cyl(rmaj, 0, tip - .5).fuse(Part.makeCone(rmaj, rmin - .15, .5, V(0, 0, tip - .5)))
    stud = cyl(rmin - .12, 0, tip).fuse(ridge(rmin - .12, rmaj - .07, .1, tip)).common(limit)
    assert body.isValid() and stud.isValid() and body.isInside(V(.3, .3, h['floor'] - P.WEB / 2), 1e-4, True), 'thread model'
    return body, stud


# --------------------------------------------------------------------------------- drawing ----
INK, DIM = '#1c2733', '#00706c'
FILL = {'head': '#c3cad1', 'base': '#9aa4ae', 'stud': '#7d8893', 'glue': '#c98a1b', 'pcb': '#2f7d4f', 'parts': '#30363c', 'cap': '#8fd0ea', 'jacket': '#2b3036',
        'braid': '#b08d57', 'clip': '#5f6b76', 'potting': '#f3e4b8'}


class Svg:
    def __init__(self, w, h, title, sub):
        self.w, self.h = w, h
        self.o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Segoe UI, Arial, sans-serif"><defs>'
                  '<pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="#c3cad1"/><line x1="0" y1="0" x2="0" y2="7" stroke="#7f8b96" stroke-width="1.1"/></pattern>'
                  '<pattern id="hatch2" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect width="7" height="7" fill="#a9b2bb"/><line x1="0" y1="0" x2="0" y2="7" stroke="#6b7782" stroke-width="1.1"/></pattern></defs>',
                  f'<rect width="{w}" height="{h}" fill="#ffffff"/>']
        self.text(40, 40, title, 22, weight=600)
        self.text(40, 64, sub, 14, '#4a5866')

    def text(self, x, y, t, z=14, c=INK, a='start', weight=400, rot=0):
        r = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ''
        self.o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{z}" fill="{c}" text-anchor="{a}" font-weight="{weight}"{r}>{t}</text>')

    def line(self, x1, y1, x2, y2, c=INK, w=1.0, dash=''):
        self.o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{w}"' + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')

    def path(self, loops, fill, stroke=INK, w=1.0):
        d = ' '.join('M' + ' L'.join(f'{x:.2f},{y:.2f}' for x, y in q) + ' Z' for q in loops)
        self.o.append(f'<path d="{d}" fill="{fill}" fill-rule="evenodd" stroke="{stroke}" stroke-width="{w}" stroke-linejoin="round"/>')

    def arrow(self, x, y, dx, dy, c=DIM):
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        self.o.append(f'<path d="M{x:.1f},{y:.1f} L{x - 9 * dx + 3 * dy:.1f},{y - 9 * dy - 3 * dx:.1f} L{x - 9 * dx - 3 * dy:.1f},{y - 9 * dy + 3 * dx:.1f} Z" fill="{c}"/>')

    def dim_v(self, x, y1, y2, t, ext=None, side=-1):
        for y in (y1, y2):
            if ext is not None:
                self.line(ext, y, x + 6 * (1 if x > ext else -1), y, DIM, .7)
        self.line(x, y1, x, y2, DIM, 1)
        lo, hi = min(y1, y2), max(y1, y2)
        if hi - lo > 24:
            self.arrow(x, lo, 0, -1), self.arrow(x, hi, 0, 1)
        else:
            self.line(x, lo - 16, x, lo, DIM, 1), self.line(x, hi, x, hi + 16, DIM, 1)
            self.arrow(x, lo, 0, 1), self.arrow(x, hi, 0, -1)
        self.text(x + (8 if side > 0 else -8), (lo + hi) / 2 + 5, t, 14, DIM, 'start' if side > 0 else 'end')

    def dim_h(self, y, x1, x2, t, ext=None):
        for x in (x1, x2):
            if ext is not None:
                self.line(x, ext, x, y + 6 * (1 if y > ext else -1), DIM, .7)
        self.line(x1, y, x2, y, DIM, 1)
        self.arrow(min(x1, x2), y, -1, 0), self.arrow(max(x1, x2), y, 1, 0)
        self.text((x1 + x2) / 2, y - 6, t, 14, DIM, 'middle')

    def leader(self, x, y, tx, ty, t, a='start'):
        self.line(x, y, tx, ty - 5, '#4a5866', .9)
        self.o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="#4a5866"/>')
        self.text(tx + (6 if a == 'start' else -6), ty, t, 14, INK, a)

    def save(self, f):
        f.write_text('\n'.join(self.o) + '\n</svg>\n', encoding='utf8', newline='\n')


def cut(shape, axis='y', at=0.0):
    """Closed loops of the shape in the plane axis = at, as (x, z) or (x, y) points."""
    n = V(0, 1, 0) if axis == 'y' else V(0, 0, 1)
    loops = []
    for sol in (shape.Solids or [shape]):
        for w in sol.slice(n, at):
            pts = w.discretize(Deflection=.01) if w.Length > 0 else []
            if len(pts) > 2:
                loops.append([(p.x, p.z if axis == 'y' else p.y) for p in pts])
    return loops


def rgb(name):
    return '#%02x%02x%02x' % tuple(round(255 * v) for v in P.WIRE_RGB[name])


def draw_cut(d, s, X, Y, axis, at, base=True, clip_x=None):
    def loops(q):
        out = []
        for lp in cut(q, axis, at):
            out.append([(X(min(a, clip_x) if clip_x else a), Y(b)) for a, b in lp])
        return out
    if base and axis == 'y':
        d.path(loops(s['base']), 'url(#hatch2)', w=1.4)
    d.path(loops(s['potting']), FILL['potting'], '#b9a874', .8)
    d.path(loops(s['head']), 'url(#hatch)', w=1.6)
    if axis == 'y':
        d.path(loops(s['stud']), FILL['stud'], w=1)
        d.path(loops(s['glue']), FILL['glue'], 'none')
    d.path(loops(s['pcb']), FILL['pcb'], w=.9)
    d.path(loops(s['cap']), FILL['cap'], '#4b9fbe', .9)
    d.path(loops(s['parts']), FILL['parts'], 'none')
    d.path(loops(s['jacket']), FILL['jacket'], w=.8)
    d.path(loops(s['braid']), FILL['braid'], 'none')
    d.path(loops(s['clip']), FILL['clip'], w=.8)
    for grp in ('cores', 'stubs'):
        for i, q in s[grp].items():
            d.path(loops(q), rgb(P.CONTACTS[i][1]), '#5a646e', .8)
    for q in s['copper'].values():
        d.path(loops(q), '#c77b3b', 'none')


def section_svg(s, h, out):
    k = 33
    W, H = 1500, 960
    d = Svg(W, H, 'Sensor head on its magnet base, section through the cable axis', 'Cut from the 3D model, dimensions in mm. The inside of the magnet base is not documented. Cores beside the section plane are projected in dashed colour.')
    cx, zy = 640, 640
    X, Y = lambda x: cx + x * k, lambda z: zy - z * k  # noqa: E731
    right = 21.5
    d.o.append(f'<clipPath id="view"><rect x="0" y="80" width="{X(right):.0f}" height="{H}"/></clipPath><g clip-path="url(#view)">')
    d.o.append(f'<rect x="{X(-15):.0f}" y="{Y(-6.86):.0f}" width="{30 * k}" height="36" fill="#d9dee3"/>')
    d.o.append(f'<rect x="{X(-P.AF / 2):.1f}" y="{Y(h["height"]):.1f}" width="{P.AF * k:.1f}" height="{h["height"] * k:.1f}" fill="#e6eaed" stroke="#8b959e" stroke-width="1"/>')
    draw_cut(d, s, X, Y, 'y', 0.0)
    # Projected core centre lines: they rarely lie in the section plane
    for i in s['cores']:
        c = Part.BSplineCurve()
        c.interpolate([V(*p) for p in core_path(i, h)])
        pts = c.discretize(80)
        d.o.append(f'<polyline fill="none" stroke="{rgb(P.CONTACTS[i][1]) if i != 1 else "#8b959e"}" stroke-width="2.4" stroke-dasharray="7 4" points="' + ' '.join(f'{X(p.x):.1f},{Y(p.z):.1f}' for p in pts) + '"/>')
    d.o.append('</g>')
    d.line(X(0), Y(h['height']) - 26, X(0), Y(-6.86) + 52, '#5a646e', .9, '14 4 3 4')
    e = X(-P.AF / 2)
    d.dim_v(e - 40, Y(0), Y(h['height']), f'{h["height"]:g}', e)
    d.dim_v(e - 40, Y(-6.86), Y(0), '6.86', X(-19.05 / 2))
    d.dim_v(e - 100, Y(0), Y(h['floor']), f'{h["floor"]:g}', e)
    d.dim_v(e - 160, Y(0), Y(h['hole']), f'{h["hole"]:g}', e)
    d.dim_h(Y(h['height']) - 40, X(-8), X(8), f'Ø{P.POCKET:g} pocket', Y(h['height']))
    d.dim_h(Y(h['height']) - 78, X(-11), X(11), f'{P.AF:g} across flats', Y(h['height']))
    d.dim_h(Y(-6.86) + 74, X(-19.05 / 2), X(19.05 / 2), '19.05 across flats', Y(-6.86) + 36)
    d.dim_v(X(19.6), Y(h['axis'] - 2.8), Y(h['axis'] + 2.8), 'Ø5.6', X(17), 1)
    tx = X(13.2)
    for (x, z), ty, t in (((9.4, 1.2), Y(1.3), 'Head, aluminium EN AW-6082'), ((6.4, h['floor'] + .05), Y(3.2), f'Hard epoxy, {P.GLUE} mm'),
                          ((6.6, h['floor'] + .6), Y(5.0), f'Board Ø{P.PCB_D:g} x {P.PCB_T:g}, bottom without parts'),
                          ((1.9, 2.0), Y(-.6), f'Stud 10-32, {h["stud"]:g} long (estimate, measure)'), ((7, -3.4), Y(-3.2), 'Magnet base PCB 080A27')):
        d.leader(X(x), Y(z), tx, ty, t)
    d.leader(X(P.CLIP_X + .5), Y(h['axis'] + P.CABLE_D / 2 + .3), X(9.5), Y(h['height']) - 18, 'U clip over the jacket')
    d.leader(X(-.6), Y(h['pcb_top'] + .5), e - 14, Y(h['height']) - 46, 'IIS3DWB under a cap with air', 'end')
    d.leader(X(-5.5), Y(h['pcb_top'] + 4.6), e - 14, Y(h['height']) - 16, 'Potting, 0.2 below the rim', 'end')
    d.save(out)


def drawing_svg(s, h, out):
    """Manufacturing drawing of the head: section, top view, bottom view."""
    k = 22
    W, H = 1500, 1000
    d = Svg(W, H, f'Head, hexagon {P.AF:g}, for the magnet base with 10-32 stud', f'EN AW-6082 T6. General tolerance ISO 2768-m, edges broken {P.EDGE}. Dimensions in mm. Draft, not released. Measure the stud before machining.')
    # Section
    cx, zy = 450, 480
    X, Y = lambda x: cx + x * k, lambda z: zy - z * k  # noqa: E731
    d.o.append(f'<rect x="{X(-P.AF / 2):.1f}" y="{Y(h["height"]):.1f}" width="{P.AF * k:.1f}" height="{h["height"] * k:.1f}" fill="#eef1f3" stroke="#8b959e" stroke-width="1"/>')
    for x in (-P.POCKET / 2, math.sqrt((P.POCKET / 2) ** 2 - (P.SLOT / 2) ** 2)):
        d.line(X(x), Y(h['floor'] if x < 0 else h['axis']), X(x), Y(h['height']), '#8b959e', 1)
    d.path([[(X(a), Y(b)) for a, b in lp] for lp in cut(s['head'], 'y')], 'url(#hatch)', w=1.8)
    for sx in (-1, 1):
        x = sx * P.THREAD_D / 2
        d.line(X(x), Y(0), X(x), Y(h['hole'] - P.THREAD_RUNOUT), INK, .8)
    d.line(X(-P.THREAD_D / 2), Y(h['hole'] - P.THREAD_RUNOUT), X(P.THREAD_D / 2), Y(h['hole'] - P.THREAD_RUNOUT), INK, .8)
    d.line(X(0), Y(h['height']) - 20, X(0), Y(0) + 26, '#5a646e', .9, '14 4 3 4')
    d.line(X(5), Y(h['axis']), X(14), Y(h['axis']), '#5a646e', .9, '14 4 3 4')
    e = X(-P.AF / 2)
    d.dim_v(e - 34, Y(0), Y(h['height']), f'{h["height"]:g} ±0.1', e)
    d.dim_v(e - 128, Y(0), Y(h['floor']), f'{h["floor"]:g} ±0.05', e)
    r = X(P.AF / 2)
    d.dim_v(r + 40, Y(0), Y(h['axis']), f'{h["axis"]:g}', r, 1)
    d.dim_h(Y(h['height']) - 38, X(-8), X(8), f'Ø{P.POCKET:g} +0.1', Y(h['height']))
    d.dim_v(X(-3.4), Y(0), Y(h['hole']), f'{h["hole"]:g}', X(-2.2))
    d.leader(X(1.9), Y(1.6), X(-4), Y(0) + 66, f'10-32 UNF-2B, full thread at least {h["hole"] - P.THREAD_RUNOUT:.1f} deep, thread milled,')
    d.text(X(-4) + 6, Y(0) + 84, f'hole {h["hole"]:g} deep with FLAT bottom, web {P.WEB:g} stays closed, entry 90° x Ø{P.COUNTERSINK:g}', 14)
    d.text(X(-11), Y(0) + 118, 'A   Seating face: flat within 0.01, Ra 0.8, square to the thread within 0.02', 14)
    d.text(X(-11), Y(0) + 138, 'B   Pocket floor: flat within 0.02, parallel to A within 0.03, Ra 1.6 for the glue', 14)
    d.text(X(-11), Y(0) + 158, 'C   Slot mouth 45° x 0.8, no burrs: the cable bends here', 14)
    d.text(X(-9.4), Y(0) + 17, 'A', 14, DIM, weight=600), d.text(X(-6.6), Y(h['floor']) - 6, 'B', 14, DIM, weight=600), d.text(X(11.2), Y(h['axis'] - 2.6) + 14, 'C', 14, DIM, weight=600)
    # Top view: section just below the rim gives the true outline of pocket and slot
    tx, ty = 1130, 390
    XX, YY = lambda x: tx + x * k, lambda y: ty - y * k  # noqa: E731
    d.path([[(XX(a), YY(b)) for a, b in lp] for lp in cut(s['head'], 'z', h['axis'] + .5)], '#e3e7eb', w=1.8)
    d.o.append(f'<circle cx="{XX(0)}" cy="{YY(0)}" r="{P.POCKET / 2 * k:.1f}" fill="#f5f7f8" stroke="none"/>')
    d.path([[(XX(a), YY(b)) for a, b in lp] for lp in cut(s['head'], 'z', h['axis'] + .5)], 'none', w=1.8)
    d.o.append(f'<circle cx="{XX(0)}" cy="{YY(0)}" r="{P.THREAD_D / 2 * k:.1f}" fill="none" stroke="#5a646e" stroke-width="1" stroke-dasharray="6 4"/>')
    d.line(XX(-13), YY(0), XX(13.5), YY(0), '#5a646e', .9, '14 4 3 4'), d.line(XX(0), YY(-14), XX(0), YY(14), '#5a646e', .9, '14 4 3 4')
    d.dim_v(XX(P.AF / 2) + 40, YY(-P.SLOT / 2), YY(P.SLOT / 2), f'{P.SLOT:g} +0.1', XX(P.AF / 2), 1)
    d.dim_h(YY(-13) + 40, XX(-11), XX(11), f'{P.AF:g} -0.1', YY(-6.5))
    d.text(XX(-11), YY(12.2), 'From above', 15, INK, 'start', 600)
    for px, py in P.PINS.values():
        d.o.append(f'<circle cx="{XX(px):.1f}" cy="{YY(-py):.1f}" r="{P.PIN_D / 2 * k:.1f}" fill="#ffffff" stroke="{INK}" stroke-width="1.6"/>')
        d.line(XX(px) - 18, YY(-py), XX(px) + 18, YY(-py), '#5a646e', .8), d.line(XX(px), YY(-py) - 18, XX(px), YY(-py) + 18, '#5a646e', .8)
        d.text(XX(px) - 22, YY(-py) + 5, f'x {px:g}, y {-py:g}', 14, DIM, 'end')
        d.text(XX(px) + 18, YY(-py) - 10, 'D', 14, DIM, 'start', 600)
    d.text(X(-11), Y(0) + 178, f'D   2 x Ø{P.PIN_D:g} H7, {P.PIN_DEPTH:g} deep from B, place within 0.02: pins ISO 2338 1 m6 x 4, pressed in.', 14)
    d.text(X(-11), Y(0) + 198, '      No anodising in these holes: pin H1 (lower one) carries the ESD current into the head', 14)
    # Clip
    cx2, cz2 = 1050, 930
    U, Z = lambda y: cx2 + y * k, lambda z: cz2 - (z - h['pcb_top']) * k  # noqa: E731
    loops = []
    for w in s['clip'].slice(V(1, 0, 0), P.CLIP_X + .5):
        loops.append([(U(p.y), Z(p.z)) for p in w.discretize(Deflection=.01)])
    d.path(loops, FILL['clip'], w=1.4)
    bb = s['clip'].BoundBox
    d.dim_h(Z(bb.ZMax) - 16, U(-P.CLIP_W / 2), U(P.CLIP_W / 2), f'{P.CLIP_W:g}', Z(bb.ZMax))
    d.dim_v(U(P.CLIP_W / 2) + 34, Z(bb.ZMin), Z(bb.ZMax), f'{bb.ZLength:.1f}', U(P.CLIP_W / 2), 1)
    d.dim_h(Z(bb.ZMin) + 32, U(-P.CLIP_NECK / 2), U(P.CLIP_NECK / 2), f'{P.CLIP_NECK:g}', Z(bb.ZMin))
    d.text(U(P.CLIP_W / 2) + 110, Z(bb.ZMax) + 20, 'U clip', 15, weight=600)
    d.text(U(P.CLIP_W / 2) + 110, Z(bb.ZMax) + 42, f'1.4301 sheet, {P.CLIP_T:g} thick', 14)
    d.text(U(P.CLIP_W / 2) + 110, Z(bb.ZMax) + 62, 'laser cut, edges broken', 14)
    d.save(out)


def tool_svg(s, h, out):
    """Press tool: feet over the board from above, and a section through the cable axis."""
    k, top = 30, h['pcb_top']
    d = Svg(1500, 860, 'Tool for pressing the board into the glue', 'Printed or turned from plastic. Three feet touch only the free rim. The slot passes the soldered cable. Dimensions in mm, drawn from the 3D model.')
    cx, cy = 400, 480
    X, Y = lambda x: cx + x * k, lambda y: cy - y * k  # noqa: E731
    circle = lambda r, st, w=1.2, dash='', fill='none': d.o.append(f'<circle cx="{cx}" cy="{cy}" r="{r * k:.1f}" fill="{fill}" stroke="{st}" stroke-width="{w}"' + (f' stroke-dasharray="{dash}"' if dash else '') + '/>')  # noqa: E731
    circle(P.POCKET / 2, '#8b959e', 1.4, '8 5'), circle(P.PCB_D / 2, '#2f7d4f', 1.6, '', '#e9f2ec')
    for q in s['parts'].Solids:
        b = q.BoundBox
        d.o.append(f'<rect x="{X(b.XMin):.1f}" y="{Y(b.YMax):.1f}" width="{b.XLength * k:.1f}" height="{b.YLength * k:.1f}" fill="#8b959e"/>')
    for i, (x, y) in P.WIRE_PADS.items():
        d.o.append(f'<rect x="{X(x - P.PAD_L / 2):.1f}" y="{Y(-y + P.PAD_W / 2):.1f}" width="{P.PAD_L * k:.1f}" height="{P.PAD_W * k:.1f}" fill="#d9a441"/>')
        d.text(X(x), Y(-y) + 5, str(i), 15, INK, 'middle', 600)
    b = [(X(a), Y(c)) for a, c in ((P.JACKET_END, P.CABLE_D / 2), (10.6, P.CABLE_D / 2), (10.6, -P.CABLE_D / 2), (P.JACKET_END, -P.CABLE_D / 2))]
    d.path([b], '#4a5058', '#2b3036')
    d.text(X(7.6), Y(0) + 5, 'cable', 15, '#ffffff', 'middle')
    d.path([[(X(a), Y(c)) for a, c in lp] for lp in cut(s['tool'], 'z', top + .5)], '#e0793a', INK, 1.4)
    for a, z in P.TOOL_FEET:
        m, r = math.radians((a + z) / 2), P.PCB_D / 2 + 2.1
        d.text(X(r * math.cos(m)), Y(r * math.sin(m)) + 5, f'{z - a}°', 16, DIM, 'middle', 600)
    for x, y in P.PINS.values():
        d.o.append(f'<circle cx="{X(x):.1f}" cy="{Y(-y):.1f}" r="{P.PIN_D / 2 * k:.1f}" fill="#ffffff" stroke="{INK}" stroke-width="1.2"/>')
    d.text(cx, 118, 'Feet (orange) on the board, from above', 16, INK, 'middle', 600)
    d.text(cx, 790, f'Feet from {" / ".join(f"{a} to {z}°" for a, z in P.TOOL_FEET)}, counted from the cable axis', 14, INK, 'middle')
    # Section
    cx2, zb, k2 = 1090, 640, 26
    U, Z = lambda x: cx2 + x * k2, lambda z: zb - (z - top) * k2  # noqa: E731
    d.path([[(U(a), Z(c)) for a, c in lp] for lp in cut(s['head'], 'y')], '#e3e7eb', '#8b959e', 1)
    for part, c in (('pcb', '#2f7d4f'), ('parts', '#30363c'), ('cap', '#8fd0ea'), ('jacket', '#2b3036')):
        d.path([[(U(min(a, 14)), Z(c2)) for a, c2 in lp] for lp in cut(s[part], 'y')], c, 'none')
    d.path([[(U(a), Z(c)) for a, c in lp] for lp in cut(s['tool'], 'y')], '#e0793a', INK, 1.4)
    L = U(-P.AF / 2)
    d.dim_v(L - 26, Z(top), Z(top + P.TOOL_BODY + 3), f'{P.TOOL_BODY + 3:g}', U(-P.TOOL_RO))
    d.dim_v(U(P.TOOL_RO) + 60, Z(top), Z(top + P.TOOL_BODY - 1.5), f'slot {P.TOOL_BODY - 1.5:g} high, {P.TOOL_SLOT:g} wide', U(P.TOOL_RO), 1)
    d.dim_h(Z(top + P.TOOL_BODY + 3) - 22, U(-P.TOOL_RO), U(P.TOOL_RO), f'Ø{2 * P.TOOL_RO:g}', Z(top + P.TOOL_BODY + 3))
    d.dim_h(Z(top + P.TOOL_BODY + 3) - 60, U(-P.TOOL_RI), U(P.TOOL_RI), f'Ø{2 * P.TOOL_RI:g} inside', Z(top + P.TOOL_BODY))
    d.leader(U(-6.9), Z(top + 1.2), U(-13.5), Z(top - 7.7), f'Feet {P.TOOL_FOOT:g} high: relief over the solder joints')
    d.text(cx2, 118, 'Section through the cable axis', 16, INK, 'middle', 600)
    d.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stud', type=float, default=P.STUD)
    ap.add_argument('--mesh', type=Path)
    a = ap.parse_args()
    h = P.head(a.stud)
    print(h)
    if a.stud != P.STUD:
        return
    s = build(h)
    res = {'heights_mm': h, 'stud_table': [P.head(q) for q in (3.5, 4.0, 4.5, 5.0, 6.0, 7.0)], 'fit': fit(s, h), 'physics': physics(s, h)}
    print(json.dumps(res, indent=1))
    mech = HEAD / 'mechanics'
    mech.mkdir(exist_ok=True)
    s['head'].exportStep(str(mech / 'head.step'))
    s['clip'].exportStep(str(mech / 'clip.step'))
    s['cap'].exportStep(str(mech / 'cap.step'))
    s['tool'].exportStep(str(mech / 'press-tool.step'))
    everything = [s[k] for k in ('head', 'base', 'stud', 'glue', 'pins', 'pcb', 'parts', 'cap', 'clip', 'jacket', 'braid')] + list(s['cores'].values()) + list(s['copper'].values())
    Part.makeCompound(everything).exportStep(str(mech / 'assembly.step'))
    (HEAD / 'verification/fit.json').write_text(json.dumps(res, indent=1) + '\n', encoding='utf8', newline='\n')
    section_svg(s, h, mech / 'section.svg')
    drawing_svg(s, h, mech / 'drawing.svg')
    tool_svg(s, h, mech / 'press-tool.svg')
    if a.mesh:
        a.mesh.mkdir(parents=True, exist_ok=True)
        # Section pictures: every part is cut in the same plane, y = 0, and the front is removed
        half = Part.makeBox(120, 60, 60, V(-30, -60, -20))
        body, stud = threaded(s, h)
        items = {**{k: s[k] for k in ('base', 'glue', 'pins', 'cap', 'clip', 'jacket', 'braid')}, 'head': body, 'stud': stud,
                 **{f'core{i}_{P.CONTACTS[i][1]}': q for i, q in s['cores'].items()}, **{f'stub{i}_{P.CONTACTS[i][1]}': q for i, q in s['stubs'].items()},
                 'strands': Part.makeCompound(list(s['copper'].values()))}
        items.update({f'cut-{k}': q.cut(half) for k, q in items.items()})
        items = {k: q for k, q in items.items() if q.Volume > 1e-3}
        import Mesh
        import MeshPart
        for name, q in items.items():
            Mesh.Mesh(MeshPart.meshFromShape(Shape=q, LinearDeflection=.008, AngularDeflection=.12)).write(str(a.mesh / f'{name}.stl'))
        (a.mesh / 'heights.json').write_text(json.dumps(h))
        print('meshes', len(items))


if __name__ == '__main__':
    main()
