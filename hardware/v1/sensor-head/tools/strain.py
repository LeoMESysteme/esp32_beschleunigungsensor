"""Strain at the sensor when the head is tightened on its stud: axisymmetric finite elements with CalculiX.

Compares the thickness of the closed floor over the thread hole and the place of the sensor. The board, glue and head are
rings around the stud axis. The stud pulls at the thread flanks, the hexagon face carries the load. Linear, no friction.
Usage: .venv\\Scripts\\python.exe hardware/v1/sensor-head/tools/strain.py      writes verification/strain.json
Environment: CCX, path of ccx.exe (default: the one inside FreeCAD 26.3).
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HEAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HEAD / 'tools'))
import params as P  # noqa: E402

CCX = os.environ.get('CCX', str(Path(os.environ['LOCALAPPDATA']) / 'Programs/FreeCAD 26.3/bin/ccx.exe'))
PRELOAD = 1554.0      # N at 1.5 N m, friction 0.2. A real torque gives about 0.5 to 2 times this force
WEDGE = math.tan(math.radians(30))    # radial share of the flank force, without friction
E = {'HEAD': (70000, .33), 'GLUE': (3000, .35), 'PCB': (22000, .15)}      # MPa, Poisson; stiff glue passes most strain on


def grid(stops, size):
    out = [stops[0]]
    for a, b in zip(stops, stops[1:]):
        n = max(1, round((b - a) / size))
        out += [a + (b - a) * k / n for k in range(1, n + 1)]
    return np.array(out)


def solve(web, stud=P.STUD, size=.1):
    """Radial and hoop strain on the top of the board along the radius, in microstrain."""
    hole = stud + P.STUD_CLEAR + P.THREAD_RUNOUT
    floor = hole + web
    rh, rb, rp, ra = P.THREAD_D / 2, P.PCB_D / 2, P.POCKET / 2, P.AF / 2 * 1.05
    g, t = floor + P.GLUE, floor + P.GLUE + P.PCB_T
    top = t + 6.9
    r = grid([0, rh, 9.5, ra], size)
    r = np.unique(np.round(np.concatenate([r[np.abs(r - rb) > .04], [rb], [rp]]), 6))
    z = np.unique(np.round(np.concatenate([grid([0, hole, floor], size), grid([floor, g], P.GLUE / 2), grid([g, t], size), grid([t, top], .4)]), 6))
    nid = {}
    sets = {k: [] for k in E}
    rc, zc = (r[1:] + r[:-1]) / 2, (z[1:] + z[:-1]) / 2

    def node(a, b):         # doubled index grid for the mid-side nodes
        return nid.setdefault((a, b), len(nid) + 1)
    el = []
    for i, x in enumerate(rc):
        for j, y in enumerate(zc):
            mat = ('HEAD' if (y < floor and not (x < rh and y < hole)) or x > rp else 'GLUE' if x < rb and y < g else 'PCB' if x < rb and y < t else None)
            if not mat:
                continue
            a, b = 2 * i, 2 * j
            el.append([node(a, b), node(a + 2, b), node(a + 2, b + 2), node(a, b + 2), node(a + 1, b), node(a + 2, b + 1), node(a + 1, b + 2), node(a, b + 1)])
            sets[mat].append(len(el))
    rr = lambda a: r[a // 2] if a % 2 == 0 else (r[a // 2] + r[a // 2 + 1]) / 2  # noqa: E731
    zz = lambda b: z[b // 2] if b % 2 == 0 else (z[b // 2] + z[b // 2 + 1]) / 2  # noqa: E731
    o = ['*NODE,NSET=ALL'] + [f'{n},{rr(a):.6f},{zz(b):.6f}' for (a, b), n in nid.items()]
    o += ['*ELEMENT,TYPE=CAX8,ELSET=EALL'] + [f'{k + 1},' + ','.join(map(str, e)) for k, e in enumerate(el)]
    for m, ids in sets.items():
        o += [f'*ELSET,ELSET={m}'] + [','.join(map(str, ids[k:k + 12])) for k in range(0, len(ids), 12)]
        o += [f'*MATERIAL,NAME={m}', '*ELASTIC', f'{E[m][0]},{E[m][1]}', f'*SOLID SECTION,ELSET={m},MATERIAL={m}']
    axis = [n for (a, b), n in nid.items() if a == 0]
    seat = [n for (a, b), n in nid.items() if b == 0 and P.COUNTERSINK / 2 <= rr(a) <= 9.5]
    o += ['*BOUNDARY'] + [f'{n},1,1' for n in axis] + [f'{n},2,2' for n in seat]
    # Thread: the first engaged turns carry most, taken as falling linearly to 20 % at the last one
    wall = sorted((zz(b), n) for (a, b), n in nid.items() if rr(a) == rh and .4 <= zz(b) <= stud - .4)
    w = np.array([1 - .8 * (q - wall[0][0]) / (wall[-1][0] - wall[0][0]) for q, _ in wall])
    # The 60 degree flanks push the wall outwards as well: tan(30 degrees) of the axial force
    o += ['*STEP', '*STATIC', '*CLOAD']
    for (_, n), f in zip(wall, w / w.sum()):
        o += [f'{n},2,{-PRELOAD * f:.5f}', f'{n},1,{PRELOAD * f * WEDGE:.5f}']
    line = sorted((rr(a), n) for (a, b), n in nid.items() if abs(zz(b) - t) < 1e-9 and rr(a) <= rb)
    o += ['*NSET,NSET=TOP'] + [str(n) for _, n in line] + ['*NODE PRINT,NSET=TOP', 'U', '*END STEP']
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / 'm.inp').write_text('\n'.join(o) + '\n')
        run = subprocess.run([CCX, 'm'], cwd=d, capture_output=True, text=True, env={**os.environ, 'OMP_NUM_THREADS': '2'})
        dat = (Path(d) / 'm.dat').read_text() if (Path(d) / 'm.dat').exists() else ''
    u = {int(q[0]): (float(q[1]), float(q[2])) for q in (ln.split() for ln in dat.splitlines()) if len(q) == 4 and q[0].isdigit()}
    if not u:
        raise RuntimeError(run.stdout[-1500:])
    R, ur, uz = np.array([x for x, _ in line]), np.array([u[n][0] for _, n in line]), np.array([u[n][1] for _, n in line])
    er = np.gradient(ur, R) * 1e6
    et = np.where(R > 0, ur / np.where(R > 0, R, 1), 0) * 1e6
    return R, er, et, uz * 1000, floor


def main():
    out = {'preload_N': PRELOAD, 'wedge': round(WEDGE, 3), 'limit_TN0018_3.4_microstrain': 500, 'cases': []}
    for web in (.8, 1.2, 1.6, 2.4, 3.2):
        R, er, et, uz, floor = solve(web)
        land = R <= 1.55                       # half the long side of the package
        far = (R >= 3.4) & (R <= 6.4)
        case = {'web_mm': web, 'head_height_mm': round(max(P.HEIGHT_MIN, P.HEIGHT_MIN + web - P.WEB), 2),
                'strain_under_sensor_microstrain': round(float(np.abs(np.r_[er[land][1:], et[land][1:]]).max()), 1),
                'bow_over_3_mm_um': round(float(np.ptp(uz[land])), 3),
                'strain_at_4.9_mm_off_axis_microstrain': round(float(np.abs(np.r_[er[far], et[far]]).max()), 1)}
        out['cases'].append(case)
        print(case)
    fine = solve(.8, size=.06)
    out['mesh_check_0.06_mm_microstrain'] = round(float(np.abs(np.r_[fine[1][fine[0] <= 1.55][1:], fine[2][fine[0] <= 1.55][1:]]).max()), 1)
    # The same stretch if the board warms by 1 K on aluminium: 8 ppm/K difference between aluminium and FR4
    out['strain_per_kelvin_microstrain'] = 8
    print(out['mesh_check_0.06_mm_microstrain'])
    (HEAD / 'verification/strain.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
