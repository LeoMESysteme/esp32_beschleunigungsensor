"""Draw docs/diagnostics/shaker-setup.svg: the shaker set-up with dimensions, to scale.

    <FreeCAD>/bin/python.exe tools/research/shaker/setup_drawing.py      (needs fontTools)

Shaker: outline and mounting interface of the DynaLabs DYN-PM-100 datasheet. Sensor board: 25 x 25 mm
and 20.4 mm between the holes (ST), parts measured in the photo of the ST data brief. The heights of
the connector and the ribbon cable are estimates. Text is Bahnschrift, stored as outlines.
"""
import math
import os
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = Path(__file__).resolve().parents[3]/"docs"/"diagnostics"/"shaker-setup.svg"
FONT = Path(os.environ.get("OVERVIEW_FONT", r"C:\Windows\Fonts\bahnschrift.ttf"))
W, H = 1600, 1390
INK, SOFT, LINE, PAPER, ALERT = "#15191d", "#4f585f", "#9aa2a8", "#f6f7f7", "#b3261e"
ALU, STEEL, BODY, DARK, BLUE, GLUE = "#dfe3e6", "#b9c0c5", "#c9ced2", "#3a4046", "#23458f", "#d99a2b"

# ------------------------------------------------------------------ dimensions in mm
DISC, THICK = 60.0, 10.0
TABLE, CIRCLE, INSERT = 54.0, 39.0, 10.0
SCREW, HEAD, HEAD_H, LENGTH = 6.0, 12.0, 3.3, 16.0       # ISO 10642 M6 x 16, usual head
BOARD, HOLES, PCB = 25.0, 20.4, 1.6
USED, FREE = (105, 165, 285, 345), (45, 225)             # degrees; the free ones lie under board corners

words = []


class Face:
    defs = {}

    def __init__(self, key, weight):
        font = instantiateVariableFont(TTFont(FONT), {"wght": weight, "wdth": 100})
        self.key, self.upm = key, font["head"].unitsPerEm
        self.glyphs, self.cmap, self.hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]

    def width(self, s, size):
        return sum(self.hmtx[self.cmap[ord(c)]][0] for c in s)*size/self.upm

    def set(self, x, y, s, size, fill=INK, anchor="start", turn=0):
        words.append(s)
        k, out, pen_x = size/self.upm, [], -{"start": 0, "middle": .5, "end": 1}[anchor]*self.width(s, size)*self.upm/size
        for c in s:
            name, gid = self.cmap[ord(c)], f"{self.key}{ord(c):x}"
            if gid not in Face.defs:
                pen = SVGPathPen(self.glyphs, lambda v: f"{v:.0f}")
                self.glyphs[name].draw(TransformPen(pen, (1, 0, 0, -1, 0, 0)))
                Face.defs[gid] = pen.getCommands()
            if Face.defs[gid]:
                out.append(f'<use href="#{gid}" x="{pen_x:.0f}"/>')
            pen_x += self.hmtx[name][0]
        spin = f" rotate({turn})" if turn else ""
        return f'<g transform="translate({x:.1f} {y:.1f}){spin} scale({k:.5f})" fill="{fill}">{"".join(out)}</g>'


THIN, TEXT, BOLD = Face("a", 300), Face("b", 400), Face("c", 600)
o = []


def add(*parts):
    o.extend(parts)


def path(d, fill="none", stroke=INK, w=1.2, extra=""):
    add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" {extra}/>')


