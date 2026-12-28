"""Reads the data charts among the figures back into axes, series and bars, for the live version in the browser.

The charts come from the generators of this repository (tools/research, scripts, hardware/v1/verification) and are built
alike: tick labels in a row, grid lines, series with one colour, a legend of small marks with a text to the right. The
scale of an axis is fitted to its tick labels and used only when every label lies within the rounding of its number.
Charts whose scale is not certain stay pictures. check_figures.py compares the readings with the printed numbers and with
the CSV files behind the figures.
"""
import math
import re

# Not read, with the reason. Everything else is tried; what has no certain axis is left out by read() itself.
PICTURES = {
    "docs/assets/bearing/envelope-chain.svg": "has its own interactive version, bearing-chain.js",
    "docs/assets/bearing/fault-orders.svg": "schematic",
    "docs/assets/bearing/impact-train.svg": "schematic signal",
    "docs/assets/bearing/shaft-vs-bearing-comb.svg": "schematic, every position is printed",
    "docs/assets/chain-resampler.svg": "schematic",
    "docs/assets/chain-welch.svg": "schematic",
    "docs/assets/chain-capture-ring.svg": "schematic",
    "docs/assets/chain-cycle.svg": "interactive figure",
    "docs/assets/chain-response.svg": "interactive figure",
    "docs/assets/chain-leakage.svg": "interactive figure",
    "docs/assets/module-map.svg": "matrix, every value is printed",
    "docs/assets/recording-store-ring.svg": "table of chunks, every number is printed",
    "docs/assets/spi-fault-runs.svg": "marks of two shapes, the values stand in the tables of the log",
    "docs/assets/interfaces/frame-info.svg": "table, every value is printed",
    "docs/assets/interfaces/preset-triggers.svg": "operated as an interactive figure",
    "docs/assets/interfaces/data-rate.svg": "operated as an interactive figure",
    "docs/assets/competitors/positioning.svg": "sorted by judgement, no scale",
    "docs/assets/competitors/matrix.svg": "table, every state is drawn",
    "docs/assets/competitors/battery-claims.svg": "claimed ranges with their words, not a series",
    "docs/firmware/figures/interval-energy/cycle-strip.svg": "interactive on the site, every value is printed",
    "docs/firmware/figures/interval-energy/path-to-target.svg": "interactive on the site, every value is printed",
    "docs/assets/opt-catalogue.svg": "sorted by judgement, no scale",
    "hardware/v1/verification/speed-levels.svg": "every limit and margin is printed, the widget speed-levels shows it live",
    "hardware/v1/verification/si/figures/cable-margin.svg": "the widget sensor-cable shows it live",
    "docs/firmware/figures/order-analysis/order-map.svg": "every position is printed",
    "docs/firmware/figures/order-analysis/confusion.svg": "table, every value is printed",
    "docs/firmware/figures/order-analysis/detection-matrix.svg": "table, every value is printed",
    "docs/firmware/figures/order-analysis/speed-range.svg": "limits are printed",
    "docs/firmware/figures/order-analysis/speed-error.svg": "has its own interactive version, bearing-tolerance.js",
    "docs/assets/band-thresholds.svg": "example, every limit is printed",
    "docs/assets/signal-features.svg": "synthetic signals, shown as an interactive figure",
    "docs/firmware/figures/impact-threshold/trade-off-learning-time.svg": "shown as an interactive figure",
    "docs/assets/hybrid-vergleich.svg": "every value is printed",
    "docs/assets/hybrid-histogramm.svg": "every value is printed",
    "docs/assets/perf-latency.svg": "two scales in one figure, every value is printed",
    "docs/assets/perf-static-ram.svg": "every value is printed in the table below the bars",
    "docs/research/figures/bearing-detection.svg": "every value is printed",
    "docs/research/figures/real-bearings/scores-per-record.svg": "has its own interactive version, bearing-records.js",
    "docs/research/figures/drift-warning.svg": "every value is printed",
    "docs/research/figures/rail-measurement-ranges.svg": "every value is printed",
    "docs/research/figures/rail-vivid-tradeoff.svg": "every value is printed",
    "docs/research/figures/2026-12-18/branch-timeline.svg": "dots are stacked for display, positions are not exact",
    "docs/research/figures/factory-data/machines.svg": "one mark per measurement in ten rows, the reader mixes up two rows",
    "docs/research/figures/factory-data/motor-history.svg": "date axis with month names; every dot carries its date and value",
    "docs/research/figures/factory-data/record-length.svg": "the step 'whole record' is not read; every dot carries its counts",
    "docs/research/figures/factory-data/rolling-elements.svg": "date axis in one half; every dot carries its value",
    "docs/research/figures/value-scatter.svg": "one mark per bearing on six rows and a logarithmic scale; every dot carries its value",
    "docs/research/figures/wheel-phase-and-track-position.svg": "schematic signal",
    "hardware/v1/sensor-head/board/schematic.svg": "circuit diagram, no axis",
}
# Bars whose generator draws them 2 px shorter than their value, as a gap to the neighbour.
GAPS = {"docs/assets/perf-": 2, "docs/firmware/figures/interval-energy/charge": 2, "docs/research/figures/2026-12-18/energy-charge": 2}
# Names of series that the figure explains in its caption or subtitle instead of beside the mark, by colour.
THRESHOLD = "docs/firmware/figures/impact-threshold/"
SAID = {
    THRESHOLD + "knock-timeline.svg": {"#191919": "window with an impact", "#a3a3a3": "background only", "#257de0": "new rule line (v2)", "#f47230": "stage A line"},
    THRESHOLD + "learned-set-lines.svg": {"#a3a3a3": "below the split", "#257de0": "above the split"},
    THRESHOLD + "v3-growing-fault.svg": {"#191919": "fault impact", "#a3a3a3": "normal window", "#ec4647": "v3: smallest impact that triggers",
                                         "#257de0": "v2: smallest impact that triggers"},
    "docs/firmware/figures/order-analysis/review-ball-2x.svg": {"#8a8a8a": "before", "#00b894": "after"},
}

