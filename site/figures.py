"""Figures of the site in both themes, and the data charts among them as live charts.

The SVG files of the repository are drawn on white paper, each generator with its own font, boxes and colours. figure_style.py
brings them into the design of the site. build.py calls three functions from here:

    read_pages(...)    tells which headings and captions stand beside a figure
    files(path, svg)   {file name: text}: the picture for each theme, and for a chart that charts.py can read a script with
                       the live version, whose colours follow the page
    html(...)          the figure in a page. The browser loads only the picture of the theme in use, and the live version
                       when the figure comes near the window (theme/figures.js)

Two drawings have the look of the site already and keep their colours: the lettered render and the shaker set-up. For the dark
theme every colour of the set-up goes through dark(). Greys follow the greys of the site, so white paper becomes the dark
paper, ink becomes light ink and a hairline stays a hairline. Every text is then compared with what lies below it.

Charts: see charts.py.
"""
import base64
import html as markup
import json
import math
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

import charts
import config
import figure_style
from store import stored

NS = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", NS[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
PAINTS = ("fill", "stroke", "stop-color", "flood-color", "color")
NAMED = {"white": "#ffffff", "black": "#000000", "red": "#ff0000", "gray": "#808080", "grey": "#808080", "none": None, "transparent": None}
# The greys of the site (theme/site.css) in the light and the dark theme: paper, fill, hair, line, soft, ink.
PAPER = ("#fcfcfd", "#15181b")
GREYS = (PAPER, ("#eff1f2", "#1f2428"), ("#d9dde0", "#30373c"), ("#9aa2a8", "#5a646c"), ("#4f585f", "#a7b0b7"), ("#15191d", "#e6e9eb"))
# Renders with lettering: the picture without ground from site/renders takes the place of the one on the light ground. The
# lettering lies partly on the case, so in the dark theme a line gets a dark rim that keeps it visible there.
PHOTOS = {"hardware/v1/overview.svg": Path(__file__).parent / "renders/overview.avif"}
# A drawing in the style of the site. It keeps the colour of a material in the dark theme: a blue board stays blue, a black part black.
BLACK, WHITE = "#0a0c0e", "#e6e9eb"
MATERIALS = {
    "docs/diagnostics/shaker-setup.svg": {"#23458f": "#2c51a3", "#e8ecf5": "#e8ecf5", "#c9d3ea": "#a9b8de", "#22262a": BLACK, "#1a1d20": BLACK,
                                          "#1c1f22": BLACK, "#14232e": "#14232e", "#7fc4e8": "#7fc4e8"},
}
# Captions that name a brightness, for the dark theme.
WORDS = {"Darker = larger": "Brighter = larger", "Black dots": "White dots", "Dark dots": "Light dots", "Black tick": "White tick", "(white = free)": "(black = free)",
         "light: USB-C": "dark: USB-C", "light grey = other nets on F.Cu/B.Cu": "dark grey = other nets on F.Cu/B.Cu", "dark grey = other nets on In2": "light grey = other nets on In2"}


# --- Colour ---------------------------------------------------------------------------

def rgb(colour):
    """(r, g, b) in 0..1 of a CSS colour, None for no paint."""
    colour = colour.strip().lower()
    if colour in NAMED:
        colour = NAMED[colour]
        if colour is None:
            return None
    if colour.startswith("#"):
        digits = colour[1:]
        if len(digits) == 3:
            digits = "".join(2 * d for d in digits)
        return tuple(int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4))
    if m := re.fullmatch(r"rgb\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\s*\)", colour):
        return tuple(int(v) / 255 for v in m.groups())
    if colour.startswith("url("):
        return None
    raise ValueError(f"unknown colour {colour!r}")


def hexed(c):
    return "#" + "".join(f"{round(min(1, max(0, v)) * 255):02x}" for v in c)