def poly(points, *a, closed=True, **k):
    path("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + ("Z" if closed else ""), *a, **k)


def rect(x, y, w, h, fill="none", stroke=INK, sw=1.2, r=0):
    add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')


def circle(x, y, r, fill="none", stroke=INK, w=1.2, extra=""):
    add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" {extra}/>')


CENTRE = 'stroke-dasharray="14 3 2 3"'
HIDDEN = 'stroke-dasharray="6 4"'


def arrow(x, y, dx, dy, c=INK):
    n = math.hypot(dx, dy)
    dx, dy = dx/n, dy/n
    poly([(x, y), (x - 11*dx - 2.3*dy, y - 11*dy + 2.3*dx), (x - 11*dx + 2.3*dy, y - 11*dy - 2.3*dx)], c, "none", 0)


def halo(x, y, s, size, anchor="middle", turn=0, face=None, ground=PAPER, fill=INK):
    face = face or TEXT
    w = face.width(s, size)
    x0 = -{"start": 0, "middle": .5, "end": 1}[anchor]*w
    add(f'<rect x="{x0 - 4:.1f}" y="{-size*.76:.1f}" width="{w + 8:.1f}" height="{size*.92:.1f}" fill="{ground}" transform="translate({x:.1f} {y:.1f}) rotate({turn})"/>',
        face.set(x, y, s, size, fill, anchor, turn))


def hdim(x0, x1, y, text, from0=None, from1=None, size=19, ground=PAPER):
    for x, f in ((x0, from0), (x1, from1)):
        if f is not None:
            path(f"M{x:.1f} {f:.1f}V{y + (6 if y > f else -6):.1f}", w=.8)
    if x1 - x0 > 46:
        path(f"M{x0:.1f} {y}H{x1:.1f}", w=.8)
        arrow(x0, y, -1, 0), arrow(x1, y, 1, 0)
        halo((x0 + x1)/2, y + size*.32, text, size, ground=ground)
    else:
        path(f"M{x0 - 24:.1f} {y}H{x1 + 24:.1f}", w=.8)
        arrow(x0, y, 1, 0), arrow(x1, y, -1, 0)
        add(TEXT.set(x1 + 30, y + size*.32, text, size))


def vdim(y0, y1, x, text, from0=None, from1=None, size=19, side=1):
    """Vertical dimension; the text stands beside the line."""
    for y, f in ((y0, from0), (y1, from1)):
        if f is not None:
            path(f"M{f:.1f} {y:.1f}H{x + (6 if x > f else -6):.1f}", w=.8)
    if y1 - y0 > 46:
        path(f"M{x} {y0:.1f}V{y1:.1f}", w=.8)
        arrow(x, y0, 0, -1), arrow(x, y1, 0, 1)
    else:
        path(f"M{x} {y0 - 22:.1f}V{y1 + 22:.1f}", w=.8)
        arrow(x, y0, 0, 1), arrow(x, y1, 0, -1)
    if y1 - y0 > 200:
        halo(x + size*.34, (y0 + y1)/2, text, size, turn=-90)
    else:
        add(TEXT.set(x + 9*side, (y0 + y1)/2 + size*.35, text, size, anchor="start" if side > 0 else "end"))


def leader(points, dot=True):
    poly(points, w=1, closed=False)
    if dot:
        circle(*points[-1], 3.4, PAPER, w=1.2)


def note(x, y, head, lines, anchor="start"):
    add(BOLD.set(x, y, head, 21, anchor=anchor), *(TEXT.set(x, y + 25*(i + 1), s, 18, SOFT, anchor) for i, s in enumerate(lines)))


def title(x, y, letter, s, right):
    add(BOLD.set(x, y, letter, 25), TEXT.set(x + BOLD.width(letter, 25) + 12, y, s, 21, SOFT))
    path(f"M{x} {y + 12}H{right}", w=1.3)


def polar(cx, cy, r, deg):
    return cx + r*math.cos(math.radians(deg)), cy - r*math.sin(math.radians(deg))


# ------------------------------------------------------------------ the sensor board from above
def board(cx, cy, s, detail=True):
    def at(px, py):                       # pixel of the data brief photo (591 px = 25 mm) to the sheet
        return cx + (px - 295.5)/23.6*s, cy + (py - 292.5)/23.6*s

    def box(x0, y0, x1, y1, *a, **k):
        (a0, b0), (a1, b1) = at(x0, y0), at(x1, y1)
        rect(a0, b0, a1 - a0, b1 - b0, *a, **k)
    half = BOARD/2*s
    rect(cx - half, cy - half, 2*half, 2*half, BLUE, INK, 1.4)
    if not detail:
        return
    for x0, y0, x1, y1 in ((90, 95, 210, 215), (500, 95, 380, 215), (90, 498, 220, 372), (500, 498, 370, 372)):
        poly([at(x0, y0), at(x1, y1)], stroke="#c9d3ea", w=1.1, closed=False)
    for sx in (-1, 1):
        for sy in (-1, 1):
            circle(cx + sx*HOLES/2*s, cy + sy*HOLES/2*s, 1.5*s, "#cfd4d8", "#e8ebed", 1)
            circle(cx + sx*HOLES/2*s, cy + sy*HOLES/2*s, 1.0*s, ALU, INK, .9)
    for k in range(6):
        x = 222 + 30.3*k
        box(x - 8, 142, x + 8, 186, "#c3c8cb", "none", 0)
    box(136, 26, 477, 148, "#1c1f22", "#000", 1)
    box(163, 42, 450, 132, "#2b2f33", "none", 0)
    for k in range(6):
        for y in (68, 101):
            x = 229 + 31*k
            box(x - 4.5, y - 4.5, x + 4.5, y + 4.5, "#d9b25a", "none", 0)
    for x0, y0, x1, y1 in ((143, 262, 176, 308), (127, 336, 172, 363), (127, 388, 172, 415)):
        box(x0 - 4, y0 - 4, x1 + 4, y1 + 4, "none", "#e8ecf5", 1)
        box(x0, y0, x1, y1, "#c9b797", "none", 0)
    for x0, y0, x1, y1 in ((214, 199, 246, 215), (339, 199, 371, 215), (359, 246, 390, 262), (428, 196, 441, 226)):
        box(x0, y0, x1, y1, "#22262a", "#c3c8cb", 1)
    box(258, 254, 333, 339, "none", "#e8ecf5", 1.2)
    box(266, 262, 325, 331, "#1a1d20", "#000", .8)      # IIS3DWB, 2.5 x 3 mm
    box(143, 508, 456, 570, "none", "#e8ecf5", 1.2)
    add(BOLD.set(*at(299.5, 550), "STEVAL-MKI208V1", 1.07*s, "#e8ecf5", "middle"))


# ------------------------------------------------------------------ A: from above
def plan(cx, cy, s):
    title(56, 176, "A", "Table from above", 700)
    circle(cx, cy, DISC/2*s, ALU, INK, 1.6)
    circle(cx, cy, TABLE/2*s, "none", SOFT, 1, HIDDEN)
    circle(cx, cy, CIRCLE/2*s, "none", INK, .8, CENTRE)
    for a in USED:
        x, y = polar(cx, cy, CIRCLE/2*s, a)
        circle(x, y, 13/2*s, "#cdd3d7", INK, 1.1)
        circle(x, y, HEAD/2*s, STEEL, INK, 1.1)
        hexagon = [polar(x, y, 4/math.sqrt(3)*s, a + 60*k) for k in range(6)]
        poly(hexagon, "#4a5157", INK, 1)
    for a in FREE:
        circle(*polar(cx, cy, CIRCLE/2*s, a), 3*s, "none", SOFT, 1, HIDDEN)
    for a in (0, 90):
        x, y = polar(0, 0, (DISC/2 + 3)*s, a)
        path(f"M{cx - x:.1f} {cy - y:.1f}L{cx + x:.1f} {cy + y:.1f}", w=.7, extra=CENTRE)
    board(cx, cy, s)
    # section line A-A through two screws
    for a, sign in ((105, 1), (285, -1)):
        x0, y0 = polar(cx, cy, (DISC/2 + 1.5)*s, a)
        x1, y1 = polar(cx, cy, (DISC/2 + 6)*s, a)
        path(f"M{x0:.1f} {y0:.1f}L{x1:.1f} {y1:.1f}", w=2.6)
    x, y = polar(cx, cy, (DISC/2 + 9.4)*s, 105)
    add(BOLD.set(x, y + 7, "B", 21, anchor="middle"))
    x, y = polar(cx, cy, (DISC/2 + 8.6)*s, 285)
    add(BOLD.set(x, y + 8, "B", 21, anchor="middle"))
    x, y = polar(cx, cy, DISC/2*s, 20)
    path(f"M{x:.1f} {y:.1f}L{x + 30:.1f} {y - 11:.1f}H{x + 74:.1f}", w=.8)
    arrow(x, y, -30, 11)
    add(TEXT.set(x + 34, y - 17, "Ø60", 19))
    x, y = polar(cx, cy, CIRCLE/2*s, 285)
    leader([(56, y + 104), (204, y + 104), (x - 10, y + 8)])
    add(TEXT.set(56, y + 97, "4 × M6 on Ø39", 19))
    x, y = polar(cx, cy, CIRCLE/2*s, 225)
    leader([(56, y + 68), (150, y + 68), (x - 6, y + 6)])
    add(TEXT.set(56, y + 61, "stays free", 19))
    # 60 degrees between the two right-hand screws
    r = (DISC/2 + 3.2)*s
    a0, a1 = 285, 345
    p0, p1 = polar(cx, cy, r, a0), polar(cx, cy, r, a1)
    for a in (a0, a1):
        q0, q1 = polar(cx, cy, (CIRCLE/2 + 7.4)*s, a), polar(cx, cy, r + 8, a)
        path(f"M{q0[0]:.1f} {q0[1]:.1f}L{q1[0]:.1f} {q1[1]:.1f}", w=.8)
    path(f"M{p0[0]:.1f} {p0[1]:.1f}A{r:.1f} {r:.1f} 0 0 0 {p1[0]:.1f} {p1[1]:.1f}", w=.8)
    arrow(*p0, -1, .27), arrow(*p1, .27, -1)
    x, y = polar(cx, cy, r + 4, 315)
    halo(x + 4, y + 10, "60°", 19)
    # board
    half = BOARD/2*s
    hdim(cx - half, cx + half, cy - (DISC/2 + 4.4)*s, "25 ±0.5", cy - half, cy - half)


# ------------------------------------------------------------------ B: section
def section(cx, top, s):
    """Cut B-B. top is the upper face of the disc."""
    title(56, 880, "B", "Section B–B through two screws", 700)
    bottom = top + THICK*s
    deep = bottom + 15*s
    X = lambda v: cx + v*s                                                      # noqa: E731
    # table with inserts
    t = TABLE/2
    path(f"M{X(-t):.1f} {deep:.1f}V{bottom:.1f}H{X(t):.1f}V{deep:.1f}", "url(#h2)", INK, 1.5)
    path(f"M{X(-t) - 14:.1f} {deep:.1f}H{cx - 16:.1f}l8 -9 l16 18 l8 -9H{X(t) + 14:.1f}", w=.9)
    # disc
    rect(X(-DISC/2), top, DISC*s, THICK*s, "url(#h1)", INK, 1.7)
    for side in (-1, 1):
        c = X(side*CIRCLE/2)
        path(f"M{c - 3.35*s:.1f} {bottom + INSERT*s:.1f}V{bottom:.1f}H{c + 3.35*s:.1f}V{bottom + INSERT*s:.1f}Z", PAPER, INK, 1)
        for k in range(-1, 2, 2):                       # thread insert
            rect(c + k*3.17*s - .18*s, bottom, .36*s, INSERT*s, "#8b949b", "none", 0)
        path(f"M{c - 6.5*s:.1f} {top:.1f}L{c - 3.3*s:.1f} {top + 3.2*s:.1f}V{bottom:.1f}H{c + 3.3*s:.1f}V{top + 3.2*s:.1f}L{c + 6.5*s:.1f} {top:.1f}Z", PAPER, INK, 1)
        y = top + .25*s
        path(f"M{c - 6*s:.1f} {y:.1f}H{c + 6*s:.1f}L{c + 3*s:.1f} {y + 3.0*s:.1f}V{y + 15.4*s:.1f}L{c + 2.5*s:.1f} {y + LENGTH*s:.1f}H{c - 2.5*s:.1f}L{c - 3*s:.1f} {y + 15.4*s:.1f}V{y + 3.0*s:.1f}Z", STEEL, INK, 1.3)
        path(f"M{c - 2*s:.1f} {y:.1f}V{y + 2.3*s:.1f}L{c:.1f} {y + 3*s:.1f}L{c + 2*s:.1f} {y + 2.3*s:.1f}V{y:.1f}Z", PAPER, INK, 1)
        for k in (-1, 1):
            path(f"M{c + k*2.5*s:.1f} {y + 5*s:.1f}V{y + LENGTH*s:.1f}", w=.7)
        path(f"M{c:.1f} {top - 14:.1f}V{bottom + INSERT*s + 14:.1f}", w=.7, extra=CENTRE)
    # board, cut at 15 degrees: a little longer than 25 mm; J1 lies on the left
    q = 1/math.cos(math.radians(15))
    half = BOARD/2*q
    rect(X(-half), top - .25*s, 2*half*s, .25*s, GLUE, "none", 0)
    base = top - .25*s
    rect(X(-half), base - PCB*s, 2*half*s, PCB*s, BLUE, INK, 1.2)
    up = base - PCB*s
    rect(X(-1.5), up - .83*s, 3*s, .83*s, "#1a1d20", "#000", .8)
    j0, j1 = -11.3*q, -6.1*q
    rect(X(j0), up - 5.6*s, (j1 - j0)*s, 5.6*s, "#2b2f33", "#000", 1)
    rect(X(j0) + .7*s, up - 6.4*s, (j1 - j0 - 1.4*q)*s, 5.2*s, "#4a5157", INK, 1)
    rx, ry = X((j0 + j1)/2), up - 6.4*s
    path(f"M{rx:.1f} {ry:.1f}C{rx - 4:.1f} {ry - 40:.1f} {rx - 90:.1f} {ry - 34:.1f} {rx - 150:.1f} {ry - 6:.1f}", "none", "#6b7379", 5)
    path(f"M{cx:.1f} {top - 6.4*s:.1f}V{deep + 14:.1f}", w=.7, extra=CENTRE)
    # motion
    path(f"M{cx + 38:.1f} {top - 74:.1f}V{top - 30:.1f}", w=1.6, stroke=ALERT)
    arrow(cx + 38, top - 78, 0, -1, ALERT), arrow(cx + 38, top - 26, 0, 1, ALERT)
    add(BOLD.set(cx + 50, top - 46, "Z", 21, ALERT))
    # dimensions
    vdim(top, bottom, X(DISC/2) + 34, "10", X(DISC/2) + 4, X(DISC/2) + 4)
    c = X(CIRCLE/2)
    y = top + .25*s
    vdim(bottom, y + LENGTH*s, X(DISC/2) + 34, "6", None, c + 2.5*s + 3)
    vdim(bottom, bottom + INSERT*s, X(-DISC/2) - 18, "10", X(-TABLE/2) - 4, X(-CIRCLE/2) - 3.35*s - 3, side=-1)
    hdim(X(-TABLE/2), X(TABLE/2), deep + 34, "Ø54 table", deep + 6, deep + 6)
    leader([(X(DISC/2) + 92, top - 40), (X(DISC/2) + 40, top - 40), (c + 4.3*s, top + 5)], dot=False)
    add(TEXT.set(X(DISC/2) + 42, top - 48, "M6 × 16", 19))
    leader([(56, top - 26), (190, top - 26), (X(-half) + 1, top - 1)], dot=False)
    add(TEXT.set(56, top - 34, "thin, hard glue", 19))


# ------------------------------------------------------------------ C: the whole set-up
def shaker(cx, floor, s):
    X = lambda px: cx + (px - 272.5)/1.3*s                                      # noqa: E731
    Y = lambda py: floor - (896 - py)/1.3*s                                     # noqa: E731

    def box(x0, y0, x1, y1, *a, **k):
        rect(X(x0), Y(y0), X(x1) - X(x0), Y(y1) - Y(y0), *a, **k)
    for x0, x1 in ((183, 222), (323, 363)):
        box(x0, 870, x1, 896, "#5b6369")
    for m in (1, -1):                                     # clamping levers
        f = lambda px: X(272.5 + m*(px - 272.5))                                # noqa: E731
        path(f"M{f(163):.1f} {Y(697):.1f}H{f(130):.1f}Q{f(121):.1f} {Y(700):.1f} {f(123):.1f} {Y(724):.1f}V{Y(792):.1f}H{f(139):.1f}Q{f(141):.1f} {Y(745):.1f} {f(151):.1f} {Y(720):.1f}H{f(163):.1f}Z", "#5b6369")
    box(179, 628, 366, 670, BODY)
    box(179, 670, 366, 821, "#bfc5c9")
    path(f"M{X(179):.1f} {Y(750):.1f}H{X(366):.1f}", w=.8)
    for x in (207, 272.5, 338):
        circle(X(x), Y(644), 3.4*s, "#5b6369", w=.9)
    path(f"M{X(202):.1f} {Y(628):.1f}Q{X(225):.1f} {Y(620):.1f} {X(237.4):.1f} {Y(619):.1f}H{X(307.6):.1f}Q{X(320):.1f} {Y(620):.1f} {X(343):.1f} {Y(628):.1f}Z", "#6b7379")
    box(237.4, 617, 307.6, 628, "#aab1b6")
    box(163, 680, 179, 870, BODY), box(366, 680, 382, 870, BODY)
    box(163, 857, 382, 870, BODY)
    for x in (202, 343):
        box(x - 9, 846, x + 9, 857, STEEL)
    box(236, 735, 311, 778, "#5b6369", INK, 1), box(248, 742, 299, 768, "#14232e", "none", 0)
    add(BOLD.set(X(273.5), Y(753.5), "EXTERNAL", 4.6*s, "#7fc4e8", "middle"), BOLD.set(X(273.5), Y(762.5), "SIGNAL", 4.6*s, "#7fc4e8", "middle"))
    box(216, 782, 329, 816, "#4a5157", INK, 1)
    circle(X(236), Y(797), 4.2*s, STEEL), circle(X(265), Y(797), 8.2*s, "#d5dadd"), path(f"M{X(265):.1f} {Y(797):.1f}L{X(259.5):.1f} {Y(788.5):.1f}", w=2)
    add(TEXT.set(X(262), Y(837), "Gain", 17, anchor="middle"), TEXT.set(X(313), Y(837), "Signal Input", 17, anchor="middle"))
    circle(X(291), Y(797), 2*s, ALERT, "none", 0), circle(X(313), Y(797), 6*s, STEEL), circle(X(313), Y(797), 2.2*s, PAPER, w=1)
    top = Y(617)
    rect(cx - DISC/2*s, top - THICK*s, DISC*s, THICK*s, ALU, INK, 1.3)
    rect(cx - BOARD/2*s, top - (THICK + 2)*s, BOARD*s, 2*s, BLUE, INK, .8)
    rect(cx - 7.2*s, top - (THICK + 8.6)*s, 14.5*s, 6.6*s, "#2b2f33", "#000", .8)
    return dict(top=top - (THICK + 8.6)*s, signal=(X(313), Y(797)), gain=(X(265), Y(797)), disc=top - THICK*s, table=top,
                left=X(163), right=X(382), x=X, y=Y)


def setup(cx, floor, s):
    title(780, 176, "C", "Set-up on the bench", 1544)
    p = shaker(cx, floor, s)
    path(f"M770 {floor}H1544", w=1.6)
    for k in range(39):
        path(f"M{772 + 20*k} {floor + 11}l11 -11", w=.7)
    # stand with clamp, ribbon, adapter and XIAO
    sx = cx + (DISC/2 + 90)*s
    rect(sx - 26, floor - 12, 76, 12, "#5b6369")
    rect(sx + 8, p["disc"] - 54, 8, floor - 12 - p["disc"] + 54, STEEL)
    cy = p["disc"] - 30
    edge = cx + (DISC/2 - 3)*s
    path(f"M{cx:.1f} {p['top']:.1f}C{cx + 4:.1f} {p['top'] - 34:.1f} {edge - 30:.1f} {p['top'] - 20:.1f} {edge - 8:.1f} {p['disc'] - 3:.1f}"
         f"C{edge + 26:.1f} {p['disc'] + 30:.1f} {sx - 70:.1f} {cy + 62:.1f} {sx - 14:.1f} {cy + 2:.1f}", "none", "#6b7379", 4.5)
    path(f"M{sx - 14:.1f} {cy + 2:.1f}C{sx + 60:.1f} {cy - 40:.1f} {sx + 96:.1f} {cy + 80:.1f} {sx + 98:.1f} {floor - 41:.1f}", "none", "#6b7379", 4.5)
    rect(edge - 17, p["disc"] - 5, 17, 5, GLUE, INK, .8)
    rect(sx - 22, cy - 9, 40, 18, "#5b6369", r=2)
    ax = sx + 98
    rect(ax - 29, floor - 24, 58, 4, "#2c7a4b", INK, .9), rect(ax - 14, floor - 40, 28, 16, "#2b2f33", "#000", .9)
    for k in range(6):
        rect(ax - 25 + 9.4*k, floor - 20, 2, 10, "#c9a24c", "none", 0)
    rect(ax - 33, floor - 10, 66, 10, "#e9ecee", INK, .9)
    hdim(cx + DISC/2*s, sx - 22, p["disc"] - 58, "50 to 100", p["disc"] - 4, cy - 12)
    # dimensions of the shaker
    vdim(p["table"], floor, 790, "214.7", cx - TABLE/2*s, p["left"] - 4)
    hdim(p["left"], p["right"], floor + 48, "168.5", floor + 4, floor + 4)
    note(ax + 46, floor - 58, "Adapter, XIAO", ("on the bench,", "USB to the PC"))
    note(ax + 12, 252, "Ribbon cable", ("loose loop, taped", "to the disc, then", "fixed to a stand"))
    leader([(ax + 4, 245), (ax - 22, 245), (sx + 42, cy + 2)])
    return p


# ------------------------------------------------------------------ D: wiring
def resistor(x, y, w=74, h=24):
    rect(x, y - h/2, w, h, PAPER, INK, 1.6)


def wiring(x, y):
    title(780, 880, "D", "Drive cable with divider", 1544)
    top, low = y, y + 150
    for yy, name, c in ((top, "left", INK), (top + 66, "right", LINE), (low, "ground", INK)):
        circle(x + 118, yy, 5, PAPER, c, 1.8)
        add(TEXT.set(x + 104, yy + 6, name, 19, INK if c == INK else SOFT, "end"))
    rect(x, top - 40, 134, low - top + 74, "none", INK, 1.4)
    add(BOLD.set(x, top - 52, "USB sound card", 21))
    add(TEXT.set(x + 150, top + 72, "open", 19, SOFT))
    k = x + 390
    path(f"M{x + 123} {top}H{x + 220}", w=1.8), resistor(x + 220, top), path(f"M{x + 294} {top}H{x + 560}", w=1.8)
    path(f"M{x + 123} {low}H{x + 560}", w=1.8)
    path(f"M{k} {top}V{top + 38}", w=1.8), rect(k - 12, top + 38, 24, 74, PAPER, INK, 1.6), path(f"M{k} {top + 112}V{low}", w=1.8)
    circle(k, top, 4, INK), circle(k, low, 4, INK)
    add(BOLD.set(x + 257, top - 20, "R1", 21, anchor="middle"), BOLD.set(k + 24, top + 82, "1 kΩ", 21))
    b = x + 612
    circle(b, top + 75, 46, STEEL, INK, 1.6), circle(b, top + 75, 27, PAPER, INK, 1.4), circle(b, top + 75, 6, "#d9b25a", INK, 1.4)
    path(f"M{x + 560} {top}V{top + 75}H{b - 6}", w=1.8), path(f"M{x + 560} {low}H{b}V{top + 121}", w=1.8)
    add(BOLD.set(b + 60, top + 44, "BNC", 21), TEXT.set(b + 60, top + 69, "Signal", 18, SOFT), TEXT.set(b + 60, top + 92, "Input", 18, SOFT))
    # values
    yy = low + 72
    cols = (x, x + 330, x + 470)
    for c, s in zip(cols, ("Output at full scale", "R1", "At the shaker")):
        add(TEXT.set(c, yy, s, 17, SOFT))
    path(f"M{x} {yy + 10}H{x + 764}", w=1)
    for i, (a, r, v) in enumerate((("1.4 V peak, headphone", "10 kΩ", "0.13 V peak"), ("2.8 V peak, line", "22 kΩ", "0.12 V peak"))):
        t = yy + 38 + 31*i
        add(TEXT.set(cols[0], t, a, 20), BOLD.set(cols[1], t, r, 20), TEXT.set(cols[2], t, v, 20))
        path(f"M{x} {t + 10}H{x + 764}", stroke=LINE, w=.6)
    add(BOLD.set(x, yy + 126, "Never without the divider:", 20, ALERT), TEXT.set(x + BOLD.width("Never without the divider:", 20) + 10, yy + 126, "the input takes 1 V peak. Measure the output first.", 20))


def main():
    add(THIN.set(54, 88, "Shaker set-up", 52), TEXT.set(57, 122, "DynaLabs DYN-PM-100 with the sensor board STEVAL-MKI208V1, dimensions in mm", 21, SOFT))
    plan(366, 512, 7.6)
    section(366, 1010, 7.6)
    setup(1036, 756, 1.98)
    wiring(780, 990)
    add(TEXT.set(56, H - 26, "Shaker from the current datasheet: check table and threads on the unit. Board outline from ST. Height of plug and cable estimated.", 17, SOFT))
    hatch = "".join(f'<pattern id="{i}" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate({a})"><rect width="9" height="9" fill="{f}"/>'
                    f'<path d="M0 0V9" stroke="#8b949b" stroke-width="1"/></pattern>' for i, a, f in (("h1", 45, ALU), ("h2", -45, "#eceff0")))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title description">\n'
           f'<title id="title">Shaker set-up with dimensions</title>\n<desc id="description">{escape(" ".join(words))}</desc>\n<defs>{hatch}'
           + "".join(f'<path id="{k}" d="{d}"/>' for k, d in Face.defs.items() if d)
           + f'</defs>\n<rect width="{W}" height="{H}" fill="{PAPER}"/>\n' + "\n".join(o) + "\n</svg>\n")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(svg, encoding="utf-8", newline="\n")
    print(OUT.name, len(svg)//1024, "KiB")


if __name__ == "__main__":
    main()