NUMBER = re.compile(r"[≈~+]?\s*([-−–+]?\d[\d,]*\.?\d*(?:e[-+]?\d+)?)\s*(%|°|[a-zµ]{1,3}|V|kHz|Hz|KiB|years?)?$")


def number(text):
    """(value, half of the last digit, unit) of a tick label, or None."""
    m = NUMBER.match(text.strip())
    if not m:
        return None
    digits = m[1].replace(",", "").replace("−", "-").replace("–", "-")
    decimals = len(digits.partition("e")[0].partition(".")[2])
    return float(digits), .5 * 10 ** -decimals, m[2] or ""


def fit(points):
    """Straight line through (position, value): offset, slope."""
    n, sx, sy = len(points), sum(p for p, _ in points), sum(v for _, v in points)
    slope = (n * sum(p * v for p, v in points) - sx * sy) / (n * sum(p * p for p, _ in points) - sx * sx)
    return (sy - slope * sx) / n, slope


class Axis:
    """Position to value. kind: linear, log or steps (named positions)."""

    def __init__(self, ticks, kind, a=0., b=0., unit="", name="", steps=()):
        self.ticks, self.kind, self.a, self.b, self.unit, self.name, self.steps = ticks, kind, a, b, unit, name, steps

    def value(self, position):
        v = self.a + self.b * position
        return 10 ** v if self.kind == "log" else v

    def packed(self):
        if self.kind == "steps":
            return {"n": self.name, "u": self.unit, "steps": [[round(p, 1), t] for p, t in self.steps]}
        ticks = [[round(p, 1), NUMBER.match(t.strip())[1].replace("-", "−")] for p, t in self.ticks]
        return {"n": self.name, "u": self.unit, "a": float(f"{self.a:.7g}"), "b": float(f"{self.b:.7g}"), "at": ticks, **({"log": 1} if self.kind == "log" else {})}


def calibrate(ticks, says_log=False):
    """Axis from [(position, text)], or None when the scale is not certain."""
    read = [(p, number(t)) for p, t in ticks]
    if len(read) < 2 or any(n is None for _, n in read):
        return None
    unit = next((n[2] for _, n in read if n[2]), "")
    read.sort()
    values = [n[0] for _, n in read]
    if values != sorted(set(values)) and values != sorted(set(values), reverse=True):
        return None
    found = []
    for kind in ("linear", "log"):
        if kind == "log" and min(values) <= 0:
            continue
        f = math.log10 if kind == "log" else float
        a, b = fit([(p, f(v)) for p, v in zip((p for p, _ in read), values)])
        worst = 0
        for p, (v, half, _) in read:                    # distance in pixels beyond the rounding of the label
            slack = abs(f(v + half) - f(v)) / abs(b) if abs(v - round(v, 9)) < 1e-9 and half < .5 else 0
            worst = max(worst, abs((f(v) - a) / b - p) - min(slack, 4))
        found.append((worst, kind, a, b))
    worst, kind, a, b = min(found)
    if len(read) == 2:                                  # two labels fit every scale: only decades on an axis that says log
        decades = all(abs(math.log10(v) - round(math.log10(v))) < 1e-9 for v in values if v > 0)
        if not (says_log and min(values) > 0 and decades):
            return None
        worst, kind, a, b = next(f for f in found if f[1] == "log")
    elif len(found) == 2 and max(found)[0] < 3 * worst + 1:
        return None                                     # both scales would fit
    return Axis(ticks, kind, a, b, unit) if worst < .7 else None


def split_title(text):
    """('Runtime', 'days') from 'Runtime (days)', 'window peak, m/s² (log)', 't / ns' or 'armed time in min'."""
    text = "" if text == "mA / V" else text              # two units on one scale; the names of the series carry them
    text = re.sub(r"\s*(?:\(log[^)]*\)|\(one window[^)]*\)|, log scale|; 0 drawn at the left edge|· logarithmic scale|, log(?=\)))", "", text).strip()
    for pattern in (r"(.*?)\s*\(([^()]{1,14})\)$", r"(.*), (m/s²|g|V)$", r"(t) / (\w+)$", r"(.*) in (min|s|ms|g|KiB)$"):
        if m := re.match(pattern, text):
            return m[1], "%" if m[2].startswith("% of") else m[2]
    return re.sub(r"\s*\([^()]{15,}\)$", "", text), ""


