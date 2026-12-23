"""The look of the site for the figures of the repository, applied when the site is built.

The generators of the figures each have their own font, boxes and colours. restyle() brings a figure into the design by rules,
so a new figure needs no entry here:

    lettering  one face for everything, the DIN face of the headings, in two weights. A picture cannot load the font of the
               page, so FACE names faces of the systems and SAME_HEIGHT gives a replacement the letter height of Bahnschrift,
               which also gives it nearly its widths. WIDTHS are the widths that every text is measured with.
    shapes     square corners, boxes as a line on paper, grey as in site.css
    colour     every colour becomes one of the greys or one of seven hues (HUES). Text is ink. A chart whose only colour is one
               series needs none and is drawn in ink. Colours that a caption or the figure names keep their hue.
    title      left out where heading or caption of the page say the same; then the drawing is cut to what is left

KINDS and EXCEPTIONS hold what cannot be seen from the drawing. What the rules do not know is collected in Look.unknown and
stops check.py.
"""
import math
import re
import unicodedata

FACE = "Bahnschrift, 'DIN Alternate', Inter, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
SAME_HEIGHT = ".507"        # the value of the font file; with it Bahnschrift itself keeps its size
NS = "{http://www.w3.org/2000/svg}"

# Light and dark. The greys are those of site.css, ochre, vermilion and blue in the light theme those of the copper layers (tools.css).
# Any two of the first six differ by at least 15 in OKLab x 100, by 8 for red- and green-blind readers, and have a contrast of 3 to the page.
GREYS = {"paper": ("#fcfcfd", "#15181b"), "fill": ("#eff1f2", "#1f2428"), "hair": ("#d9dde0", "#30373c"), "line": ("#9aa2a8", "#5a646c"),
         "stone": ("#bcc3c8", "#454e55"), "mid": ("#8a9298", "#7c868e"), "soft": ("#4f585f", "#a7b0b7"), "ink": ("#15191d", "#e6e9eb")}
HUES = {"blue": ("#2a67b0", "#5293cc"), "vermilion": ("#b04a28", "#d26e4e"), "teal": ("#009c8a", "#58c69b"), "ochre": ("#b98a12", "#dcb125"),
        "violet": ("#9c7ed3", "#8a4fbb"), "rose": ("#840a4a", "#fea9fc"), "alert": ("#b3261e", "#ff8f84")}
TOKENS = GREYS | HUES

# Default is a chart: colour tells series apart. In a diagram colour is decoration, in a drawing it names the kind of a part, in a
# wiring picture it is the colour of the wire.
KINDS = {
    "docs/assets/system-overview.svg": "diagram",
    "docs/assets/fault-places.svg": "diagram",
    "docs/assets/fault-detection/": "diagram",
    "docs/assets/can-edge-": "diagram",
    "docs/assets/hybrid-": "diagram",
    "docs/firmware/figures/impact-threshold/study-flow.svg": "diagram",
    "docs/firmware/figures/order-analysis/pipeline.svg": "diagram",
    "docs/assets/iis3dwb-xiao-wiring.svg": "wires",
    "docs/assets/mkigibv2-dil24.svg": "wires",
    "docs/assets/xiao-esp32s3-pinout.svg": "wires",
    "docs/assets/sensor-axes.svg": "wires",
    "hardware/v1/verification/layout-study-esp32s3/": "drawing",
    "hardware/v1/verification/outline-study/": "drawing",
    "hardware/v1/verification/sensorkopf.svg": "drawing",
    "hardware/v1/sensor-head/board/": "wires",
    "hardware/v1/sensor-head/mechanics/": "drawing",
    "hardware/v1/verification/power-path.svg": "drawing",
    "hardware/v1/verification/signal-paths.svg": "drawing",
    "hardware/v1/verification/si/figures/carrier-reference.svg": "copper",
    "hardware/v1/verification/si/figures/vibration-reference.svg": "copper",
}
COPPER = {"#1a9850": "teal", "#fdae61": "ochre", "#d73027": "alert", "#7f0000": "ink", "#80cdc1": "blue", "#7b3294": "violet", "#9fb3d1": "line"}
# title: keep or drop against the rule. colours: colour in the source -> token. move: shift of a text that lies on another one.
# overlap: texts that may lie on others.
EXCEPTIONS = {
    "docs/assets/system-overview.svg": {"title": "drop"},
    "hardware/v1/verification/outline-study/C-": {"title": "drop"},
    "hardware/v1/verification/layout-study-esp32s3/A-v11-underside.svg": {"overlap": ("P1 (top)",)},      # below another part, as on the board
    "hardware/v1/verification/spice/figures/i2c_rise.svg": {"move": {"70 %": (0, 11)}},
    "hardware/v1/verification/spice/figures/speed_abuse_dc.svg": {"move": {"24 V": (-32, 0)}},
    "hardware/v1/verification/spice/figures/speed_transient_20k.svg": {"move": {"VIL": (-30, 0)}},
    "hardware/v1/verification/sensorkopf.svg": {"colours": {"#2f7d4f": ("#2f7d4f", "#2f7d4f"), "#3a3f47": ("#3a3f47", "#0a0c0e"), "#222222": ("#222222", "#0a0c0e"),
                                                            "#f1dfae": "fill", "#1d5534": "soft"}},
    "hardware/v1/sensor-head/board/layout.svg": {"colours": {"#d9822b": "ochre"}},                   # VS beside CS
    "hardware/v1/sensor-head/mechanics/section.svg": {"colours": {"#2f7d4f": ("#2f7d4f", "#2f7d4f"), "#1a7329": "teal", "#f3e4b8": "fill"}},
    "hardware/v1/verification/si/figures/carrier-reference.svg": {"colours": COPPER},
    "hardware/v1/verification/si/figures/vibration-reference.svg": {"colours": COPPER},
}
# Hues by their angle in OKLCH, and the words that name them in captions.
ANGLES = ((12, "rose"), (33, "alert"), (66, "vermilion"), (115, "ochre"), (215, "teal"), (278, "blue"), (325, "violet"), (361, "rose"))
WORDS = {"blue": "blue", "orange": "vermilion", "vermilion": "vermilion", "vermillion": "vermilion", "green": "teal", "teal": "teal", "yellow": "ochre",
         "violet": "violet", "purple": "violet", "pink": "rose", "red": "alert"}
