"""Read-only dump of every pad of both V1 boards: reference, pad number, side, global
position, rotation, size and net. Loads the boards with pcbnew and never saves them.
Usage (KiCad 8.0.9 python): python dump_pads.py <out_dir>"""
import os, sys, json
from pathlib import Path
import pcbnew as pcb
here = Path(os.environ.get('PCB_V1_OUTPUT', Path(__file__).resolve().parents[2]))
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[2:] or ('carrier', 'vibration'):
    b = pcb.LoadBoard(str(here / name / (name + '.kicad_pcb')))
    rows = []
    for f in b.GetFootprints():
        for p in f.Pads():
            pos = p.GetPosition(); sz = p.GetSize()
            rows.append(dict(ref=f.GetReference(), value=f.GetValue(), fp=str(f.GetFPID().GetLibItemName()),
                             side='B' if f.IsFlipped() else 'F', fp_x=pcb.ToMM(f.GetPosition().x), fp_y=pcb.ToMM(f.GetPosition().y),
                             fp_rot=f.GetOrientationDegrees(), pad=p.GetNumber(), x=round(pcb.ToMM(pos.x), 4), y=round(pcb.ToMM(pos.y), 4),
                             w=round(pcb.ToMM(sz.x), 3), h=round(pcb.ToMM(sz.y), 3), pad_rot=p.GetOrientationDegrees(),
                             net=p.GetNetname(), attr=f.GetAttributes()))
    (out / (name + '_pads.json')).write_text(json.dumps(rows, indent=1))
    print(name, len(rows), 'pads')