def linear(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def encoded(v):
    return 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055


@lru_cache(None)
def oklch(c):
    r, g, b = map(linear, c)
    l, m, s = (math.cbrt(x) for x in (.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b,
                                      .0883024619 * r + .2817188376 * g + .6299787005 * b))
    L, a, b = .2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def from_oklch(L, C, H):
    """The colour, with less chroma where the screen cannot show it."""
    while True:
        a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
        l, m, s = (x ** 3 for x in (L + .3963377774 * a + .2158037573 * b, L - .1055613458 * a - .0638541728 * b, L - .0894841775 * a - 1.291485548 * b))
        c = (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s)
        if C < .002 or all(-.0005 <= v <= 1.0005 for v in c):
            return tuple(encoded(min(1, max(0, v))) for v in c)
        C -= .002


def luminance(c):
    return sum(k * linear(v) for k, v in zip((.2126, .7152, .0722), c))


def contrast(a, b):
    a, b = sorted((luminance(a), luminance(b)))
    return (b + .05) / (a + .05)


def over(top, alpha, below):
    return tuple(alpha * t + (1 - alpha) * b for t, b in zip(top, below))


def ramp(x, a, b):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


CURVE = sorted((oklch(rgb(a))[0], oklch(rgb(b))[0]) for a, b in GREYS)


def grey(L):
    """Lightness in the dark theme of a grey in the light one."""
    if L <= CURVE[0][0]:
        return CURVE[0][1]
    for (a, x), (b, y) in zip(CURVE, CURVE[1:]):
        if L <= b:
            return x + (y - x) * (L - a) / (b - a)
    return CURVE[-1][1]


def light(c):
    """As drawn; only white and nearly white paper becomes the paper of the site."""
    L, C, _ = oklch(c)
    return rgb(PAPER[0]) if L > .975 and C < .01 else c


def dark(c, family=()):
    """The colour in the dark theme. family: the other colours of the figure, to keep steps of one hue apart."""
    L, C, H = oklch(c)
    if L > .975 and C < .01:
        return rgb(PAPER[1])
    colourful = ramp(C, .05, .1) * (1 - ramp(L, .82, .88))
    level = min(.8, max(.62, .62 + (L - .5) * .55))             # data colours: light enough for the dark paper, no neon
    if C > .06 and L < .86 and not 38 < H < 112:                # yellow and orange have no dark steps, they would turn brown
        steps = [l for l, k, h in map(oklch, family) if k > .06 and l < .86 and abs((h - H + 180) % 360 - 180) < 16]
        low, high = min(steps, default=L), max(steps, default=L)
        if high - low > .09:                                    # steps of one hue: the strong one stays the strong one
            top = .8 if high - low > .2 else .76
            level = top - (L - low) * min(1.3, .3 / (high - low))
    new = grey(L) + (level - grey(L)) * colourful
    if colourful > .5:
        chroma = min(C * .92, .16)
    else:                                                       # tinted ink becomes nearly white, tinted paper a dark tint
        chroma = min(C * (1.15 - ramp(new, .45, .85) * .8), .045 if 60 < H < 112 else .06)
    hue = H if C > .012 else 245
    return from_oklch(new, max(chroma, .008) if C > .012 else .008, hue)


def readable(c, grounds, wanted):
    """c, moved in lightness until it has the wanted contrast to all grounds."""
    def worst(colour):
        return min(contrast(colour, g) for g in grounds)
    if worst(c) >= wanted:
        return c
    L, C, H = oklch(c)
    found = []
    for step in (.01, -.01):
        l = L
        while 0.14 < l < .97:
            l += step
            new = from_oklch(l, C, H)
            if worst(new) >= wanted:
                found.append((abs(l - L), new))
                break
    if found:
        return min(found)[1]
    return max((rgb(PAPER[0]), rgb(PAPER[1])), key=worst)


# --- Reading an SVG -------------------------------------------------------------------

def without_media(css):
    """Some figures bring a second look for dark systems. It would ignore the theme switch of the site."""
    return re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)


