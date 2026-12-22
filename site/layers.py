"""Geometry of the copper layers page, read from hardware/v1 at build time.

Tracks, vias, pads and planes come from the KiCad boards, because only they know the net of every piece of copper. The silk
screen, the part outlines and the board edge are taken from hardware/v1/layout.html, where KiCad has already turned the
letters into strokes. check_tools.mjs compares the copper with layout.html piece by piece.

Coordinates are hundredths of a millimetre, in the same frame as layout.html. Paths are SVG path data with whole numbers and
relative steps, so the browser can draw them as they are.
"""
import re

V1 = "hardware/v1/"
SHIFT = (99, 79)                                    # KiCad sheet position of the drawing's corner in mm
COPPER = {"In1.Cu": 0, "In2.Cu": 1, "B.Cu": 2, "F.Cu": 3}    # numbers of the layers as in layout.html
THROUGH = -1
# name, size in mm and visible part of the drawing, both as layout.html and view.py have them
BOARDS = {"carrier": ("Carrier", (47.5, 29.5), (675, 0, 5000, 3150)),
          "vibration": ("Legacy vibration card", (9.9, 26.3), (700, 150, 1200, 2850))}


def sexp(text):
    """Nested lists of a KiCad file."""
    stack = [[]]
    for quoted, bracket, word in re.findall(r'("(?:[^"\\]|\\.)*")|([()])|([^\s()"]+)', text):
        if bracket == "(":
            stack.append([])
        elif bracket:
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(quoted[1:-1] if quoted else word)
    return stack[0][0]


def every(node, key):
    return [x for x in node if isinstance(x, list) and x[0] == key]


def one(node, key):
    return next(iter(every(node, key)), None)


def hundredths(v):
    """Rounds halves up, like the check in JavaScript."""
    return int(round(float(v) * 100, 3) + .5)


def unit(x, y):
    return hundredths(float(x) - SHIFT[0]), hundredths(float(y) - SHIFT[1])


def step(dx, dy):
    if not dy:
        return f"h{dx}"
    if not dx:
        return f"v{dy}"
    return f"l{dx}{'' if dy < 0 else ' '}{dy}"


def path(points, close=False):
    out, (x, y) = f"M{points[0][0]} {points[0][1]}", points[0]
    for px, py in points[1:]:
        if (px, py) != (x, y):
            out += step(px - x, py - y)
            x, y = px, py
    return out + ("z" if close else "")


def chains(segments):
    """Joins segments that share an end, so that a track is one line."""
    ends, left = {}, dict(enumerate(segments))
    for k, (a, b) in left.items():
        ends.setdefault(a, []).append(k)
        ends.setdefault(b, []).append(k)
    out = []
    while left:
        # An end of a chain first; closed loops start anywhere.
        k = next((k for k, s in left.items() if any(sum(j in left for j in ends[p]) == 1 for p in s)), next(iter(left)))
        a, b = left.pop(k)
        if sum(j in left for j in ends[a]):
            a, b = b, a
        line = [a, b]
        while (k := next((j for j in ends[line[-1]] if j in left), None)) is not None:
            a, b = left.pop(k)
            line.append(b if a == line[-1] else a)
        out.append(line)
    return out


def simpler(points, limit=.6):
    """Ramer-Douglas-Peucker for the many small steps of the plane outlines; limit in hundredths of a millimetre."""
    keep, todo = {0, len(points) - 1}, [(0, len(points) - 1)]
    while todo:
        a, b = todo.pop()
        (ax, ay), (bx, by) = points[a], points[b]
        length, far, at = ((bx - ax) ** 2 + (by - ay) ** 2) ** .5, 0, None
        for k in range(a + 1, b):
            px, py = points[k]
            away = abs((bx - ax) * (py - ay) - (by - ay) * (px - ax)) / length if length else ((px - ax) ** 2 + (py - ay) ** 2) ** .5
            if away > far:
                far, at = away, k
        if far > limit:
            keep |= {at}
            todo += [(a, at), (at, b)]
    return [points[k] for k in sorted(keep)]


