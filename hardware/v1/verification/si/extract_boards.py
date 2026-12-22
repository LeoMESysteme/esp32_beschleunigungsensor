"""Dump the routed copper of both V1 boards to JSON, read-only.

Runs under the KiCad 8.0.9 Python (it needs pcbnew). The boards are loaded with
pcbnew.LoadBoard and never saved. Output: out/boards.json next to this script.
Started by run.py; can also be run alone:

    "%LOCALAPPDATA%\\Programs\\KiCad 8.0.9\\bin\\python.exe" extract_boards.py
"""
import json
import re
import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
V1 = HERE.parents[1]
MM = 1e-6  # KiCad internal units are nm


def pt(v):
    return [round(v.x * MM, 4), round(v.y * MM, 4)]


def polys(sps):
    """Outlines and holes of a SHAPE_POLY_SET as point lists (mm)."""
    out = []
    for i in range(sps.OutlineCount()):
        o = sps.Outline(i)
        ring = [pt(o.CPoint(k)) for k in range(o.PointCount())]
        holes = []
        for h in range(sps.HoleCount(i)):
            hh = sps.Hole(i, h)
            holes.append([pt(hh.CPoint(k)) for k in range(hh.PointCount())])
        out.append({'outline': ring, 'holes': holes})
    return out


def dump(name):
    path = V1 / name / f'{name}.kicad_pcb'
    b = pcbnew.LoadBoard(str(path))
    ds = b.GetDesignSettings()
    data = {'file': str(path.relative_to(V1.parents[1])).replace('\\', '/'), 'tracks': [], 'vias': [], 'pads': [], 'zones': [], 'footprints': []}
    for t in b.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            v = pcbnew.Cast_to_PCB_VIA(t) if hasattr(pcbnew, 'Cast_to_PCB_VIA') else t
            data['vias'].append({'net': t.GetNetname().lstrip('/'), 'at': pt(t.GetPosition()),
                                 'size': round(v.GetWidth() * MM, 4), 'drill': round(v.GetDrillValue() * MM, 4)})
        else:
            data['tracks'].append({'net': t.GetNetname().lstrip('/'), 'a': pt(t.GetStart()), 'b': pt(t.GetEnd()),
                                   'w': round(t.GetWidth() * MM, 4), 'layer': t.GetLayerName()})
    for f in b.GetFootprints():
        data['footprints'].append({'ref': f.GetReference(), 'value': f.GetValue(), 'at': pt(f.GetPosition()),
                                   'side': f.GetLayerName(), 'dnp': bool(f.IsDNP()) if hasattr(f, 'IsDNP') else False})
        for p in f.Pads():
            bb = p.GetBoundingBox()
            layers = [l for l in ('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu') if p.IsOnLayer(b.GetLayerID(l))]
            data['pads'].append({'ref': f.GetReference(), 'pad': p.GetNumber(), 'net': p.GetNetname().lstrip('/'),
                                 'at': pt(p.GetPosition()), 'bbox': [round(bb.GetLeft() * MM, 4), round(bb.GetTop() * MM, 4),
                                                                     round(bb.GetRight() * MM, 4), round(bb.GetBottom() * MM, 4)],
                                 'layers': layers, 'drill': round(p.GetDrillSize().x * MM, 4)})
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for lid in z.GetLayerSet().Seq():
            data['zones'].append({'net': z.GetNetname().lstrip('/'), 'layer': b.GetLayerName(lid),
                                  'filled': polys(z.GetFilledPolysList(lid))})
    edge = b.GetBoardEdgesBoundingBox()
    data['edge_bbox'] = [edge.GetLeft() * MM, edge.GetTop() * MM, edge.GetRight() * MM, edge.GetBottom() * MM]
    # Stackup as written in the board setup (the SWIG wrapper does not expose the list, so
    # read the S-expression text; the file is only read).
    text = path.read_text(encoding='utf-8')
    block = text[text.index('(stackup'):text.index('(copper_finish')]
    stack = []
    for m in re.finditer(r'\(layer "([^"]+)"\s*\(type "([^"]+)"\)([^()]*(?:\([^()]*\)[^()]*)*)\)', block):
        th = re.search(r'\(thickness ([\d.]+)\)', m.group(3))
        er = re.search(r'\(epsilon_r ([\d.]+)\)', m.group(3))
        stack.append({'name': m.group(1), 'type': m.group(2), 'thickness': float(th.group(1)) if th else None,
                      'epsilon_r': float(er.group(1)) if er else None})
    data['stackup'] = stack
    return data


filename = 'rev-a-boards.json' if '--rev-a' in sys.argv else 'boards.json'
out = {n: dump(n) for n in ('carrier', 'vibration')}
(HERE / 'out').mkdir(exist_ok=True)
(HERE / 'out' / filename).write_text(json.dumps(out, indent=1), encoding='utf-8')
print('wrote', HERE / 'out' / filename, {k: (len(v['tracks']), len(v['vias']), len(v['pads'])) for k, v in out.items()})
sys.exit(0)