def parse_css(root):
    """[(kind, name, {property: value})] of the plain rules the generators write: text {...} and .name {...}."""
    rules = []
    for style in root.iter(NS + "style"):
        style.text = without_media(style.text or "")
        for names, body in re.findall(r"([^{}]+)\{([^}]*)\}", style.text):
            values = {k.strip(): v.strip() for k, _, v in (p.partition(":") for p in body.split(";")) if v}
            for name in names.split(","):
                name = name.strip()
                if not re.fullmatch(r"\.?[\w-]+", name):
                    raise ValueError(f"selector {name!r} is not supported")
                rules.append((name.startswith("."), name.lstrip("."), values))
    return sorted(rules, key=lambda r: r[0])           # a class wins over an element name


INHERITED = ("fill", "stroke", "stroke-width", "font-size", "font-weight", "text-anchor", "fill-opacity", "stroke-opacity", "stroke-dasharray", "color")
START = {"fill": "#000000", "stroke": "none", "stroke-width": "1", "font-size": "16", "font-weight": "400", "text-anchor": "start",
         "fill-opacity": "1", "stroke-opacity": "1", "stroke-dasharray": "none", "color": "#000000"}


def numbers(text):
    return [float(v) for v in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", text or "")]


def product(m, n):
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f


def matrix(text):
    m = (1, 0, 0, 1, 0, 0)
    for kind, body in re.findall(r"(\w+)\(([^)]*)\)", text or ""):
        v = numbers(body)
        if kind == "translate":
            n = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif kind == "scale":
            n = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif kind == "rotate":
            c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            n = (c, s, -s, c, 0, 0)
            if len(v) == 3:
                n = product(product((1, 0, 0, 1, v[1], v[2]), n), (1, 0, 0, 1, -v[1], -v[2]))
        elif kind == "matrix":
            n = tuple(v)
        else:
            raise ValueError(kind)
        m = product(m, n)
    return m


def path_points(d):
    """Corner points of a path (ends of curves), one list per part."""
    parts, x, y, last = [], 0, 0, ""
    for command, body in re.findall(r"([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)", d):
        v, upper = numbers(body), command.upper()
        if upper == "A":                                # the two flags may stand without a space
            v = [float(n) for arc in re.findall(r"([-\d.]+)[ ,]+([-\d.]+)[ ,]+([-\d.]+)[ ,]+([01])[ ,]*([01])[ ,]*([-\d.]+)[ ,]*([-\d.]+)", body) for n in arc]
        size = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}[upper]
        if upper == "Z":
            if parts and parts[-1]:
                x, y = parts[-1][0]
                parts[-1].append((x, y))
            continue
        for i in range(0, len(v), size):
            step = v[i:i + size]
            old = (x, y) if command.islower() else (0, 0)
            if upper == "H":
                x = old[0] + step[0]
            elif upper == "V":
                y = old[1] + step[0]
            else:
                x, y = old[0] + step[-2], old[1] + step[-1]
            if upper == "M" and i == 0:
                parts.append([])
            parts[-1].append((x, y))
    return parts


class Shape:
    """One drawn element with its final style and its place in the figure."""
    __slots__ = ("node", "kind", "style", "points", "parts", "text", "size", "clip")

    def box(self):
        xs, ys = [p[0] for p in self.points], [p[1] for p in self.points]
        return min(xs), min(ys), max(xs), max(ys)

    def paint(self, name):
        return rgb(self.style[name])