class Chart:
    def __init__(self, path, figure):
        self.path, self.figure = path, figure
        self.shapes = [s for s in figure.shapes if s.kind != "text" or s.text]
        self.texts = [s for s in self.shapes if s.kind == "text"]
        self.panels, self.series = [], []
        self.gap = next((v for k, v in GAPS.items() if path.startswith(k)), 0)
        self.said = SAID.get(path, {})
        self.titles = []
        self.find_panels()
        self.find_keys()
        for panel in self.panels:
            self.find_data(panel)
        self.panels = [p for p in self.panels if p["points"] or p["rows"]]
        axes = [(k, p[k]) for p in self.panels for k in "xy" if p[k]]
        for k, axis in axes:                            # stacked and paired panels name a shared axis only once
            other = next((o for j, o in axes if j == k and o.name and o.kind == axis.kind and (k == "x" or [t for _, t in o.ticks] == [t for _, t in axis.ticks])), None)
            if not axis.name and other:
                axis.name, axis.unit = other.name, axis.unit or other.unit
        if len(self.panels) == 1:
            self.panels[0]["title"] = ""
        for p in self.panels:                           # rows of marks: what stands to the left of them
            heights = sorted({round((s.box()[1] + s.box()[3]) / 2, 1) for shapes in p["points"].values() for s in shapes if s.kind not in ("polyline", "path") or s.box()[2] - s.box()[0] < 16})
            if p["points"] and p["y"] is None and p["x"].kind != "steps":
                p["lanes"] = [(y, " · ".join(self.row_label(p, y - 5, y + 5, [(h - 5, h + 5) for h in heights]))) for y in heights]
                p["lanes"] = [(y, t) for y, t in p["lanes"] if t]

    # Axes and panels
    @staticmethod
    def turned(shape):
        return shape.points[0][0] == shape.points[1][0] or abs(shape.points[1][0] - shape.points[0][0]) < abs(shape.points[1][1] - shape.points[0][1])

    @staticmethod
    def anchor(shape):
        """Place of a text: x of its anchor and y of its base line."""
        x0, _, x1, y1 = shape.box()
        return {"start": x0, "middle": (x0 + x1) / 2, "end": x1}[shape.style["text-anchor"]], y1

    def lines(self, upright):
        out = []
        for s in self.shapes:
            if s.kind == "line":
                (x0, y0), (x1, y1) = s.points
                if upright and abs(x0 - x1) < .05 and abs(y0 - y1) > .05:
                    out.append((x0, min(y0, y1), max(y0, y1)))
                elif not upright and abs(y0 - y1) < .05 and abs(x0 - x1) > .05:
                    out.append((y0, min(x0, x1), max(x0, x1)))
            elif s.kind == "rect" and s.style["fill"] == "none":
                x0, y0, x1, y1 = s.box()
                out += [(x0, y0, y1), (x1, y0, y1)] if upright else [(y0, x0, x1), (y1, x0, x1)]
            elif upright and s.kind == "rect" and s.box()[3] - s.box()[1] > 70 and s.box()[2] - s.box()[0] < 60:
                x0, y0, x1, y1 = s.box()                # highlighted ranges are as high as the panel
                out += [(x0, y0, y1), (x1, y0, y1)]
        return out

    def groups(self, down):
        """Tick labels that stand below (down) or beside each other."""
        found = {}
        for s in self.texts:
            if not self.turned(s) and number(s.text):
                x, y = self.anchor(s)
                found.setdefault((round(x if down else y, 1), s.style["text-anchor"], s.style["font-size"], s.style["fill"]), []).append((y if down else x, s))
        return [(place, sorted(v, key=lambda t: t[0])) for (place, *_), v in found.items() if len(v) >= (1 if down else 3)]

    def find_panels(self):
        upright, level = self.lines(True), self.lines(False)
        rows = []
        for y, members in self.groups(False):
            anchor = members[0][1].style["text-anchor"]
            parts, last = [[]], None                    # side by side panels: numbers start again
            for x, s in members:
                v = number(s.text)[0]
                if last is not None and v <= last:
                    parts.append([])
                parts[-1].append((x, s))
                last = v
            for part in parts:
                ticks = [(x, s.text) for x, s in part]
                if anchor != "middle":                  # left aligned labels: centred on a frame of the panel
                    frame = next(((a, b) for h, a, b in level if h < y and abs((a - ticks[0][0]) - (b - ticks[-1][0])) < .2 and 0 < a - ticks[0][0] < 15), None)
                    if not frame:
                        continue
                    ticks = [(x + frame[0] - ticks[0][0], t) for x, t in ticks]
                title = self.title_below(ticks, y)
                axis = calibrate(ticks, "log" in title)
                if not axis and len(ticks) >= 3:
                    axis = Axis(ticks, "steps", steps=ticks, unit=number(ticks[0][1])[2] and "")
                if axis:
                    name, unit = split_title(title)
                    axis.name, axis.unit = name, axis.unit or unit
                    rows.append((y, axis, [s for _, s in part]))
        self.titles += [s for _, _, members in rows for s in members]
        columns = []
        for x, members in self.groups(True):
            if members[0][1].style["text-anchor"] == "middle":
                continue
            ticks, spans = [], []
            for y, s in members:
                near = [(abs(h - (y - s.size * .35)), h, a, b) for h, a, b in level if abs(h - (y - s.size * .35)) < 3.2 and a > x - 2 and a - x < 40]
                if near:
                    _, h, a, b = min(near)
                    ticks.append((h, s.text, s))
                    spans.append((a, max(q for _, _, p, q in near if abs(p - a) < 1)))
            # stacked panels: the numbers start again
            part, parts = [], []
            for t, span in zip(ticks, spans):
                if part and number(t[1])[0] >= number(part[-1][0][1])[0]:
                    parts.append(part)
                    part = []
                part.append((t, span))
            parts.append(part)
            for part in parts:
                if part:
                    columns.append(([t for t, _ in part], min(s[0] for _, s in part), max(s[1] for _, s in part)))
        for ticks, left, right in columns:
            top, bottom = min(t[0] for t in ticks), max(t[0] for t in ticks)
            title = self.title_beside(left, top, bottom)
            axis = calibrate([(p, t) for p, t, _ in ticks], "log" in title)
            name, unit = split_title(title)
            if axis:
                axis.name, axis.unit = name, axis.unit or unit
            for h, a, b in upright:                     # the panel ends where its upright lines end
                if left - 1 <= h <= right + 1 and a <= bottom and b >= top and b - a < 500:
                    top, bottom = min(top, a), max(bottom, b)
            x = self.axis_below(rows, left, right, bottom)
            self.add_panel((left, top, right, bottom), x, axis, [t for _, _, t in ticks])
        for y, axis, _ in rows:                         # panels without a scale upwards: bars, rows of points
            if any(p["x"] is axis for p in self.panels):
                continue
            first, last = axis.ticks[0][0], axis.ticks[-1][0]
            free = max((h for h, other, _ in rows if h < y - 5 and other.ticks[0][0] < last and other.ticks[-1][0] > first), default=0)       # below the labels of the panel above
            spans = [(a, b) for h, a, b in upright if first - 1 <= h <= last + 1 and b <= y and y - b < 40 and b - a > 20 and a > free]
            if not spans:
                continue
            top, bottom = min(a for a, _ in spans), max(b for _, b in spans)
            step = axis.ticks[1][0] - first
            right = max([h for h, a, b in upright if first - 1 <= h and a <= bottom <= b + 2 and h < last + .6 * step] + [last])
            self.add_panel((first, top, right, bottom), axis, None, [])
            at = {round(p) for p, _ in axis.ticks}      # more panels above that share the labels
            higher = {}
            for h, a, b in upright:
                if round(h) in at and b < top and b - a > 20:
                    higher.setdefault((a, b), set()).add(round(h))
            for (a, b), found in sorted(higher.items()):
                own = any(b < self.anchor(t)[1] < top and round(self.anchor(t)[0]) in at for t in self.texts if number(t.text))
                if len(found) >= len(at) - 1 and not own:
                    self.add_panel((first, a, right, b), axis, None, [])

    def add_panel(self, box, x, y, labels):
        if x is None and y is None:
            return
        self.panels.append({"box": box, "x": x, "y": y, "points": {}, "rows": [], "title": self.title_above(box)})
        self.titles += labels

    def axis_below(self, rows, left, right, bottom):
        fitting = [(y, axis) for y, axis, _ in rows if y > bottom - 2 and all(left - 2 <= p <= right + 2 for p, _ in axis.ticks)]
        if fitting:
            y, axis = min(fitting, key=lambda r: r[0])
            between = [s for s in self.texts if number(s.text) and not self.turned(s) and left - 60 < self.anchor(s)[0] < left and bottom + 12 < self.anchor(s)[1] < y - 25]
            return axis if y - bottom < 40 or between else None
        named = {}
        for s in self.texts:                            # names below the panel instead of numbers
            x, y = self.anchor(s)
            if s.style["text-anchor"] == "middle" and left < x < right and 0 < y - bottom < 32 and not self.turned(s):
                named.setdefault(round(y), []).append((x, s))
        for y in sorted(named):
            if len(named[y]) > 1:
                self.titles += [s for _, s in named[y]]
                return Axis([], "steps", steps=sorted((x, s.text) for x, s in named[y]))
        return None

    def title_below(self, ticks, y):
        middle = (ticks[0][0] + ticks[-1][0]) / 2
        best = [(self.anchor(s)[1], s) for s in self.texts if s.style["text-anchor"] == "middle" and not self.turned(s) and not number(s.text)
                and 8 < self.anchor(s)[1] - y < 45 and ticks[0][0] < self.anchor(s)[0] < ticks[-1][0] + 1 and abs(self.anchor(s)[0] - middle) < .35 * (ticks[-1][0] - ticks[0][0])]
        best += [(self.anchor(s)[1], s) for s in self.texts if re.match(r"t / \w+$", s.text) and 8 < self.anchor(s)[1] - y < 45 and ticks[0][0] < self.anchor(s)[0] < ticks[-1][0]]
        return min(best, key=lambda t: t[0])[1].text if best else ""

    def title_beside(self, left, top, bottom):
        turned = [(abs((s.box()[1] + s.box()[3]) / 2 - (top + bottom) / 2), s) for s in self.texts if self.turned(s) and 0 < left - s.box()[0] < 110]
        return min(turned, key=lambda t: t[0])[1].text if turned else ""

    def title_above(self, box):
        """Bold line that belongs to one of several panels."""
        bold = [s for s in self.texts if s.style["font-weight"] in ("600", "650", "700", "bold")]
        largest = [s for s in bold if s.size >= max(t.size for t in bold) - .01]
        above = [(box[1] - self.anchor(s)[1], s) for s in bold if largest != [s] and -4 < box[1] - self.anchor(s)[1] < 60
                 and -260 < s.box()[0] - box[0] < (box[2] - box[0]) * .8 and not number(s.text)]
        return min(above, key=lambda t: t[0])[1].text if above else ""

    # Legend
    @staticmethod
    def look(shape):
        """What tells a series apart: colour, dashes, and for marks the form."""
        fill, stroke = shape.style["fill"], shape.style["stroke"]
        if fill.startswith("url"):
            return fill, "hatch", False
        solid = shape.paint("fill")
        line = shape.kind in ("line", "polyline") or shape.kind == "path" and not solid
        colour = shape.paint("stroke") if line or not solid else solid
        if line:
            return colour, "line", shape.style["stroke-dasharray"] not in ("none", "")
        form = "circle" if shape.kind in ("circle", "ellipse") else "rect" if shape.kind == "rect" or shape.kind == "path" else "polygon"
        if form == "polygon":
            x0, y0, x1, y1 = shape.box()
            form += f"{len(shape.points)}{'v' if shape.points[0][1] > (y0 + y1) / 2 + .5 else '^'}"
        if form == "circle" and not solid:
            form = "ring"
        return colour, form, False

    def find_keys(self):
        """Marks with a text to the right of them."""
        self.keys = []
        for s in self.shapes:
            if s.kind == "text":
                continue
            x0, y0, x1, y1 = s.box()
            if x1 - x0 > 30 or y1 - y0 > 16:
                continue
            for t in self.texts:
                left, top, _, base = t.box()
                if t.style["text-anchor"] == "start" and 1 < left - x1 < 15 and abs((y0 + y1) / 2 - (base - .35 * t.size)) < 5 and not self.turned(t):
                    in_panel = any(p["box"][0] - 1 < x0 < p["box"][2] and p["box"][1] - 15 < y0 < p["box"][3] for p in self.panels)
                    if in_panel and s.kind != "line" or number(t.text) and (in_panel or s.kind not in ("circle", "line")):
                        continue
                    self.keys.append({"mark": s, "text": t, "look": self.look(s), "more": []})
        for key in self.keys:                           # small second line of an entry
            left, _, _, base = key["text"].box()
            for t in self.texts:
                if abs(t.box()[0] - left) < 1 and 6 < t.box()[3] - base < 1.4 * key["text"].size and t.size < key["text"].size and not any(k["text"] is t for k in self.keys):
                    key["more"].append(t)

    def key_for(self, shape, panel):
        """Legend entry of a drawn element; with entries of the same look the one beside the same panel."""
        colour, form, dashed = self.look(shape)
        same = [k for k in self.keys if k["look"][0] == colour and k["mark"] is not shape]
        exact = [k for k in same if k["look"][1:] == (form, dashed)]
        if form == "line":
            same = exact or [k for k in same if k["look"][1] != "line"]
        elif len(same) > 1 and exact:
            same = exact
        if len(same) > 1:
            top, bottom = panel["box"][1], panel["box"][3]
            own = [k for k in same if top - 5 <= k["mark"].box()[1] <= bottom and k["mark"].box()[0] > panel["box"][0]]
            same = own or same
        return same[0] if same else None

    @staticmethod
    def name_of(key):
        """First sentence of a legend entry."""
        return re.split(r"\. (?=[A-Z])", key["text"].text)[0]

    def series_for(self, name, look, key):
        for i, s in enumerate(self.series):
            if s["name"] == name and (s["key"] is key or not key) and s["look"][0] == look[0]:
                return i
        self.series.append({"name": name, "look": look, "key": key, "shapes": []})
        return len(self.series) - 1

    # Data
    def find_data(self, panel):
        x0, y0, x1, y1 = panel["box"]
        bars, lines, marks, thin = [], [], [], []
        in_rows = self.has_bars(panel)
        keyed = {id(k["mark"]) for k in self.keys}
        for s in self.shapes:
            if s.kind == "text" or id(s) in keyed:
                continue
            a, b, c, d = s.box()
            if c < x0 - 3 or a > x1 + 3 or d < y0 - 6 or b > y1 + 6:
                continue
            w, h, look = c - a, d - b, self.look(s)
            if s.kind == "line":
                thin.append(s)
            elif s.kind == "polyline" or s.kind == "path" and s.style["fill"] == "none":
                if len(s.points) > 2 and "C" not in s.node.get("d", "").upper():
                    lines.append(s)
            elif in_rows:
                if s.kind in ("rect", "path") and 5 < h < 32 and h < .5 * (y1 - y0) and look[1] != "hatch":
                    bars.append(s)
            elif s.kind == "circle" or w < 15 and h < 15 and abs(w - h) < 3.5 or s.kind == "path" and w < 15 and h < 15:
                marks.append(s)
        if bars:
            self.find_rows(panel, bars)
            return
        if panel["x"] is None and panel["y"] is None:
            return
        for s in lines + marks:
            key, colour = self.key_for(s, panel), self.look(s)[0]
            if key is None and s in marks:              # points on a line belong to the line
                line = next((l for l in lines if self.look(l)[0] == colour), None)
                key = line and self.key_for(line, panel)
            name = self.name_of(key) if key else self.direct_label(s, panel) if s in lines else None
            if name is None:
                name = self.said.get(self.colour_name(colour))
            if name is None and s in marks and any(self.look(l)[0] == colour for l in lines):
                name = next((self.series[i]["name"] for i, m in panel["points"].items() if any(self.look(l)[0] == colour for l in m if l in lines)), None)
            if name is None and lines == [s]:
                name = ""
            if name is None:
                continue
            index = self.series_for(name, self.look(s), key)
            self.series[index]["shapes"].append(s)
            panel["points"].setdefault(index, []).append(s)
        for s in thin:                                  # range bars and stems in the colour of a series
            for i in panel["points"]:
                if self.series[i]["look"][0] == self.look(s)[0] and not self.look(s)[2]:
                    self.series[i]["shapes"].append(s)
                    break

    def has_bars(self, panel):
        """Bars start at zero, at least two of them, and there is no scale upwards."""
        if panel["y"] or not panel["x"] or panel["x"].kind != "linear":
            return False
        zero, (_, y0, _, y1) = -panel["x"].a / panel["x"].b, panel["box"]
        starts = [s for s in self.shapes if s.kind in ("rect", "path") and s.style["fill"] != "none" and 5 < s.box()[3] - s.box()[1] < 32 and s.box()[2] - s.box()[0] > 16
                  and min(abs(s.box()[0] - zero), abs(s.box()[2] - zero)) < 1 and y0 - 3 < s.box()[1] and s.box()[3] < y1 + 3]
        return len(starts) > 0

    @staticmethod
    def colour_name(colour):
        return "#" + "".join(f"{round(v * 255):02x}" for v in colour) if isinstance(colour, tuple) else ""

    def direct_label(self, line, panel):
        """A text right after the last point of a line."""
        x, y = line.points[-1]
        near = []
        for t in self.texts:
            left, top, _, base = t.box()
            if t.style["text-anchor"] == "start" and 2 < left - x < 24 and abs((top + base) / 2 - y) < 12 and not number(t.text):
                near.append((abs((top + base) / 2 - y), t))
        if near:
            text = min(near, key=lambda n: n[0])[1]
            self.keys.append({"mark": None, "text": text, "look": self.look(line), "more": []})
            return text.text
        return None

    def row_label(self, panel, y0, y1, rows):
        """What stands to the left of a row, beside this panel or left of the first one: heading, group, name."""
        left = panel["box"][0]
        others = [p["box"] for p in self.panels if p["box"][0] < left - 5 and p["box"][1] < y1 and p["box"][3] > y0]
        between = max((b[2] for b in others), default=-1)
        first = min([b[0] for b in others] + [left])
        wide = [t for t in self.texts if t.style["font-weight"] == "600" and t.style["text-anchor"] == "start" and t.box()[0] < left < t.box()[2]
                and not any(a - 9 < t.box()[3] - .35 * t.size < b + 9 for a, b in rows)]       # headings may reach over the panel
        near = [t for t in self.texts if between + 12 < t.box()[0] and t.box()[2] < left + 2 + .04 * (t.box()[2] - t.box()[0]) or t in wide]     # widths are estimates
        own = any(self.words_of(near, panel, a, b, rows) for a, b in rows)      # names of another panel only without own ones
        return self.words_of(near, panel, y0, y1, rows) if own else self.words_of([t for t in self.texts if t.box()[2] < first + 2], panel, y0, y1, rows)

    def words_of(self, texts, panel, y0, y1, rows):
        middle, words, columns = (y0 + y1) / 2, [], {}
        legend = [k["text"] for k in self.keys]
        for t in texts:
            x, y = self.anchor(t)
            if not self.turned(t) and t not in self.titles and t not in legend and panel["box"][1] - 30 < y < panel["box"][3] + 6:
                columns.setdefault((round(x), t.style["text-anchor"], t.style["font-size"], t.style["font-weight"], t.style["fill"]), []).append((y - .35 * t.size, t))
        names = max(columns.values(), key=len, default=[])
        for key, members in sorted(columns.items()):
            if len(members) < len(names) and names and all(min(abs(y - other) for other, _ in names) < 2 for y, _ in members):
                line = min((y for y, _ in names), key=lambda y: abs(y - middle))        # a group name on the line of its first row
                above = [(y, t) for y, t in members if y < line + 2]
                if above:
                    words.insert(0, max(above, key=lambda a: a[0])[1].text)
                continue
            larger = [y for k, v in columns.items() for y, t in v if k[0] == key[0] and k[1] == key[1] and t.size > members[0][1].size]
            if larger and all(any(0 < y - other < 21 for other in larger) for y, _ in members):
                continue                                # small second line of another label
            beside = sum(any(a - 9 < y < b + 9 for a, b in rows) for y, _ in members)
            if beside < len(members) / 2 or key[3] in ("600", "700") and len(members) < len(rows) / 2.5 and beside < len(members):
                above = [(middle - y, t) for y, t in members if y < y0 + 2]
                if above and len(members) > 1:          # headings above their rows
                    words.insert(0, min(above, key=lambda a: a[0])[1].text)
                continue
            y, t = min(members, key=lambda m: abs(m[0] - middle))
            if abs(y - middle) < 28:
                words.append(t.text)
        return words

    def find_rows(self, panel, bars):
        axis = panel["x"]
        x0, _, x1, _ = panel["box"]
        whole = {"Records": "records", "Windows": "windows"}.get(axis.name)
        axis.unit = whole or axis.unit
        self.counts = axis.unit == "%"                  # numbers without a unit on a share are counts
        if not axis.unit and (m := re.search(r"\((% points|%|KiB)", panel["title"])):
            axis.unit = m[1]
        zero = (0 - axis.a) / axis.b
        track = [b for b in bars if b.box()[2] - b.box()[0] > .97 * (x1 - x0) and self.key_for(b, panel) is None]
        bars = [b for b in bars if b not in track]
        lanes = {}
        for b in bars:
            _, y0, _, y1 = b.box()
            lanes.setdefault(next((k for k in lanes if k[0] - .6 <= y0 and y1 <= k[1] + .6 or y0 <= k[0] + .6 and k[1] <= y1 + .6), (y0, y1)), []).append(b)
        spans = sorted(lanes)
        for (y0, y1), members in sorted(lanes.items()):
            members.sort(key=lambda b: (b.box()[0], -b.box()[2]))
            row = {"words": self.row_label(panel, y0, y1, spans), "y": (min(b.box()[1] for b in members), max(b.box()[3] for b in members)), "bars": []}
            for i, b in enumerate(members):
                a, _, c, _ = b.box()
                nested = any(o is not b and o.box()[0] <= a + .1 and o.box()[2] >= c - .1 for o in members)
                following = next((o.box()[0] for o in members[i + 1:] if o.box()[0] >= c - .1), None)
                end = following if following is not None and following - c < 2.6 and not nested else c + self.gap
                if c <= zero + .5 and a < zero - .5:        # to the left of zero
                    a, end = c, a
                key = self.key_for(b, panel)
                name = self.name_of(key) if key else ""
                index = self.series_for(name, self.look(b), key)
                self.series[index]["shapes"].append(b)
                row["bars"].append({"series": index, "shape": b, "value": axis.b * (end - a),
                                    "step": .5 if whole else abs(axis.b) * (.05 if abs(c - a) > 1.1 or end == following else 1)})
            self.print_row(panel, row, members)
            if row["words"]:                            # values without a name would be a riddle
                panel["rows"].append(row)

    def print_row(self, panel, row, members):
        """Texts of the values: the number printed at a bar when it is the value of the bar, else the value read from the scale."""
        unit, row["total"], row["unmatched"] = panel["x"].unit, "", []
        for bar in row["bars"]:
            bar["text"], bar["note"], bar["printed"] = shown(bar["value"], bar["step"], unit), "", None
        for i, text in self.printed(members):
            bar, used = row["bars"][i], False
            found = [] if self.counts and "%" not in text else list(re.finditer(r"[-−+]?\d(?:[\d,]*\d)?(?:\.\d+)?", text))
            for m in found:
                value, half, _ = number(m[0])
                for b in [bar] + [b for b in row["bars"] if b is not bar and len(found) > 1]:
                    if b["printed"] is None and abs(value - b["value"]) <= half + 1.6 * b["step"]:
                        b["printed"], used = value, True
                        b["text"] = (m[0] if any(b["value"] < 0 for b in row["bars"]) else m[0].lstrip("+")).replace("-", "−") + (f" {unit[:-1] if value == 1 and unit in ('records', 'windows') else unit}" if unit else "")
                        break
            total = sum(b["value"] for b in row["bars"])
            if not used and len(row["bars"]) > 1 and i == len(members) - 1:
                m = re.search(r"\d[\d,]*\.?\d*", text)
                value, half, _ = number(m[0])
                if abs(value - total) <= half + sum(b["step"] for b in row["bars"]) and not (self.counts and "%" not in text):
                    last = row["bars"][-1]
                    if last["step"] > .1 * abs(panel["x"].b):       # drawn at its smallest width: the rest of the total
                        last["value"], last["step"] = max(0, value - total + last["value"]), half
                        last["text"] = shown(last["value"], last["step"], unit)
                    row["total"], used = f"{text} {unit}" if unit and not text.endswith(unit) else text, True
            if not used:
                bar["note"] = text
                m = re.match(r"(\d+) of (\d+)$", text)   # the share of the count; a bar for 0 is still drawn 2 pixels wide
                if m and unit == "%" and abs(100 * int(m[1]) / int(m[2]) - bar["value"]) < 2.1 * abs(panel["x"].b):
                    bar["text"] = shown(100 * int(m[1]) / int(m[2]), .05, unit) if int(m[1]) else "0 %"
                row["unmatched"].append(text)

    def printed(self, members):
        """[(bar, text)] of the texts on a bar or right beside it."""
        found = []
        for t in self.texts:
            a, _, c, base = t.box()
            if not re.search(r"\d", t.text) or t in self.titles or self.turned(t):
                continue
            middle, x = base - .35 * t.size, self.anchor(t)[0]
            for i, bar in enumerate(members):
                x0, y0, x1, y1 = bar.box()
                if not y0 - 1 < middle < y1 + 1 or abs(middle - (y0 + y1) / 2) > 3.5:
                    continue
                on = x0 < x < x1
                after = 0 < a - x1 < 16 and t.style["text-anchor"] == "start" and x1 >= max(m.box()[2] for m in members) - .1
                before = 0 < x0 - x < 8 and t.style["text-anchor"] == "end" and x0 <= min(m.box()[0] for m in members) + .1 and "%" in t.text
                if on or after or before:
                    found.append((i, t.text))
                    break
        return found


