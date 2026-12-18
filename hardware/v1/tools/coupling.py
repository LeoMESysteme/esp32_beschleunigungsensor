"""Check copper planes and track coupling of the V1 boards.

Fails when In1.Cu or In2.Cu is not one filled GND polygon, or when a speed input
node runs closer than 0.5 mm to another net's track on the same layer over more
than 2 mm (V1.1 rework plan, package 4). Also lists the longest close pairs.
Only fails with --strict: the V1 draft is known to miss both (findings R4, R5).
"""
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

V1 = Path(__file__).resolve().parents[1]
# The sensitive net prefixes are defined once, in the router.
SENSITIVE = tuple(n.strip() for n in re.search(r'for\s*\(const char \*p\s*:\s*\{([^}]*)\}\)', (Path(__file__).parent / 'route.cpp').read_text(encoding='utf-8')).group(1).replace('"', '').split(','))
GAP, LIMIT, STEP = 0.5, 2.0, 0.05


def blocks(text, keyword):
    out, start = [], 0
    pattern = re.compile(r'\(' + keyword + r'[\s)]')
    while (m := pattern.search(text, start)):
        depth, j = 0, m.start()
        while True:
            depth += {'(': 1, ')': -1}.get(text[j], 0)
            if depth == 0:
                break
            j += 1
        out.append(text[m.start():j + 1])
        start = j + 1
    return out


def sensitive(net):
    return net.lstrip('/').startswith(SENSITIVE)


def dist(px, py, s):
    x1, y1, x2, y2 = s[:4]
    dx, dy = x2 - x1, y2 - y1
    t = 0 if dx == dy == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def check(board):
    text = (V1 / board / f'{board}.kicad_pcb').read_text(encoding='utf-8')
    nets = dict(re.findall(r'\(net (\d+) "([^"]*)"\)', text))
    fails = []
    for layer in ('In1.Cu', 'In2.Cu'):
        zones = [z for z in blocks(text, 'zone') if f'(layer "{layer}")' in z and 'keepout' not in z]
        polys = sum(len(blocks(z, 'filled_polygon')) for z in zones)
        names = {re.search(r'\(net_name "([^"]*)"\)', z).group(1) for z in zones}
        print(f'{board} {layer}: {polys} filled polygon(s), nets {sorted(names)}')
        if polys != 1 or names != {'/GND'}:
            fails.append(f'{layer} is not one filled GND polygon')
        tracks = len(re.findall(r'\(layer "' + re.escape(layer) + r'"\)\s*\(net \d+\)', text))
        if tracks:
            fails.append(f'{layer} carries {tracks} track segment(s)')
    segs = []
    for s in blocks(text, 'segment'):
        a = re.search(r'\(start ([-\d.]+) ([-\d.]+)\)', s).groups()
        b = re.search(r'\(end ([-\d.]+) ([-\d.]+)\)', s).groups()
        w = float(re.search(r'\(width ([\d.]+)\)', s).group(1))
        layer = re.search(r'\(layer "([^"]+)"\)', s).group(1)
        net = nets[re.search(r'\(net (\d+)\)', s).group(1)].lstrip('/')
        segs.append((*map(float, a + b), w, layer, net))
    # Slots and removed islands do not add polygons; DRC and the layer viewer still have to be read.
    print(f'{board}: tracks per layer', dict(sorted(defaultdict(int, {l: sum(1 for s in segs if s[5] == l) for l in {s[5] for s in segs}}).items())))
    close = defaultdict(float)
    for s in segs:
        if s[6] == 'GND':
            continue
        length = math.hypot(s[2] - s[0], s[3] - s[1])
        n = max(1, round(length / STEP))
        others = [o for o in segs if o[5] == s[5] and o[6] not in (s[6], 'GND')]
        for k in range(n):
            px = s[0] + (s[2] - s[0]) * (k + .5) / n
            py = s[1] + (s[3] - s[1]) * (k + .5) / n
            hit = {}
            for o in others:
                gap = dist(px, py, o) - (s[4] + o[4]) / 2
                if gap < GAP and gap < hit.get(o[6], 9):
                    hit[o[6]] = gap
            for net, gap in hit.items():
                close[(s[5], *sorted((s[6], net)), round(gap, 2))] += length / n / 2
    pairs = defaultdict(float)
    for (layer, a, b, gap), length in close.items():
        pairs[(layer, a, b)] += length
    for (layer, a, b), length in sorted(pairs.items(), key=lambda x: -x[1]):
        bad = (sensitive(a) != sensitive(b)) and length > LIMIT
        if bad:
            fails.append(f'{a} and {b} on {layer}: {length:.1f} mm under {GAP} mm')
    top = sorted(pairs.items(), key=lambda x: -x[1])[:8]
    print(f'{board}: longest pairs under {GAP} mm edge gap:', ', '.join(f'{a}|{b} {l} {v:.1f} mm' for (l, a, b), v in top))
    return fails


fails = [f'{b}: {f}' for b in ('carrier', 'vibration') for f in check(b)]
for f in fails:
    print('FAIL' if '--strict' in sys.argv else 'OPEN', f)
sys.exit(1 if fails and '--strict' in sys.argv else 0)