class Figure:
    def __init__(self, text):
        self.root = ET.fromstring(text)
        self.view = numbers(self.root.get("viewBox")) or [0, 0, *(numbers(self.root.get(k))[0] for k in ("width", "height"))]
        self.rules = parse_css(self.root)
        self.ids = {n.get("id"): n for n in self.root.iter() if n.get("id")}
        self.shapes = []
        self.walk(self.root, dict(START), (1, 0, 0, 1, 0, 0))

    def style_of(self, node, parent):
        style = {k: parent[k] for k in INHERITED}
        own = {k: node.get(k) for k in INHERITED if node.get(k) is not None}
        names, tag = (node.get("class") or "").split(), node.tag.replace(NS, "")
        for is_class, name, values in self.rules:
            if name in names if is_class else name == tag:
                own.update({k: v for k, v in values.items() if k in INHERITED})
        for k, _, v in (p.partition(":") for p in (node.get("style") or "").split(";")):
            if k.strip() in INHERITED:
                own[k.strip()] = v.strip()
        style.update({k: v for k, v in own.items() if v != "inherit"})
        for k in ("fill", "stroke"):
            if style[k].lower() == "currentcolor":
                style[k] = style["color"]
        return style

    def walk(self, node, parent, m):
        tag = node.tag.replace(NS, "") if isinstance(node.tag, str) else ""
        if tag in ("", "defs", "title", "desc", "style", "metadata", "mask", "clipPath", "marker", "pattern", "symbol"):
            return
        style = self.style_of(node, parent)
        if node.get("transform"):
            m = product(m, matrix(node.get("transform")))
        n = lambda key: float(re.match(r"[-\d.eE]+", node.get(key, "0"))[0]) * (
            self.view[2 if key in ("x", "width") else 3] / 100 if node.get(key, "").endswith("%") else 1)
        parts = None
        if tag == "rect":
            x, y, w, h = n("x"), n("y"), n("width"), n("height")
            parts = [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]]
        elif tag in ("circle", "ellipse"):
            x, y, rx, ry = n("cx"), n("cy"), n("r") or n("rx"), n("r") or n("ry")
            parts = [[(x + rx * math.cos(a * math.pi / 8), y + ry * math.sin(a * math.pi / 8)) for a in range(16)]]
        elif tag == "line":
            parts = [[(n("x1"), n("y1")), (n("x2"), n("y2"))]]
        elif tag in ("polyline", "polygon"):
            v = numbers(node.get("points"))
            parts = [list(zip(v[::2], v[1::2]))]
        elif tag == "path":
            parts = path_points(node.get("d", ""))
        elif tag == "text":
            shape_text = " ".join("".join(node.itertext()).split())
            size = numbers(style["font-size"])[0]
            first = next((t for t in node.iter() if t.get("x")), node)
            x, y = float((first.get("x") or "0").split()[0]), float((first.get("y") or node.get("y") or "0").split()[0])
            w = size * .53 * len(shape_text)
            left = x - w * {"start": 0, "middle": .5, "end": 1}[style["text-anchor"]]
            parts = [[(left, y - .72 * size), (left + w, y - .72 * size), (left + w, y), (left, y)]]
        if parts and any(parts):
            shape = Shape()
            shape.node, shape.kind, shape.style, shape.clip = node, tag, style, node.get("clip-path")
            shape.parts = [[(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x, y in part] for part in parts if part]
            shape.points = [p for part in shape.parts for p in part]
            shape.text = shape_text if tag == "text" else ""
            shape.size = size * math.hypot(m[0], m[1]) if tag == "text" else 0
            self.shapes.append(shape)
        elif tag not in ("text", "image", "use"):
            for child in node:
                self.walk(child, style, m)


def inside(x, y, part):
    hit = False
    for (x0, y0), (x1, y1) in zip(part, part[1:] + part[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


class Grounds:
    """What lies below a point: the filled areas drawn before a text, in both themes."""

    def __init__(self, figure, mapped, base):
        self.areas, self.mapped, self.base, self.figure = [], mapped, base, figure

    def add(self, shape):
        fill = shape.style["fill"]
        hatch = re.match(r"url\(#(.+)\)", fill)
        if hatch and hatch[1] in self.figure.ids:       # a hatch counts with its own ground, if it has one
            below = self.figure.ids[hatch[1]].find(NS + "rect")
            fill = below.get("fill", "none") if below is not None else "none"
        if shape.kind in ("text", "line", "polyline") or not (colour := rgb(fill)):
            return
        x0, y0, x1, y1 = shape.box()
        if (x1 - x0) * (y1 - y0) > 60:
            self.areas.append((x0, y0, x1, y1, shape.parts, colour, float(shape.style["fill-opacity"])))

    def at(self, x, y):
        """(colour as drawn, colour in the dark theme)"""
        stack = []
        for x0, y0, x1, y1, parts, colour, alpha in reversed(self.areas):
            if x0 <= x <= x1 and y0 <= y <= y1 and sum(inside(x, y, p) for p in parts) % 2:
                stack.append((colour, alpha))
                if alpha > .99:
                    break
        now, later = (1., 1., 1.), self.base
        for colour, alpha in reversed(stack):
            now, later = over(colour, alpha, now), over(self.mapped(colour), alpha, later)
        return now, later


def paired(colours):
    """Mark for text(): the colour of the light and of the dark picture, both as #rrggbb."""
    return "\x01{}|{}\x02".format(*colours)


# --- Two looks ------------------------------------------------------------------------

class Themed:
    """A figure whose colours are pairs. text(0) is the light picture, text(1) the dark one, text(2) switches by itself."""

    def __init__(self, source, path=""):
        self.path, self.figure = path, Figure(source)
        self.low, self.look = [], None                  # low: texts that are still hard to read, for check_figures.py
        self.photo = path in PHOTOS
        if self.photo:
            return self.render(PHOTOS[path])
        if path not in MATERIALS:
            self.look = figure_style.restyle(self.figure, path, BESIDE.get(path, []), sys.modules[__name__])
            self.low = self.look.low
            return self.other_words()
        root, shapes = self.figure.root, self.figure.shapes
        used = {c for s in shapes for k in ("fill", "stroke") if (c := s.paint(k))}
        self.used, self.pairs, self.material = used, {}, MATERIALS.get(path, {})
        grounds = Grounds(self.figure, self.mapped, rgb(PAPER[1]))
        fixes = []
        for shape in shapes:
            colour = shape.paint("fill")
            if shape.kind == "text" and shape.text and colour:
                fixes += self.text_fix(shape, colour, grounds)
            if shape.kind == "rect" and self.is_page(shape) and colour and oklch(colour)[0] > .93:
                shape.node.set("style", f"fill:{PAPER[0]};stroke:none")     # the page itself, without the frame some have
                shape.style.update(fill=PAPER[0], stroke="none")
            grounds.add(shape)
        skip = {n for tag in ("mask", "clipPath") for m in root.iter(NS + tag) for n in m.iter()}
        if root.get("fill") is None:                    # what has no colour at all is black
            root.set("fill", "#000000")
        for node in root.iter():
            if node in skip or not isinstance(node.tag, str):
                continue
            for key in PAINTS:
                if node.get(key) and not node.get(key).startswith("url("):
                    node.set(key, self.token(node.get(key), key == "stroke"))
            if node.get("style"):
                node.set("style", self.declarations(node.get("style")))
            if node.tag == NS + "style":
                node.text = self.declarations(node.text or "")
        self.other_words()
        for shape, now, later in fixes:
            shape.node.set("style", (shape.node.get("style", "").rstrip(";") + ";").lstrip(";") + f"fill:{self.pair(now, later)}")

    def other_words(self):
        for shape in self.figure.shapes:
            for old, new in WORDS.items():
                if old in shape.text and shape.node.text and old in shape.node.text:
                    shape.node.text = shape.node.text.replace(old, f"\x03{old}|{new}\x04")

    def render(self, picture):
        root, ink, used = self.figure.root, rgb("#15191d"), set()
        image = root.find(NS + "image")
        image.set("href", "data:image/avif;base64," + base64.b64encode(picture.read_bytes()).decode())
        ground = ET.Element(NS + "rect", {"width": root.get("width"), "height": root.get("height"), "fill": f"\x01{PAPER[0]}|{PAPER[1]}\x02"})
        root.insert(list(root).index(image), ground)
        for parent in list(root.iter()):
            for node in list(parent):
                if node is ground or node.tag == NS + "circle":     # the rings lie on the parts
                    continue
                fill, stroke, width = rgb(node.get("fill") or "none"), rgb(node.get("stroke") or "none"), float(node.get("stroke-width") or 1)
                if fill in (ink, rgb("#4f585f"), rgb("#b3261e")):
                    node.set("fill", self.pair(fill, dark(fill, used)))
                if stroke and width < 3 and stroke != rgb("#f4f5f6"):
                    later = dark(stroke, used)
                    node.set("stroke", self.pair(stroke, later))
                    if stroke == ink and "L" in node.get("d", ""):  # leader line
                        rim = ET.Element(NS + "path", {"d": node.get("d"), "fill": "none", "stroke": f"\x01none   |{PAPER[1]}\x02", "stroke-width": f"{width + 2.2:.2f}", "stroke-opacity": ".75"})
                        parent.insert(list(parent).index(node), rim)
                if stroke == rgb("#1b1e21") and width == 5:         # a black wire
                    parent.insert(list(parent).index(node), ET.Element(NS + "path", {"d": node.get("d"), "stroke": "\x01none   |#8d959b\x02", "stroke-width": "6.2"}))

    def is_page(self, shape):
        x0, y0, x1, y1 = shape.box()
        return (x1 - x0) * (y1 - y0) > .93 * self.figure.view[2] * self.figure.view[3]

    def mapped(self, c, stroke=False):
        key = (c, stroke)
        if key not in self.pairs:
            kept = stroke and self.material.get("stroke:" + hexed(c)) or self.material.get(hexed(c))
            self.pairs[key] = (light(c), rgb(kept) if kept else dark(c, self.used))
        return self.pairs[key][1]

    def text_fix(self, shape, colour, grounds):
        x0, y0, x1, y1 = shape.box()
        halo = shape.paint("stroke") if numbers(shape.style["stroke-width"])[:1] > [2] else None
        spots = [(halo, self.mapped(halo))] if halo else [grounds.at(x0 + (x1 - x0) * a, (y0 + y1) / 2) for a in (.1, .5, .9)]
        new = dark(colour, self.used)
        special = new != self.mapped(colour)            # the colour of a material is not for texts
        before, after = min(contrast(colour, a) for a, _ in spots), min(contrast(new, b) for _, b in spots)
        wanted = min(4.5, before)
        if after >= wanted - .02:
            return [(shape, light(colour), new)] if special else []
        fixed = readable(new, [b for _, b in spots], wanted)
        got = min(contrast(fixed, b) for _, b in spots)
        if got < wanted - .05:
            self.low.append((shape.text, round(before, 1), round(got, 1)))
        return [(shape, light(colour), fixed)]

    def pair(self, now, later):
        return paired((hexed(now), hexed(later)))

    def token(self, value, stroke=False):
        c = rgb(value)
        if c is None:
            return value
        return self.pair(light(c), self.mapped(c, stroke))

    def declarations(self, css):
        return re.sub(r"\b(fill|stroke|stop-color|flood-color|color)(\s*:\s*)([^;}]+)", lambda m: m[1] + m[2] + (m[3] if m[3].strip().startswith("url(") else self.token(m[3], m[1] == "stroke")), css)

    def text(self, look):
        source = ET.tostring(self.figure.root, encoding="unicode")
        if look == 2:
            source = re.sub(r"<text((?:(?!<text).)*?)</text>", self.two_captions, source, flags=re.S)
            return re.sub("\x01(.{7})\\|(.{7})\x02", lambda m: m[1] if m[1] == m[2] else f"light-dark({m[1]},{m[2]})", source)
        source = re.sub("\x03([^|\x04]*)\\|([^\x04]*)\x04", lambda m: m[look + 1], source)
        return re.sub("\x01(.{7})\\|(.{7})\x02", lambda m: m[look + 1], source)

    @staticmethod
    def two_captions(m):
        """A caption with other words per theme stands there twice, and one of the two is transparent."""
        if "\x03" not in m[0]:
            return m[0]
        return "".join(f'<text style="fill-opacity:var(--{name})"' + re.sub("\x03([^|\x04]*)\\|([^\x04]*)\x04", lambda w: w[k], m[1]) + "</text>"
                       for k, name in ((1, "day"), (2, "night")))


# --- Files and page -------------------------------------------------------------------

figures_file = __file__
BESIDE = {}                                             # figure: headings and captions of the pages that show it


def read_pages(pages):
    """pages: {path: Markdown text} of all pages, before the first figure is made."""
    BESIDE.clear()
    for page, text in pages.items():
        resolve = lambda link: posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(link)))
        for path, found in figure_style.neighbours(text, resolve).items():
            BESIDE.setdefault(path, []).extend(found)


def night(path):
    return path[:-4] + ".dark.svg"


def live(path):
    return path[:-4] + ".live.js"


@lru_cache(None)
def themed(path, source):
    return Themed(source, path)


def drawn(path, source):
    figure = themed(path, source)
    out = {path: figure.text(0), night(path): figure.text(1)}
    chart = None if figure.photo else charts.read(path, figure.figure)
    if chart:
        data = charts.pack(chart)
        root = figure.figure.root
        data["v"] = [round(v, 2) for v in figure.figure.view]
        for tag in ("title", "desc"):                   # the browser would show them as a tooltip; the page has the text
            for node in root.findall(NS + tag):
                root.remove(node)
        for key in ("width", "height", "role", "aria-labelledby"):
            root.attrib.pop(key, None)
        data["svg"] = re.sub(r">\s+<", "><", figure.text(2))
        out[live(path)] = f"(window.FIGURES??={{}})[{json.dumps(path)}]=" + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return {"files": out, "size": [round(v) for v in figure.look.figure.view[2:]] if figure.look else None}


@lru_cache(None)
def result(path, source):
    """drawn(), kept in site/cache until the figure, the words beside it or one of the modules here change."""
    photo = PHOTOS[path].read_bytes() if path in PHOTOS else b""
    return stored("figures", (path, source, BESIDE.get(path, []), photo), (figures_file, figure_style.__file__, charts.__file__), lambda: drawn(path, source))


def files(path, source):
    return result(path, source)["files"]


def html(path, source, alt, size, url, eager=False):
    """url: function from a file of the site to its address in the page. size: of the source, which the restyled figure cuts."""
    w, h = result(path, source)["size"] or size
    widget = config.WIDGETS.get(path)
    chart = f' data-figure="{markup.escape(path)}" data-live="{url(live(path))}"' if live(path) in files(path, source) and not widget else ""
    both = f'width="{w}" height="{h}" alt="{markup.escape(alt)}" decoding="async"'
    first = ' fetchpriority="high"' if eager else ""    # lazy also for the first one: a hidden picture must not be loaded
    before, after = "", ""
    if widget:
        name, high, middle, tall = widget
        before, after = f'<span class="widget" id="figure-{name}" data-widget="{name}" data-src="{url(f"theme/widgets/{name}.js")}" style="--high:{high};--middle:{middle};--tall:{tall}">', "</span>"
    return (f'{before}<span class="fig" style="--w:{w};--h:{h}"{chart}><img class="day" src="{url(path)}" {both} loading="lazy"{first}>'
            f'<img class="night" src="{url(night(path))}" {both} loading="lazy"{first}></span>{after}')