def decimals(step):
    """Decimals that a value read with this uncertainty (plus or minus) deserves."""
    return max(0, -math.ceil(math.log10(2 * step) - 1e-9))


def shown(value, step, unit=""):
    text = f"{value:.{decimals(step)}f}"
    text = "0" if float(text) == 0 else text
    if text == "1" and unit in ("records", "windows"):
        unit = unit[:-1]
    return text.replace("-", "−") + ("" if not unit else " " + unit)


# Marks that the generator puts on the edge of the drawing because their value lies outside: axis, edge, what it means.
EDGES = {
    "docs/firmware/figures/impact-threshold/hard-groups.svg": ("x", .1, "0 to 0.1"),
    "docs/firmware/figures/impact-threshold/trade-off.svg": ("x", .01, "0 to 0.01"),
    "docs/firmware/figures/impact-threshold/false-alarms-by-round.svg": ("y", .001, "0 to 0.001"),
    "docs/firmware/figures/impact-threshold/weakest-impact-by-spread.svg": ("y", 60, "not detected up to 50"),
}


def centre(shape):
    """Position of a mark. Triangles hang on the centre of their circle, not of their box."""
    x0, y0, x1, y1 = shape.box()
    if shape.kind == "polygon" and len(shape.points) == 3:
        up = shape.points[0][1] < shape.points[1][1]
        return shape.points[0][0], y0 + (y1 - y0) * (.592 if up else .408)
    return (x0 + x1) / 2, (y0 + y1) / 2