def rectangle(item):
    (x0, y0), (x1, y1) = unit(*one(item, "start")[1:3]), unit(*one(item, "end")[1:3])
    return path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True)


def copper(text):
    from math import cos, radians, sin
    pcb = sexp(text)
    names = {n[1]: n[2] for n in every(pcb, "net")}
    known = sorted({name.lstrip("/") for name in names.values() if name and not name.startswith("unconnected")},
                   key=lambda s: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)])
    index = {name: k for k, name in enumerate(known)}
    net = lambda number: index.get(names[number].lstrip("/"), -1)
    tracks, vias, planes, pads, holes = {}, {}, {}, [], []
    for s in every(pcb, "segment"):
        width = round(float(one(s, "width")[1]) * 100)
        ends = unit(*one(s, "start")[1:3]), unit(*one(s, "end")[1:3])
        tracks.setdefault((net(one(s, "net")[1]), COPPER[one(s, "layer")[1]], width), []).append(ends)
    for v in every(pcb, "via"):
        vias.setdefault(net(one(v, "net")[1]), []).append(unit(*one(v, "at")[1:3]))
        size = float(one(v, "size")[1]), float(one(v, "drill")[1])
        if size != (.6, .3):
            raise SystemExit(f"copper layers: via size {size} is not drawn yet")
    for z in every(pcb, "zone"):
        for fill in every(z, "filled_polygon"):
            points = [unit(*p[1:3]) for p in one(fill, "pts")[1:]]
            planes[net(one(z, "net")[1]), COPPER[one(fill, "layer")[1]]] = path(simpler(points), True)
    for f in every(pcb, "footprint"):
        ref = next(p[2] for p in every(f, "property") if p[1] == "Reference")
        x, y, *turn = map(float, one(f, "at")[1:4])
        turn = radians(turn[0] if turn else 0)
        for p in every(f, "pad"):
            layers = one(p, "layers")[1:]
            px, py, *angle = map(float, one(p, "at")[1:4])
            cx, cy = unit(x + px * cos(turn) + py * sin(turn), y - px * sin(turn) + py * cos(turn))
            drill = one(p, "drill")
            if p[2] == "np_thru_hole":
                holes.append([cx, cy, round(float(drill[1]) * 50)])
                continue
            layer = THROUGH if "*.Cu" in layers else next((COPPER[k] for k in layers if k in COPPER), None)
            if layer is None:                       # openings of the paste stencil
                continue
            w, h = (round(float(v) * 100) for v in one(p, "size")[1:3])
            quarter = (angle[0] if angle else 0) % 180
            if quarter not in (0, 90) or p[3] not in ("rect", "circle"):
                raise SystemExit(f"copper layers: pad {ref} {p[1]} has a shape that is not drawn yet")
            if quarter:
                w, h = h, w
            connected = one(p, "net")
            pads.append([ref, p[1], net(connected[1]) if connected else -1, layer, cx, cy, w, 0 if p[3] == "circle" else h,
                         round(float(drill[1]) * 50) if drill else 0])
    free = {}
    for r in every(pcb, "gr_rect"):                 # logo in bare copper
        if one(r, "layer")[1] in COPPER:
            layer = COPPER[one(r, "layer")[1]]
            free[layer] = free.get(layer, "") + rectangle(r)
    nets = []
    for k, name in enumerate(known):
        lines = {}
        for (n, layer, width), segments in sorted(tracks.items()):
            if n == k:
                lines.setdefault(layer, []).append([width, "".join(map(path, chains(segments)))])
        nets.append([name, lines, [c for at in vias.get(k, []) for c in at], {layer: d for (n, layer), d in planes.items() if n == k}])
    if any(n < 0 for n, *_ in tracks) or -1 in vias:
        raise SystemExit("copper layers: a track or via without a net is not drawn yet")
    return {"nets": nets, "pads": pads, "holes": holes, "free": free}


