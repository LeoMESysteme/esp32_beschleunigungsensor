"""Draws figures/read-margin.svg: SPI read margin over the clock, archived DF40 design and Rev A.

    .venv\\Scripts\\python.exe hardware/v1/verification/si/read_margin.py

Reads the delay sums from out/results.json (DF40) and out/rev-a.json (M8 cable). Between the four
clocks in the files the margin follows from the same budget: half a period minus the delay sum.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'spice'))
import svgplot  # noqa: E402

BOARDS = (('results.json', 'DF40 (archived)', '#257de0'), ('rev-a.json', 'Rev A, 30 cm cable', '#f47230'))
CASES = (('best', 'ESP32-S3 0 ns', None), ('worst', 'ESP32-S3 35 ns', '6 4'))
clocks = [4 + i * 0.05 for i in range(141)]
series, at5 = [], {}
for file, board, colour in BOARDS:
    rows = json.loads((HERE / 'out' / file).read_text('utf-8'))['timing']['master_read']
    for case, label, dash in CASES:
        used = next(r['used_ns'] for r in rows if r['case'] == case)
        for r in rows:
            if r['case'] == case:
                assert abs(500 / r['f_MHz'] - used - r['margin_ns']) < 0.02, r
        at5[file, case] = 100 - used
        series.append(dict(x=clocks, y=[500 / f - used for f in clocks], label=f'{board}, {label}', colour=colour, dash=dash, width=2))
svgplot.panels(HERE / 'figures' / 'read-margin.svg', 'SPI read margin over the clock', 'SPI clock (MHz)',
               [dict(series=series, ylabel='Read margin (ns)', ylim=(-50, 80), hlines=[(0, 'no margin left')], vlines=[(5, 'firmware default')])],
               width=900, right=250, xlim=(4, 11), panel_h=260,
               subtitle='Computed. The sensor delay is 50 ns in every case. ESP32-S3 delays: none, or 35 ns as the pessimistic assumption',
               desc=f"Computed. At 5 MHz every case has margin: {at5['results.json', 'best']:.1f} and {at5['results.json', 'worst']:.1f} ns for the archived "
                    f"DF40 design, {at5['rev-a.json', 'best']:.1f} and {at5['rev-a.json', 'worst']:.1f} ns for Rev A with a 30 cm cable. At 10 MHz no case has margin.")