def is_line(shape):
    return shape.kind == "polyline" or shape.kind == "path" and len(shape.points) > 20 or shape.kind == "path" and shape.style["fill"] == "none" and shape.box()[2] - shape.box()[0] > 16


def rough(points):
    """A spectrum: the curve turns so often that only its peaks are worth reading."""
    ys = [y for _, y in points]
    turns = sum((b - a) * (c - b) < 0 for a, b, c in zip(ys, ys[1:], ys[2:]))
    return len(points) > 300 and turns > .3 * len(points)


def as_described(chart):
    """Stacks whose parts stand in the description ("Tuned LoRa SF7: 0.077 mAh, of which record 0.029, ..."): these numbers
    instead of the lengths, because the smallest parts are drawn wider than they are."""
    words = " ".join("".join(d.itertext()) for d in chart.figure.root if d.tag.endswith("desc"))
    for row in (r for p in chart.panels for r in p["rows"]):
        name = " ".join(row["words"]).replace(" firmware", "")
        m = re.search(re.escape(name) + r": ([\d.]+) (\w+), of which ([^;<]+)", words)
        if not m:
            continue
        parts = {k.strip(): v for k, v in re.findall(r"([a-z ]+) (\d[\d.]*\d)", m[3])}
        for b in row["bars"]:
            full = chart.series[b["series"]]["name"].lower()
            key = max((k for k in parts if full.startswith(k)), key=len, default=None)
            if key:
                b["text"] = f"{parts[key]} {m[2]}"
        row["total"] = f"{m[1]} {m[2]}"
        for b in row["bars"]:
            b["note"] = "" if b["note"] == m[1] else b["note"]