def drawing(text, name):
    """Silk screen, outlines and board edge from the picture in layout.html: {layer: [[stroke width or 0 for filled, path], ...]}"""
    picture = re.search(rf'<svg id="{name}".*?</svg>', text, re.S)[0]
    out, near = {}, lambda *v: tuple(map(hundredths, v))
    for part in re.split(r'(?=<g data-layer=")', picture)[1:]:
        layer = int(re.match(r'<g data-layer="(\d)"', part)[1])
        if layer < 4:
            continue
        found, width = {}, 0
        for m in re.finditer(r'<g style="([^"]*)"|<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"|<path (?:style="([^"]*)"\s+)?d="([^"]*)"', part):
            if m[1]:
                stroke = re.search(r"stroke-width:([\d.]+)", m[1])
                filled = "fill:none" not in m[1]
                width = 0 if filled or not stroke else round(float(stroke[1]) * 100)
            elif m[2]:
                (x, y), (r,) = near(m[2], m[3]), near(m[4])
                found.setdefault(width, []).append(f"M{x - r} {y}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0{-2 * r} 0z")
            else:
                own = 0 if m[5] and "stroke:none" in m[5] else width        # a filled shape between strokes
                found.setdefault(own, []).append(m[6])
        out[layer] = [[width, joined(paths, near)] for width, paths in sorted(found.items())]
    return out


def joined(paths, near):
    """One path of many: the single strokes of a letter become lines."""
    out, line = "", []
    for d in paths:
        if "a" in d:                                # already in whole numbers, see above
            out += d
            continue
        numbers = [near(*p) for p in re.findall(r"([-\d.]+)[ ,]([-\d.]+)", d)]
        if "A" in d:
            x0, y0, r, _, _, large, sweep, x1, y1 = map(float, re.findall(r"[-\d.]+", d))
            (x0, y0), (x1, y1), (r,) = near(x0, y0), near(x1, y1), near(r)
            out += f"M{x0} {y0}a{r} {r} 0 {large:.0f} {sweep:.0f} {x1 - x0} {y1 - y0}"
        elif "Z" in d or len(numbers) > 2:
            out += path(numbers, "Z" in d)
        elif line and line[-1] == numbers[0]:
            line.append(numbers[1])
        else:
            out += path(line) if line else ""
            line = numbers
    return out + (path(line) if line else "")


def edge(strokes):
    """The board edge as filled shape: outer line and slots, put together from single lines and arcs."""
    parts = []
    for m in re.finditer(r"M(-?\d+) (-?\d+)([^M]*)", strokes):
        x, y = int(m[1]), int(m[2])
        for kind, rest in re.findall(r"([ahvl])([^ahvl]*)", m[3]):
            n = [int(v) for v in re.findall(r"-?\d+", rest)]
            dx, dy = {"a": lambda: (n[5], n[6]), "h": lambda: (n[0], 0), "v": lambda: (0, n[0]), "l": lambda: (n[0], n[1])}[kind]()
            parts.append([(x, y), (x + dx, y + dy), (n[0], n[4]) if kind == "a" else None])
            x, y = x + dx, y + dy
    out = ""
    while parts:
        first, at, arc = parts.pop(0)
        out += f"M{first[0]} {first[1]}"
        last = first
        while True:
            dx, dy = at[0] - last[0], at[1] - last[1]
            out += f"a{arc[0]} {arc[0]} 0 0 {arc[1]} {dx} {dy}" if arc else step(dx, dy)
            if at == first:
                break
            k = next((k for k, p in enumerate(parts) if at in p[:2]), None)
            if k is None:
                raise SystemExit("copper layers: the board edge is not closed")
            a, b, arc = parts.pop(k)
            if b == at:
                a, b, arc = b, a, (arc[0], 1 - arc[1]) if arc else None
            last, at = at, b
        out += "z"
    return out


def collect(read):
    picture, out = read(V1 + "layout.html"), {}
    for name, (title, size, view) in BOARDS.items():
        art = drawing(picture, name)
        out[name] = {"name": title, "size": size, "view": view, "edge": edge("".join(d for _, d in art.pop(8))),
                     "art": art, **copper(read(f"{V1}{name}/{name}.kicad_pcb"))}
    return out