ELEMENTS = set("svg g defs title desc style metadata rect line circle ellipse path polyline polygon text tspan marker pattern clipPath mask a use symbol".split())

# Widths in thousandths of the font size, the same in every weight of Bahnschrift. Characters without an entry count as OTHER.
WIDTHS = {}
OTHER = 560
for width, letters in (
    (179, "'‘’"), (213, '·'), (220, '′'), (228, ',.:;'), (244, '¹'), (252, 'iìíîï'), (269, 'j \xa0!¡'), (276, 'I|¦ÌÍÎÏ•'), (285, '¸'),
    (291, 'l[]`´'), (314, '²f'), (320, '“”„'), (327, 't'), (334, '1³'), (340, '()º'), (345, 'ª'), (361, '{}°'), (379, '"/\\'), (389, '¨'),
    (413, '¿'), (418, '″'), (425, '<r'), (430, '>*?'), (436, '¯_'), (460, '='), (480, '-¢T÷yýÿ'), (496, 'zcç'), (501, 'v↑↓«»7Y^¥×Ý'), (506, 'J'),
    (514, '69~2x'), (520, 's¬'), (529, '+±3kaàáâãäå'), (537, 'eèéêëðdgq'), (545, '5Zbpþβoòóôõöø'), (550, '≈≠≤≥0'), (556, 'ßuùúûü–Fhnñ'),
    (564, '8−X'), (570, '4αL'), (576, '¤§$'), (584, '…V'), (593, '£σµμ'), (599, 'EÈÉÊË'), (617, 'SCÇ'), (624, 'PÞ#'), (643, 'KBGOÒÓÔÕÖØΩ'),
    (648, 'AÀÁÂÃÄÅΔ'), (653, '&RUÙÚÛÜD'), (658, 'Q'), (668, 'φ'), (679, '½HÐ'), (685, '¼%'), (690, '¶'), (699, '©®NÑ'), (705, '¾'), (714, '∞'),
    (728, 'ω'), (750, '✓'), (774, 'w'), (780, 'M'), (818, '✗'), (835, 'æ'), (848, 'W'), (857, 'm—'), (891, '@'), (978, 'Æ'), (1001, '←→↔'),
):
    WIDTHS |= dict.fromkeys(letters, width)


# --- Texts of the pages around a figure -----------------------------------------------

COMMON = set("a an and are as at be by for from how in into is it its of on one or per that the this to under what where which who why with".split())


def words(text):
    """The words that matter, without endings, so that "layers" and "layer" are the same."""
    text = unicodedata.normalize("NFKD", text.lower()).replace("²", "2")
    return {re.sub(r"(ing|ed|es|s|e)$", "", w) if len(w) > 3 else w for w in re.findall(r"[a-z0-9.]*[a-z0-9]", text)} - COMMON


def neighbours(markdown, resolve):
    """{figure: [(heading above, caption below)]} of one page. resolve makes a path of the repository from a link."""
    found, heading, lines = {}, "", markdown.split("\n")
    for i, line in enumerate(lines):
        if m := re.match(r"#+\s+(.*)", line):
            heading = m[1]
        for link in re.findall(r"!\[[^\]]*\]\(([^)\s]+\.svg)\)", line):
            below = next((text for text in lines[i + 1:] if text.strip()), "")
            found.setdefault(resolve(link), []).append((heading, below if re.match(r"\*\*?[^*]", below) and line.strip().startswith(("!", "[!")) else ""))
    return found


# --- One figure -----------------------------------------------------------------------

def number(text):
    m = re.match(r"[-+]?[\d.]+", text or "")
    return float(m[0]) if m else 0.