def meaning(name, row):
    """In the rows of healthy bearings the colours stand for something else, as legend or subtitle say."""
    if not any(re.match(r"healthy|normal file", w, re.I) for w in row["words"]):
        return name
    return "quiet" if name.startswith("right part only") else "false call" if name.startswith("wrong part only") else name


def pack(chart):
    """Marks the elements of the figure and returns what figures.js needs beside them."""
    as_described(chart)
    used, panels = [], []
    unit = lambda name: (m[1], m[2]) if (m := re.match(r"([IV]\([^)]*\)) (mA|A|V)$", name)) else (name, None)      # "V(J3) at 1 A" is all name
    for number_, p in enumerate(sorted(chart.panels, key=lambda p: (round(p["box"][1] / 40), p["box"][0]))):
        panel = {"b": [round(v, 1) for v in p["box"]], "t": p["title"], "x": p["x"] and p["x"].packed(), "y": p["y"] and p["y"].packed()}
        if p["rows"]:
            groups = []
            for row in p["rows"]:
                words = " · ".join(row["words"])
                if not groups or groups[-1]["n"] != words or not words:
                    groups.append({"n": words, "r": []})
                bars = []
                for b in row["bars"]:
                    b["shape"].node.set("data-s", str(b["series"]))
                    x0, _, x1, _ = b["shape"].box()
                    name = chart.series[b["series"]]["name"]
                    bars.append([b["series"], b["text"], b["note"], round(x0, 1), round(x1, 1)] + [meaning(name, row)] * (meaning(name, row) != name))
                groups[-1]["r"].append({"y": [round(v, 1) for v in row["y"]], "b": bars, **({"sum": row["total"]} if row["total"] else {})})
            panel["g"] = groups
            used += [b["series"] for row in p["rows"] for b in row["bars"]]
        for i, shapes in p["points"].items():
            used.append(i)
            for s in shapes:
                s.node.set("data-p", str(number_))
                if not is_line(s):
                    s.node.set("data-c", " ".join(f"{v:.1f}" for v in centre(s)))
                elif rough(s.points):
                    panel["peaks"] = 1
        if chart.path in EDGES:
            axis, value, words = EDGES[chart.path]
            panel[axis]["e"] = [round((math.log10(value) - p[axis].a) / p[axis].b, 1), words]
        if panel.get("peaks") and panel["y"]:           # the generators cut a spectrum at the lower edge
            panel["y"]["cut"] = panel["b"][3]
        if p.get("lanes"):
            panel["l"] = [[y, t] for y, t in p["lanes"]]
        panels.append(panel)
    for i, s in enumerate(chart.series):
        for shape in s["shapes"]:
            shape.node.set("data-s", str(i))
    for k in chart.keys:                                # an entry without a series of its own does nothing
        own = [i for i, s in enumerate(chart.series) if s["key"] is k or (k["mark"] is None or s["name"] == chart.name_of(k)) and s["look"][0] == k["look"][0]]
        for node in ([k["mark"].node] if k["mark"] else []) + [t.node for t in [k["text"], *k["more"]]]:
            if own:
                node.set("data-k", " ".join(map(str, own)))
    names = [unit(s["name"]) for s in chart.series]
    return {"s": [[n, u] if u else [n] for n, u in names], "p": panels}


