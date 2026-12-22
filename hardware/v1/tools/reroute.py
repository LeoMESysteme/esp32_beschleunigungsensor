"""Reroute selected carrier nets and keep every other reviewed track (KiCad 8 python).

Reads carrier_rev_a.routes, removes the named nets and every net whose copper touches a moved pad, hole or slot,
offers the remaining copper to route.exe as fixed obstacles and writes the merged routes back.

Usage: python hardware/v1/tools/reroute.py [NET ...]      (PCB_V1_BUILD holds route.exe, about 2 min)
Environment: SEEDS, the net orders to try, for example "30 37" (default 1 to 47).
"""
import math
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gen as g
import pcb

ROUTES = Path(__file__).with_name('carrier_rev_a.routes')
KIND = {'F': 3, 'B': 4, 'In2': 6}
CLEAR = .149


def distance(track, pad):
    """Edge distance of a track or via to a pad or keep-out, sampled along the track."""
    n, l, *p = track
    x1, y1 = float(p[0]) / 10, float(p[1]) / 10
    x2, y2, w = (x1, y1, .6) if l == 'V' else (float(p[2]) / 10, float(p[3]) / 10, float(p[4]))
    _, px, py, pw, ph, kind = pad
    k = max(1, math.ceil(math.dist((x1, y1), (x2, y2)) / .05))
    best = 9.
    for i in range(k + 1):
        x, y = x1 + (x2 - x1) * i / k, y1 + (y2 - y1) * i / k
        d = math.dist((x, y), (px, py)) - pw / 2 if kind in (5, 9) else \
            math.hypot(max(0, abs(x - px) - pw / 2), max(0, abs(y - py) - ph / 2))
        best = min(best, d - w / 2)
    return best


def layers(kind):
    return {0: {'F'}, 10: {'B'}, 8: {'B', 'In2'}, 9: {'B', 'In2'}}.get(kind, {'F', 'B', 'In2'})


def main():
    g.init('carrier')
    pcb.board, pcb.folder, pcb.parts = 'carrier', g.folder, g.parts
    pcb.setup()
    tracks = [line.split() for line in ROUTES.read_text().splitlines()]
    rip = set(sys.argv[1:])
    dropped = set()
    for i, t in enumerate(tracks):
        for pad in pcb.obs:
            if pad[0] != t[0] and (t[1] == 'V' or t[1] in layers(pad[5])) and distance(t, pad) < CLEAR:
                dropped.add(i)
                if t[0] != 'GND':
                    rip.add(t[0])
                print('conflict', *t, 'with', pad[0], [round(v, 2) for v in pad[1:5]])
    # Nets with a pad that their old copper no longer reaches
    for pad in pcb.obs:
        n = pad[0]
        if n in ('-', 'GND') or n in rip or pad[5] not in (0, 1, 10):
            continue
        if not any(t[0] == n and distance(t, pad) < 0 for t in tracks):
            rip.add(n)
            print('unreached', n, pad[1:3])
    keep = [t for i, t in enumerate(tracks) if t[0] not in rip and i not in dropped]
    # GND pads reach the inner planes through a via; find the groups of copper that lost theirs.
    gnd = [t for t in keep if t[0] == 'GND']
    pads = [p for p in pcb.obs if p[0] == 'GND']
    group = list(range(len(gnd) + len(pads)))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i

    def ends(t):
        q = [float(v) for v in t[2:6]]
        return [q[:2]] if t[1] == 'V' else [q[:2], q[2:4]]

    def touch(a, b):
        spot = [[e[0] / 10, e[1] / 10] for e in ends(a)]
        same = a[1] == b[1] or 'V' in (a[1], b[1])
        return same and any(distance(b, ('', x, y, .02, .02, 5)) < 0 for x, y in spot)

    for i, a in enumerate(gnd):
        for j, b in enumerate(gnd[:i]):
            if touch(a, b) or touch(b, a):
                group[root(i)] = root(j)
        for j, b in enumerate(pads, len(gnd)):
            if (a[1] == 'V' or a[1] in layers(b[5])) and distance(a, b) < 0:
                group[root(i)] = root(j)
    good = {root(i) for i, t in enumerate(gnd) if t[1] == 'V'} | {root(len(gnd) + j) for j, p in enumerate(pads) if p[5] == 1}
    orphan = [t for i, t in enumerate(gnd) if root(i) not in good]
    lost = [p for j, p in enumerate(pads, len(gnd)) if root(j) not in good]
    keep = [t for t in keep if t not in orphan]
    print('GND pads without a via', [p[1:3] for p in lost], 'loose GND tracks', len(orphan))
    print('rerouting', *sorted(rip), '| GND pieces dropped', sum(tracks[i][0] == 'GND' for i in dropped))
    obs = [(o[0] if o[0] in rip or o in lost else '-', *o[1:]) for o in pcb.obs]
    for n, l, *p in keep:
        x, y = float(p[0]) / 10, float(p[1]) / 10
        if l == 'V':
            obs.append(('-', x, y, .6, .6, 5))
            continue
        x2, y2, w = float(p[2]) / 10, float(p[3]) / 10, float(p[4])
        k = max(1, round(max(abs(x2 - x), abs(y2 - y)) / .1))
        obs += [('-', x + (x2 - x) * i / k, y + (y2 - y) * i / k, w, w, KIND[l]) for i in range(k + 1)]
    data = '\n'.join(' '.join(map(str, o)) for o in obs)
    best = None
    # The net order decides who gets the short way: try the default and random orders.
    seeds = [[]] + [[str(s), *random.Random(s).sample(sorted(rip), len(rip))] 
                      for s in map(int, os.environ.get('SEEDS', ' '.join(map(str, range(1, 48)))).split())]
    env = {**os.environ, 'PCB_REV_A': '1'}

    def run(seed):
        job = subprocess.run([str(pcb.T / 'route.exe'), *seed], input=data, capture_output=True, text=True, env=env)
        # A crash leaves no output, which would otherwise score best.
        return job.stdout, job.stderr if job.returncode == 0 and job.stdout else f'FAIL router exit code {job.returncode}'
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 4) - 4)) as pool:
        results = list(pool.map(run, seeds))
    for s, (out, err) in zip(seeds, results):
        fails = [line for line in err.splitlines() if 'FAIL' in line]
        new = [line.split() for line in out.splitlines()]
        def length(copper):
            return sum(math.dist((float(t[2]), float(t[3])), (float(t[4]), float(t[5]))) / 10 for t in copper if t[1] != 'V')
        vias, total, inner = sum(t[1] == 'V' for t in new), length(new), length([t for t in new if t[1] == 'In2'])
        score = (len(fails), 3 * vias + total + 4 * inner)      # copper on In2 cuts the second ground plane
        print('seed', s[:1], 'fails', len(fails), 'vias', vias, 'length', round(total), 'In2', round(inner), 'score', round(score[1]))
        if best is None or score < best[0]:
            best = score, new
    if best[0][0]:
        sys.exit('no complete solution, routes file unchanged')
    ROUTES.write_text('\n'.join(' '.join(t) for t in keep + best[1]) + '\n', newline='\n')


if __name__ == '__main__':
    main()