class Look:
    """restyle() of one figure. tools: the module figures with its colour functions, given to avoid a circle of imports."""

    def __init__(self, figure, path, beside, tools):
        self.figure, self.path, self.t = figure, path, tools
        self.beside = beside
        self.kind = next((k for part, k in KINDS.items() if path.startswith(part)), "chart")
        self.exception = next((e for part, e in EXCEPTIONS.items() if path.startswith(part)), {})
        self.unknown, self.low = [], []
        self.shapes = [s for s in figure.shapes if s.kind != "text" or s.text]
        self.texts = [s for s in self.shapes if s.kind == "text"]
        self.page = [s for s in self.shapes if s.kind == "rect" and self.covers(s)]
        self.scale = min(1, 800 / figure.view[2])        # the figure stands in a column of about 800 pixels
        self.learn_colours()
        self.lettering()
        title = self.title()
        if title:
            self.remove(title)
        self.paint()
        self.corners()
        self.fit()
        self.air()
        self.cut()
        self.inspect()

    def covers(self, s):
        x0, y0, x1, y1 = s.box()
        return (x1 - x0) * (y1 - y0) > .93 * self.figure.view[2] * self.figure.view[3] and self.is_pale(s.paint("fill"))

    # Colour
    def lch(self, c):
        return self.t.oklch(c)

    def is_pale(self, c):
        return c is not None and self.lch(c)[0] > .86

    def hue(self, c):
        """Name of the hue, None for a grey; the slate greys of some generators count as grey."""
        L, C, H = self.lch(c)
        if C < .018 or L < .86 and C < (.03 if self.kind == "chart" else .045) or 215 < H < 278 and C < .066 and L < (.6 if self.kind == "chart" else .86) or L > .975:
            return None
        return next(name for limit, name in ANGLES if H < limit)

    def learn_colours(self):
        """Which hues carry data, their main lightness, and which of them can be ink."""
        t, count, ink, grey = self.t, {}, False, False
        for s in self.shapes:
            if s.kind == "text" or s in self.page:
                continue
            for name in ("fill", "stroke"):
                c = s.paint(name)
                if not c:
                    continue
                hue = self.hue(c)
                if hue:
                    count.setdefault(hue, {}).setdefault(c, 0)
                    count[hue][c] += 1
                elif s.kind != "line" and (name == "fill" and s.kind != "rect" or s.kind in ("polyline", "path") and name == "stroke" and s.style["fill"] == "none"):
                    L = self.lch(c)[0]
                    ink, grey = ink or L < .42, grey or .42 <= L < .8 and s.kind == "polyline"
        strong = {h: {c: n for c, n in cs.items() if not self.is_pale(c)} for h, cs in count.items()}
        # The darkest one that is not rare is the main colour of a hue, the others are its steps.
        self.main = {h: min((self.lch(c)[0] for c, n in cs.items() if 4 * n >= max(cs.values())), default=.58) for h, cs in strong.items()}
        said = " ".join([s.text for s in self.texts] + [text for pair in self.beside for text in pair]).lower()
        self.named = {hue for word, hue in WORDS.items() if re.search(rf"\b{word}\b", said)}
        self.token, self.forest = {h: h for h in count}, set()
        if self.kind != "chart":
            return
        greens = strong.get("teal", {})                     # a dark green beside the usual one
        if any(self.lch(c)[2] > 160 for c in greens):
            self.forest = {c for c in greens if self.lch(c)[2] < 156}
            self.main["teal"] = max(self.lch(c)[0] for c in greens if c not in self.forest) if greens else .58
        same = {h: {s.kind for s in self.shapes for name in ("fill", "stroke") if s.kind != "text" and (c := s.paint(name)) and self.hue(c) == h} for h in ("alert", "vermilion")}
        if same["alert"] & same["vermilion"] and "rose" not in count:       # too close to each other for two lines or two bars
            self.token["alert"] = "rose"
        free = [h for h in count if h not in self.named]
        steps = {h: max(map(lambda c: self.lch(c)[0], cs), default=0) - min(map(lambda c: self.lch(c)[0], cs), default=0) for h, cs in strong.items()}
        if not ink and len(count) == 1 and free and not (grey and steps[free[0]] > .06):
            self.token[free[0]] = "ink"
        elif not ink and len(count) == 2 and "blue" in free and steps["blue"] < .06:
            self.token["blue"] = "ink"

    def mixed(self, token, other, share):
        return tuple(self.t.hexed(self.t.over(self.t.rgb(b), share, self.t.rgb(a))) for a, b in zip(TOKENS[token], TOKENS[other]))

    def step(self, c, hue, thin=False):
        """The hue, lighter or darker as in the source beside its main colour."""
        if c in self.forest:
            return TOKENS["ink"]
        token, L, main = self.token[hue], self.lch(c)[0], self.main[hue]
        if abs(L - main) < .06:
            return TOKENS[token]
        if L > main:                                        # a line needs more contrast than an area
            share = (L - main) / (.985 - main)
            return self.mixed(token, "paper", min(.64, .15 + .72 * share) if thin else min(.86, .22 + .72 * share))
        return self.mixed(token, "ink", min(.6, .2 + .6 * (main - L) / (main - .2)))

    def grey(self, c, name, shape):
        L = self.lch(c)[0]
        steps = ((.975, "paper"), (.92, "fill"), (.86, "hair"), (.74, "line"), (.5, "mid"), (.36, "soft"), (0, "ink"))
        if name == "stroke":
            steps = ((.975, "paper"), (.84, "hair"), (.66, "line"), (.5, "mid"), (.4, "soft"), (0, "ink"))
        token = next(t for limit, t in steps if L > limit or not limit)
        if self.kind == "drawing" and token == "line":
            token = "stone" if name == "fill" else "line"
        if name == "fill" and token in ("fill", "hair") and self.framed(shape) and shape.kind == "rect" and self.kind != "drawing":
            token = "paper"
        return TOKENS[token]

    @staticmethod
    def framed(shape):
        return shape.style["stroke"] not in ("none", "transparent")

    def wanted(self, shape, name):
        """Pair of colours for the fill or stroke of a shape, None for none."""
        c = shape.paint(name)
        if c is None:
            return None
        if token := self.exception.get("colours", {}).get(self.t.hexed(c)):
            return TOKENS[token] if isinstance(token, str) else token
        if shape in self.page:
            return TOKENS["paper"]
        hue, pale = self.hue(c), self.is_pale(c)
        if self.kind == "diagram" and name == "fill" and pale and not self.framed(shape) and shape.kind == "rect":
            return TOKENS["paper" if id(shape) in self.cards else "fill"]
        if hue is None:
            return self.grey(c, name, shape)
        if self.kind == "chart":
            box = name == "fill" and pale and self.framed(shape) and shape.kind == "rect"
            return TOKENS["paper"] if box else self.step(c, hue, name == "stroke" or shape.kind in ("circle", "polygon"))
        if name == "fill" and pale:
            return TOKENS["paper" if self.framed(shape) else "fill"]
        if self.kind == "diagram":
            if hue == "alert" or hue in self.named:
                return TOKENS[hue]
            if name == "stroke" and pale:
                return TOKENS["hair"]
            return TOKENS["ink" if hue not in ("vermilion", "ochre") else "mid" if name == "fill" else "soft"]
        if self.kind == "drawing" and hue == "teal" and hue not in self.named:
            return TOKENS["ink"]
        return TOKENS[hue]

    def text_colour(self, shape):
        c = shape.paint("fill")
        L, hue = self.lch(c)[0], self.hue(c)
        if hue and self.kind == "wires" or hue == "alert" and self.kind != "chart":
            return TOKENS[hue]
        if L > .86:
            return TOKENS["paper"]
        strong = number(shape.style["font-weight"]) >= 600 or shape.style["font-weight"] == "bold"
        return TOKENS["ink" if L < .43 or hue and strong else "soft"]

    def paint(self):
        """Writes the colours as pairs. Every colour of an attribute or a class gets the pair that most of its shapes want; a
        shape that wants another one gets it as its own style."""
        t = self.t
        self.cards = {id(s) for s in self.shapes if s.kind == "rect" and s not in self.page and self.kind == "diagram" and not self.framed(s)
                      and sum(self.within(x, s) for x in self.texts) > 1}
        want, votes = {}, {}
        for s in self.shapes:
            for name in ("fill", "stroke"):
                c = s.paint(name)
                if c is None or s.kind == "text" and name == "fill":
                    continue
                pair = want[id(s), name] = self.wanted(s, name)
                per = votes.setdefault((name, c), {})
                per[pair] = per.get(pair, 0) + 1
        areas = []
        for s in self.shapes:                               # texts against what was drawn below them
            if s.kind == "text":
                if s.paint("fill"):
                    pair = want[id(s), "fill"] = self.legible(s, self.text_colour(s), areas, want)
                    per = votes.setdefault(("fill", s.paint("fill")), {})
                    per[pair] = per.get(pair, 0) + 1
            else:
                self.add_area(s, areas, want)
        self.most = {key: max(per, key=per.get) for key, per in votes.items()}
        root = self.figure.root
        skip = {n for tag in ("mask", "clipPath") for m in root.iter(NS + tag) for n in m.iter()}
        if root.get("fill") is None:
            root.set("fill", "#000000")
        for node in root.iter():
            if node in skip or not isinstance(node.tag, str):
                continue
            for key in t.PAINTS:
                if node.get(key) and not node.get(key).startswith("url("):
                    node.set(key, self.replaced(node.get(key), key))
            if node.get("style"):
                node.set("style", self.declarations(node.get("style")))
            if node.tag == NS + "style":
                node.text = self.declarations(node.text or "")
        for s in self.shapes:
            own = {}
            for name in ("fill", "stroke"):
                if (id(s), name) in want and want[id(s), name] != self.most[name, s.paint(name)]:
                    own[name] = t.paired(want[id(s), name])
            if s in self.page:
                own = {"fill": t.paired(TOKENS["paper"]), "stroke": "none"}
            if id(s) in self.cards:
                own |= {"stroke": t.paired(TOKENS["line"]), "stroke-width": "1"}
            self.set(s, own)

    def set(self, shape, values):
        if values:
            old = dict(p.split(":", 1) for p in (shape.node.get("style") or "").split(";") if ":" in p)
            shape.node.set("style", ";".join(f"{k.strip()}:{v}" for k, v in (old | values).items()))

    def replaced(self, value, key):
        c = self.t.rgb(value)
        if c is None:
            return value
        name = "stroke" if key == "stroke" else "fill"
        pair = self.most.get((name, c)) or self.most.get(("stroke" if name == "fill" else "fill", c))
        if not pair:                                        # only in a pattern, an arrow head or an unused class
            hue = self.hue(c)
            token = self.exception.get("colours", {}).get(self.t.hexed(c))
            pair = TOKENS[token] if isinstance(token, str) else token if token else self.grey(c, "stroke", None) if hue is None else TOKENS[self.token.get(hue, hue)]
        return self.t.paired(pair)

    def declarations(self, css):
        return re.sub(r"(?<![\w-])(fill|stroke|stop-color|flood-color|color)(\s*:\s*)([^;}]+)", lambda m: m[1] + m[2] + (m[3] if m[3].strip().startswith("url(") else self.replaced(m[3], m[1])), css)

    def add_area(self, s, areas, want):
        t, fill = self.t, s.style["fill"]
        pair, alpha = want.get((id(s), "fill")), float(s.style["fill-opacity"]) * number(s.node.get("opacity") or "1")
        if (hatch := re.match(r"url\(#(.+)\)", fill)) and hatch[1] in self.figure.ids:
            below = self.figure.ids[hatch[1]].find(NS + "rect")     # a hatch counts with its own ground, if it has one
            c = below is not None and t.rgb(below.get("fill", "none"))
            alpha *= number(below.get("fill-opacity") or below.get("opacity") or "1") if c else 1
            pair = c and (TOKENS[self.token.get(self.hue(c), "mid")] if self.hue(c) else self.grey(c, "fill", s))
        if s.kind in ("line", "polyline") or not pair:
            return
        x0, y0, x1, y1 = s.box()
        if (x1 - x0) * (y1 - y0) > 60:
            areas.append((x0, y0, x1, y1, s.parts, [t.rgb(p) for p in pair], alpha))

    def legible(self, s, pair, areas, want):
        t = self.t
        x0, y0, x1, y1 = self.box(s)
        halo = want.get((id(s), "stroke")) if number(s.style["stroke-width"]) > 2 else None
        out = []
        for look in (0, 1):
            grounds = [t.rgb(halo[look])] if halo else []
            for a in () if halo else (.08, .5, .92):
                x, y, colour, stack = x0 + (x1 - x0) * a, (y0 + y1) / 2, t.rgb(TOKENS["paper"][look]), []
                for ax, ay, bx, by, parts, pairs, alpha in reversed(areas):
                    if ax <= x <= bx and ay <= y <= by and sum(t.inside(x, y, p) for p in parts) % 2:
                        stack.append((pairs[look], alpha))
                        if alpha > .99:
                            break
                for top, alpha in reversed(stack):
                    colour = t.over(top, alpha, colour)
                grounds.append(colour)
            worst = lambda c: min(t.contrast(t.rgb(c), g) for g in grounds)
            best = pair[look]
            if worst(best) < 4.5 and pair not in GREYS.values():     # a colour that means something keeps its hue
                best = t.hexed(t.readable(t.rgb(best), grounds, 4.5))
            if worst(best) < 4.5:
                best = max((TOKENS["ink"][look], TOKENS["paper"][look], "#0a0c0e", "#ffffff"), key=lambda c: worst(c) + (c in (TOKENS["ink"][look], TOKENS["paper"][look])))
            if worst(best) < 4:
                self.low.append((s.text, look, round(worst(best), 1)))
            out.append(best)
        return tuple(out)

    # Lettering
    def lettering(self):
        root = self.figure.root
        for node in root.iter():
            for key in ("font-family", "letter-spacing", "font-style"):
                node.attrib.pop(key, None)
            if node.get("font-weight"):
                node.set("font-weight", self.weight(node.get("font-weight")))
            for holder in ("style", None):
                css = node.get("style") if holder else node.text if node.tag == NS + "style" else None
                if css:
                    css = re.sub(r"(?<![\w-])(font-family|letter-spacing|font-style)\s*:[^;}]*;?", "", css)
                    css = re.sub(r"(?<![\w-])font-weight\s*:\s*([\w.]+)", lambda m: f"font-weight:{self.weight(m[1])}", css)
                    if holder:
                        node.set("style", css)
                    else:
                        node.text = css
        self.set(type("Root", (), {"node": root}), {"font-family": FACE, "font-size-adjust": SAME_HEIGHT, "text-rendering": "geometricPrecision"})
        self.sizes = {}
        for s in self.texts:                                # large lettering comes down to the size of the text on the page
            shown = s.size * self.scale
            self.sizes[id(s)] = 1.
            if shown > 14.5:
                self.resize(s, (14.5 + (shown - 14.5) * .3) / shown)

    @staticmethod
    def weight(value):
        return "600" if value in ("bold", "bolder") or number(value) >= 550 else "400"

    def resize(self, s, factor):
        """factor to the size in the source"""
        self.sizes[id(s)] = factor
        own = number(s.style["font-size"])
        self.set(s, {"font-size": f"{own * factor:.4g}px"})
        for n in s.node.iter(NS + "tspan"):
            if n.get("font-size"):
                n.set("font-size", f"{number(n.get('font-size')) * factor:.4g}")

    def width(self, s):
        """Of the text in its new face, in the units of the figure."""
        letters = " ".join(s.text.split())
        return sum(WIDTHS.get(ch, OTHER) for ch in letters) / 1000 * s.size * self.sizes[id(s)]

    def box(self, s, width=None):
        """Bounding box of a text; the points of the shape are its corners with an estimated width."""
        (x0, y0), (x1, y1), _, (x3, y3) = s.points
        w = width or self.width(s)
        old = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5 or 1
        ux, uy = (x1 - x0) / old, (y1 - y0) / old
        vx, vy = uy, -ux                                    # up, seen from the text
        shift = {"start": 0, "middle": .5, "end": 1}[s.style["text-anchor"]]
        ax, ay = x3 + ux * old * shift, y3 + uy * old * shift
        size = s.size * self.sizes[id(s)]
        left, right, top, bottom = -w * shift, w * (1 - shift), .76 * size, -.2 * size
        corners = [(ax + ux * a + vx * b, ay + uy * a + vy * b) for a in (left, right) for b in (bottom, top)]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        return min(xs), min(ys), max(xs), max(ys)

    def within(self, text, shape):
        a, b, c, d = self.box(text)
        x0, y0, x1, y1 = shape.box()
        return x0 < (a + c) / 2 < x1 and y0 < (b + d) / 2 < y1

    def fit(self):
        """Lettering that suits its place: smaller where it would leave its box, larger where a wide figure is shown reduced."""
        for text, (dx, dy) in self.exception.get("move", {}).items():
            for s in self.texts:
                if s.text == text:
                    self.move(s, dx, dy)
        groups = {}
        for s in self.texts:
            groups.setdefault((s.style["font-size"], self.sizes[id(s)], round(s.size, 2)), []).append(s)
        self.solid = [(s, s.box()) for s in self.shapes if s.kind != "text" and s not in self.page and not (s.kind == "line" and self.lch(s.paint("stroke") or (0, 0, 0))[0] > .8)
                      and max(s.box()[2] - s.box()[0], s.box()[3] - s.box()[1]) > 3]
        self.solid = self.solid if len(self.solid) < 700 else []
        holders = {id(s): self.holder(s) for s in self.texts}
        if self.scale < .97:
            limit = 99.                                     # small lettering stays smaller than the next larger one
            last = None
            for (*_, size), group in sorted(groups.items(), key=lambda g: -g[0][2]):
                old = self.sizes[id(group[0])]
                shown = size * old * self.scale
                before = self.touching(group)
                if last and size < last[0]:
                    limit = min(limit, last[1] * (size / last[0]) ** .5)
                last = size, size * old
                line = {id(s): s.points[3][1] for s in self.texts}
                if any(b in line and abs(line[a] - line[b]) < 2 for a, b in before):
                    continue                                # already close to a neighbour on its line
                for step in range(int(min(1.3, 12.5 / shown, limit / (size * old)) * 20), 20, -1):
                    for s in group:
                        self.sizes[id(s)] = old * step / 20
                    if self.touching(group) <= before and all(self.excess(s, holders[id(s)]) <= 1 for s in group if holders[id(s)]):
                        for s in group:
                            self.resize(s, old * step / 20)
                        last = size, size * old * step / 20
                        break
                    for s in group:
                        self.sizes[id(s)] = old
        tight = {}
        for s in self.texts:                                # all texts of one kind in boxes of one width shrink together
            if box := holders[id(s)]:
                key = s.style["font-size"], s.style["font-weight"], round(box[2] - box[0])
                tight.setdefault(key, []).append((self.excess(s, box), s))
        self.across = {id(s) for members in tight.values() for e, s in members if e >= 1.34}    # crosses its box on purpose
        for members in tight.values():
            most = max((e for e, _ in members if e < 1.34), default=0)
            if most > 1:
                for _, s in members:
                    self.resize(s, self.sizes[id(s)] / most)

    def holder(self, s):
        """The box a text stands in, no highlighted range of a chart."""
        a, b, c, d = self.box(s)
        x, y, high = (a + c) / 2, (b + d) / 2, d - b
        if self.turned(s):
            return None
        found = [box for box in (q.box() for q in self.shapes if q.kind == "rect" and q not in self.page) if box[0] < x < box[2] and box[1] < y < box[3] and box[2] - box[0] > high]
        if self.kind == "chart":
            found = [box for box in found if box[3] - box[1] < 4 * high]
        return min(found, key=lambda box: (box[2] - box[0]) * (box[3] - box[1]), default=None)

    def excess(self, s, box):
        """Width of the text in relation to the room it has in its box."""
        a, _, c, _ = self.box(s)
        edge = min(4, .06 * (box[2] - box[0]))
        room = {"start": box[2] - a, "end": c - box[0], "middle": 2 * min((a + c) / 2 - box[0], box[2] - (a + c) / 2)}[s.style["text-anchor"]] - edge * (2 if s.style["text-anchor"] == "middle" else 1)
        return (c - a) / max(1, room)

    @staticmethod
    def turned(s):
        return abs(s.points[1][1] - s.points[0][1]) > .1

    def touching(self, group):
        """Pairs of a text of the group and something it lies on, or a text that is too close."""
        found, mine = set(), {id(s) for s in group}
        boxes, gap = [(s, self.box(s)) for s in self.texts], 14 / self.scale
        for s, (a, b, c, d) in boxes:
            if id(s) not in mine:
                continue
            for o, (e, f, g, h) in boxes:
                if o is not s and a - gap < g and e < c + gap and b - 1 < h and f < d + 1:
                    found.add((id(s), id(o)))
            for o, (e, f, g, h) in self.solid:
                if a - 5 < g and e < c + 5 and b < h and f < d and not (e <= a and c <= g and f <= b and d <= h):
                    found.add((id(s), id(o)))
            if s.kind == "text" and (a < self.figure.view[0] or c > self.figure.view[0] + self.figure.view[2]):
                found.add((id(s), 0))
        return found

    def air(self):
        """A legend or note right below the title of an axis moves down with everything below it."""
        if self.kind != "chart":
            return
        for s in sorted(self.texts, key=lambda s: s.points[3][1]):
            a, _, c, base = self.box(s)[0], 0, self.box(s)[2], s.points[3][1]
            if self.turned(s) or s.style["text-anchor"] != "middle":
                continue
            near = [o for o in self.texts if o.style["text-anchor"] == "start" and 0 < o.points[3][1] - base < 1.5 * o.size and self.box(o)[0] < c and a < self.box(o)[2]]
            if not near:
                continue
            first = min(near, key=lambda o: o.points[3][1])
            edge = first.points[3][1] - .95 * first.size
            low = [o for o in self.shapes if o not in self.page and sum(o.box()[1::2]) / 2 > edge]
            if all(o.kind in ("text", "rect", "line", "circle") and o.box()[3] - o.box()[1] < 20 and not o.node.get("transform") for o in low) and all(o.box()[3] < edge + 6 for o in self.shapes if o not in low and o not in self.page):
                down = round(1.75 * first.size - (first.points[3][1] - base))
                for o in low:
                    self.move(o, 0, down)
                self.figure.view[3] += 14
                return

    def move(self, s, dx, dy):
        for node in s.node.iter() if s.kind == "text" else [s.node]:
            for key in ("x", "x1", "x2", "cx", "y", "y1", "y2", "cy"):
                if node.get(key):
                    node.set(key, f"{number(node.get(key)) + (dx if 'x' in key else dy):g}")
        s.parts = [[(x + dx, y + dy) for x, y in part] for part in s.parts]
        s.points = [p for part in s.parts for p in part]

    # Title
    def title(self):
        """The headline, when it says no more than heading and caption on every page of the figure."""
        if not self.texts:
            return None
        big = max(s.size for s in self.texts)
        found = [s for s in self.texts if s.size > .85 * big and s.style["text-anchor"] == "start" and self.weight(s.style["font-weight"]) == "600"]
        first = min(found, key=lambda s: s.box()[1], default=None)
        if not first or first.box()[1] > min(s.box()[1] for s in self.texts) + big or any(s is not first and s.size == first.size and abs(s.box()[3] - first.box()[3]) < 2 for s in found) \
                or any(s.kind == "rect" and s not in self.page and self.within(first, s) for s in self.shapes):
            return None                                     # headings of several panels
        rule = self.exception.get("title")
        if rule:
            return first if rule == "drop" else None
        mine = words(first.text)
        for heading, caption in self.beside:
            share = len(mine & words(heading + " " + caption)) / max(1, len(mine))
            if share < (.4 if caption else .6):
                return None
        return first if self.beside else None

    def remove(self, s):
        for parent in self.figure.root.iter():
            if s.node in list(parent):
                parent.remove(s.node)
        self.texts.remove(s)
        self.shapes.remove(s)

    # Form
    def corners(self):
        for s in self.shapes:
            if s.kind == "rect" and (s.node.get("rx") or s.node.get("ry")) and self.kind != "drawing":
                for key in ("rx", "ry"):
                    s.node.attrib.pop(key, None)
            elif s.kind == "path" and self.kind == "chart" and s.style["fill"] != "none" and len(s.parts) == 1 and 4 < len(s.points) < 12:
                x0, y0, x1, y1 = s.box()                    # a bar with rounded ends
                if "transform" not in s.node.attrib and min(x1 - x0, y1 - y0) > 1 and all(min(x - x0, x1 - x) < 6 and min(y - y0, y1 - y) < 6 for x, y in s.points) and re.search("[aqAQ]", s.node.get("d")):
                    s.node.set("d", f"M{x0:g} {y0:g}H{x1:g}V{y1:g}H{x0:g}Z")

    def cut(self):
        """The view becomes what is drawn, so that a figure begins at the edge of the text."""
        X, Y, W, H = self.figure.view
        boxes = []
        for s in self.shapes:
            if s in self.page:
                continue
            x0, y0, x1, y1 = self.box(s) if s.kind == "text" else self.reach(s)
            if x1 > X and x0 < X + W and y1 > Y and y0 < Y + H:     # a text may be a little wider than before
                boxes.append((x0, y0, x1, y1) if s.kind == "text" else (max(X, x0), max(Y, y0), min(X + W, x1), min(Y + H, y1)))
        if not boxes or any(n.tag in (NS + "use", NS + "image") for n in self.figure.root.iter()):
            return
        x0, y0, x1, y1 = min(b[0] for b in boxes) - 1, min(b[1] for b in boxes) - 2, max(b[2] for b in boxes) + 2, max(b[3] for b in boxes) + 2
        x0, y0, x1, y1 = int(x0 // 1), int(y0 // 1), int(-(-x1 // 1)), int(-(-y1 // 1))
        self.figure.view = [x0, y0, x1 - x0, y1 - y0]
        root = self.figure.root
        root.set("viewBox", f"{x0} {y0} {x1 - x0} {y1 - y0}")
        root.set("width", str(x1 - x0))
        root.set("height", str(y1 - y0))

    def inspect(self):
        """What a new figure may bring that the rules have no answer for, as messages for check_figures.py."""
        if strange := sorted({ch for s in self.texts for ch in s.text if ch not in WIDTHS and not ch.isspace()}):
            self.unknown.append(f"no width in figure_style.WIDTHS for {' '.join(strange)}")
        if tags := sorted({n.tag.replace(NS, "") for n in self.figure.root.iter() if isinstance(n.tag, str)} - ELEMENTS):
            self.unknown.append(f"no rule for the elements {', '.join(tags)}")
        for s in self.texts:
            box = self.holder(s)
            if box and self.excess(s, box) > 1.03 and id(s) not in self.across:
                self.unknown.append(f"{s.text!r} is wider than its box")
        known = self.exception.get("overlap", ())
        for i, s in enumerate(self.texts):
            a, b, c, d = self.box(s)
            for o in self.texts[i + 1:]:
                e, f, g, h = self.box(o)
                if min(c, g) - max(a, e) > 2 and min(d, h) - max(b, f) > .25 * min(d - b, h - f) and not {s.text, o.text} & set(known):
                    self.unknown.append(f"{s.text!r} lies on {o.text!r}")
        there = {h for s in self.shapes for name in ("fill", "stroke") if (c := s.paint(name)) and (h := self.hue(c)) and self.token.get(h) == h}
        for hue in self.named - there - ({"alert"} if "vermilion" in there else set()):
            self.unknown.append(f"text or caption name a colour that is not there: {', '.join(w for w, h in WORDS.items() if h == hue)}")
        if self.kind == "chart":
            used = {}
            for s in self.shapes:
                for name in ("fill", "stroke"):
                    c = s.paint(name)
                    if s.kind != "text" and c and self.hue(c) and not self.is_pale(c):
                        used.setdefault(self.wanted(s, name), set()).add(c)
            for same in used.values():
                a = min(same)
                if far := [c for c in same if self.distance(a, c) > .16]:
                    self.unknown.append(f"{self.t.hexed(a)} and {self.t.hexed(far[0])} become the same colour")

    def distance(self, a, b):
        (l, c, h), (m, d, i) = self.lch(a), self.lch(b)
        turn = math.radians(h - i)
        return math.sqrt((l - m) ** 2 + c * c + d * d - 2 * c * d * math.cos(turn))

    def reach(self, s):
        x0, y0, x1, y1 = s.box()
        half = number(s.style["stroke-width"]) / 2 if self.framed(s) else 0
        if s.kind == "path" and re.search("[aA]", s.node.get("d", "")):
            half += min(max((number(r) for r in re.findall(r"[aA]\s*([\d.]+)", s.node.get("d"))), default=0), max(x1 - x0, y1 - y0) / 2)
        return x0 - half, y0 - half, x1 + half, y1 + half


def restyle(figure, path, beside, tools):
    return Look(figure, path, beside, tools)
