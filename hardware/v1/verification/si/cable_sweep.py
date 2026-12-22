"""Rev A SPI over the external sensor cable: read delay and overshoot over cable length and series resistor.

    .venv\\Scripts\\python.exe hardware/v1/verification/si/cable_sweep.py [--draw]

Uses the circuit model of rev_a.py (routed copper of out/rev-a-boards.json, SD branch, cable, sensor input) unchanged and
varies the length of the cable and the resistors R15, R29 and R30. Writes out/cable-sweep.json and figures/cable-margin.svg.
--draw only redraws the figure from the saved results. At 300 mm and 82 ohm the sweep has to give the numbers of out/rev-a.json.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out' / 'cable-sweep.json'
LENGTHS = (100, 200, 300, 400, 500, 750, 1000)
RESISTORS = (22, 33, 47, 68, 82, 100, 120)
OVERSHOOT_LIMIT = .3        # V above VDD_IO, absolute maximum rating of the IIS3DWB inputs (datasheet, page 9, table 6)


def simulate():
    sys.argv = [sys.argv[0], '--rev-a']
    import rev_a
    timing = json.loads((HERE / 'out' / 'rev-a.json').read_text('utf8'))['timing']
    row = next(r for r in timing['master_read'] if r['f_MHz'] == 5 and r['case'] == 'worst')
    miso, grid = [], []
    for length in LENGTHS:
        rev_a.CABLE['length_mm'] = length
        miso.append(rev_a.model('MISO')['probes']['ESP32-S3 pin']['t_vih_ns'])
        for ohm in RESISTORS:
            seen = {(s, d): rev_a.model(s, d, ohm)['probes']['IIS3DWB pin'] for s in ('SCK', 'MOSI', 'CS1') for d in ('nom', 'fast')}
            grid.append(dict(length_mm=length, ohm=ohm, sck_ns=seen['SCK', 'nom']['t_vih_ns'],
                             overshoot_nom_V=max(seen[s, 'nom']['overshoot_V'] for s in ('SCK', 'MOSI', 'CS1')),
                             overshoot_fast_V=max(seen[s, 'fast']['overshoot_V'] for s in ('SCK', 'MOSI', 'CS1')),
                             ringback_V=min(v['ringback_margin_V'] for v in seen.values())))
        print(length, 'mm done', flush=True)
    at = next(g for g in grid if g['length_mm'] == 300 and g['ohm'] == 82)
    if abs(at['sck_ns'] - timing['sck_flight_ns']) > .01 or abs(miso[LENGTHS.index(300)] - timing['miso_flight_ns']) > .01:
        raise SystemExit('The sweep does not reproduce out/rev-a.json')
    result = dict(sensor_output_ns=row['tv_so'], controller_worst_ns=row['sck_out'] + row['esp_in'] + row['esp_setup'], controller_best_ns=0,
                  overshoot_limit_V=OVERSHOOT_LIMIT, cable={**rev_a.CABLE, 'length_mm': 'swept'}, lengths_mm=LENGTHS, resistors_ohm=RESISTORS,
                  miso_ns=miso, grid=grid)
    OUT.write_text(json.dumps(result, indent=1) + '\n', encoding='utf8', newline='\n')


def draw():
    """Highest clock with margin over the cable length."""
    sys.path.insert(0, str(HERE.parent / 'spice'))
    import svgplot
    d = json.loads(OUT.read_text('utf8'))
    at = {(g['length_mm'], g['ohm']): g for g in d['grid']}
    lengths, ohms = d['lengths_mm'], d['resistors_ohm']

    def clock(controller):
        return [round(500 / (at[n, 82]['sck_ns'] + d['sensor_output_ns'] + m + controller), 3) for n, m in zip(lengths, d['miso_ns'])]
    best, worst = clock(d['controller_best_ns']), clock(d['controller_worst_ns'])
    svgplot.panels(HERE / 'figures' / 'cable-margin.svg', 'SPI clock limit over the sensor cable', 'Cable length (mm)',
                   [dict(series=[dict(x=lengths, y=best, label='ESP32-S3 0 ns', colour='#257de0', width=2.2),
                                 dict(x=lengths, y=worst, label='ESP32-S3 35 ns', colour='#f47230', width=2.2)],
                         ylabel='Highest clock (MHz)', ylim=(4, 10), hlines=[(5, '')], vlines=[(300, 'Rev A: at most 300 mm', 1)])],
                   width=900, right=190, panel_h=230, xlim=(100, 1000),
                   subtitle='Simulated delays with 82 ohm at the carrier. Below a line the read budget has margin. Dashed: firmware default 5 MHz and the planned 300 mm',
                   desc=f"Computed from simulated delays. With the pessimistic 35 ns of the ESP32-S3 the limit falls from {worst[0]:.1f} MHz at 100 mm to {worst[2]:.1f} MHz at 300 mm and {worst[-1]:.1f} MHz "
                        f"at 1000 mm. Without that delay it falls from {best[0]:.1f} to {best[2]:.1f} and {best[-1]:.1f} MHz.")


if __name__ == '__main__':
    if '--draw' not in sys.argv:
        simulate()
    draw()
