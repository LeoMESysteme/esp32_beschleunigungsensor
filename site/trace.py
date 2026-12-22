"""Outlines from the number pictures of render_scene.py. Runs in KiCad's Python (numpy, Pillow).

    python trace.py FOLDER VIEW ... > shapes.json

Every pixel of a number picture belongs to the front-most part. The border of each part is followed along the pixel edges,
smoothed over the stair steps and thinned out. A picture is UNITS wide; paths use whole numbers and relative steps.
"to" turns board millimetres (x, y, 1) into picture coordinates 0..1 (divide by the third value), one matrix per board face.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

UNITS = 16000
SMALLEST = 30                       # pixels; smaller islands are slivers between other parts


def loops(mask):
    """Closed borders of a mask as corner points, inside on the right-hand side."""
    m = np.pad(mask, 1)
    ahead = {}
    def add(ys, xs, dy0, dx0, dy1, dx1):
        for y, x in zip(ys.tolist(), xs.tolist()):
            ahead.setdefault((x + dx0, y + dy0), []).append((x + dx1, y + dy1))
    add(*np.nonzero(m[1:, :] & ~m[:-1, :]), 1, 0, 1, 1)      # upper edge, to the right
    add(*np.nonzero(m[:-1, :] & ~m[1:, :]), 1, 1, 1, 0)      # lower edge, to the left
    add(*np.nonzero(m[:, 1:] & ~m[:, :-1]), 1, 1, 0, 1)      # left edge, upwards
    add(*np.nonzero(m[:, :-1] & ~m[:, 1:]), 0, 1, 1, 1)      # right edge, downwards
    while ahead:
        start = next(iter(ahead))
        line, here, before = [start], start, None
        while True:
            options = ahead[here]
            if len(options) > 1 and before:                  # touching corners: turn right, islands stay apart
                dx, dy = here[0] - before[0], here[1] - before[1]
                options.sort(key=lambda p: -(dx * (p[1] - here[1]) - dy * (p[0] - here[0])))
            nxt = options.pop(0)
            if not options:
                del ahead[here]
            before, here = here, nxt
            if here == start:
                break
            line.append(here)
        yield np.array(line, float) - 1


def thin(points, limit):
    """Douglas and Peucker on a closed line."""
    far = int(np.argmax(((points - points[0]) ** 2).sum(1)))
    keep = np.zeros(len(points), bool)
    keep[[0, far]] = True
    ring = np.vstack([points, points[:1]])
    stack = [(0, far), (far, len(points))]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        p, q, mid = ring[a], ring[b], ring[a + 1:b]
        d = q - p
        length = np.hypot(*d) or 1
        off = np.abs(d[0] * (mid[:, 1] - p[1]) - d[1] * (mid[:, 0] - p[0])) / length
        k = int(np.argmax(off))
        if off[k] > limit:
            keep[(a + 1 + k) % len(points)] = True
            stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return points[keep]


def area(p):
    return abs(np.dot(p[:, 0], np.roll(p[:, 1], 1)) - np.dot(p[:, 1], np.roll(p[:, 0], 1))) / 2


def path(points, scale):
    xy = np.round(points * scale).astype(int)
    steps = [s for s in np.diff(xy, axis=0) if s.any()]
    return f"M{xy[0][0]} {xy[0][1]}l" + " ".join(f"{x} {y}" for x, y in steps) + "z"


def matrix(corners):
    """Projection of a plane from four pairs (x, y, u, v)."""
    rows = [row for x, y, u, v in corners for row in ([x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y])]
    h = np.linalg.solve(np.array(rows, float), np.array([w for *_, u, v in corners for w in (u, v)], float))
    return [float(f"{v:.8g}") for v in (*h, 1)]


def view(folder, name):
    about = json.loads((folder / f"{name}.json").read_text("utf8"))
    rgb = np.asarray(Image.open(folder / f"{name}-numbers.png").convert("RGB")).astype(int)
    number = np.where(rgb[..., 2] > 127, np.round(rgb[..., 0] / 17) + 16 * np.round(rgb[..., 1] / 17), 0).astype(int)
    scale, out = UNITS / number.shape[1], {}
    for i, label in enumerate(about["names"], 1):
        ys, xs = np.nonzero(number == i)
        if len(ys) < SMALLEST:
            continue
        y0, x0 = ys.min(), xs.min()
        cut = number[y0:ys.max() + 1, x0:xs.max() + 1] == i
        parts = []
        for line in loops(cut):
            if area(line) < SMALLEST:
                continue
            soft = (np.roll(line, 1, 0) + line) / 2          # middles of the pixel edges take the stairs out of slopes
            parts.append(path(thin(soft, .8) + (x0, y0), scale))
        if parts:
            out[label] = "".join(parts)
    return {"to": {face: matrix(c) for face, c in about["plane"].items()}, "shapes": out}


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    print(json.dumps({name: view(folder, name) for name in sys.argv[2:]}, separators=(",", ":")))
