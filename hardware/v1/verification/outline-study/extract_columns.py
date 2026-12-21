"""Extract the corner column and boss cross-sections of the Hammond 1551WH case model.

Run with FreeCAD's console (freecadcmd extract_columns.py). It reads
hardware/v1/3d/enclosure/case_bottom.step, which make_parts.py cut out of
GSV-32L4_SG_Gesamtkonstruktion_Bohrungen_R01.step and moved into carrier coordinates
(x right, model y = -board y, z = 0 at the boss seat = carrier underside). It writes
columns.json next to this script: boundary points of the case cavity inside the four corner
windows for every slice height, plus the boss rings just below the seat.
"""
import json
from pathlib import Path
import Part
import FreeCAD as App

HERE = Path(__file__).resolve().parent
case = Part.read(str(HERE.parents[1] / "3d" / "enclosure" / "case_bottom.step")).Solids[0]

# Seat, board thickness, XIAO PCB, receptacle and up to just below the lid (z = 9.80).
LEVELS = [0.02, 0.4, 0.8, 1.2, 1.6, 2.4, 3.2, 4.8, 6.4, 8.0, 9.6]


def corner(x, y):
    return (x < 9.5 or x > 45.0) and (y < 9.5 or y > 20.0)


def points(z, keep):
    out = []
    for w in case.slice(App.Vector(0, 0, 1), z):
        pts = []
        for e in w.Edges:
            for p in e.discretize(max(2, int(e.Length / 0.1))):
                x, y = p.x, -p.y
                if -0.75 < x < 55.25 and -0.75 < y < 30.25 and keep(x, y):
                    pts.append([round(x, 3), round(y, 3)])
        if pts:
            out.append(pts)
    return out


data = {"source": "hardware/v1/3d/enclosure/case_bottom.step", "levels": {}, "bosses": {}}
for z in LEVELS:
    data["levels"]["%.2f" % z] = points(z, corner)
data["bosses"]["-0.50"] = points(-0.5, lambda x, y: 6 < x < 48.5 and 1.5 < y < 28)
(HERE / "columns.json").write_text(json.dumps(data), encoding="utf8")