def read(path, figure):
    """The chart, or None for a figure that stays a picture."""
    if path in PICTURES:
        return None
    chart = Chart(path, figure)
    return chart if chart.panels else None


if __name__ == "__main__":                              # what is read from which figure: python charts.py [part of a path]
    import sys
    from pathlib import Path
    import figures
    root = Path(__file__).resolve().parent.parent
    for file in sorted(root.glob("docs/**/*.svg")) + sorted(root.glob("hardware/**/*.svg")):
        name = file.relative_to(root).as_posix()
        if "docs/lokal" in name or not all(part in name for part in sys.argv[1:]):
            continue
        c = read(name, figures.Figure(file.read_text("utf8")))
        print(f"\n{name}: {'-' if not c else len(c.panels)}" + (f"  ({PICTURES[name]})" if name in PICTURES else ""))
        for p in c.panels if c else ():
            axis = lambda a: a and f"{a.name!r} [{a.unit}] {a.kind}" + (f" {a.steps}" if a.kind == "steps" else f" {a.value(a.ticks[0][0]):.4g}..{a.value(a.ticks[-1][0]):.4g}")
            for y, t in p.get("lanes", ()): print("    lane", y, t)
            print("  panel", [round(v) for v in p["box"]], repr(p["title"]), "\n    x", axis(p["x"]), "\n    y", axis(p["y"]))
            for i, shapes in p["points"].items():
                print("    series", repr(c.series[i]["name"]), {k: sum(s.kind == k for s in shapes) for k in {s.kind for s in shapes}}, sum(len(s.points) for s in shapes if s.kind in ("polyline", "path")))
            for r in p["rows"][:60]:
                print("    row", " | ".join(r["words"]), "::", "; ".join(f"{c.series[b['series']]['name']} {b['text']}{'*' if b['printed'] is not None else ''} {b['note'] and '(' + b['note'] + ')'}" for b in r["bars"]), "=", r["total"])
