"""Wiring cross-checks for the V1 boards (read-only).

Inputs: <dir>/carrier_pads.json and vibration_pads.json from dump_pads.py, and
<dir>/carrier.xml and vibration.xml from `kicad-cli sch export netlist --format kicadxml`.
Prints Markdown tables: pin map per part (symbol pin name -> pad -> net -> PCB pad net),
the Binder/P4 harness and the XIAO GPIO map. Exits non-zero on any mismatch.
Usage: python wiring_check.py <dir> [--output report.md] [carrier [vibration]]"""
import sys, json, argparse, xml.etree.ElementTree as ET
from pathlib import Path
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('directory',type=Path)
parser.add_argument('boards',nargs='*',default=['carrier','vibration'])
parser.add_argument('--output',type=Path)
args = parser.parse_args()
d = args.directory
bad = []
XIAO_GPIO = {'1': 'D0 / GPIO1', '2': 'D1 / GPIO2', '3': 'D2 / GPIO3', '4': 'D3 / GPIO4', '5': 'D4 / GPIO5', '6': 'D5 / GPIO6',
             '7': 'D6 / GPIO43 (U0TXD)', '8': 'D7 / GPIO44 (U0RXD)', '9': 'D8 / GPIO7', '10': 'D9 / GPIO8', '11': 'D10 / GPIO9',
             '12': '3V3', '13': 'GND', '14': '5V', '15': 'TP5 / GPIO39', '16': 'TP4 / GPIO40', '17': 'TP3 / GPIO41'}
def load(b):
    pads = json.loads((d / f'{b}_pads.json').read_text())
    x = ET.parse(d / f'{b}.xml')
    comps = {c.get('ref'): (c.findtext('value'), c.findtext('footprint')) for c in x.findall('.//components/comp')}
    sch = {}
    for net in x.findall('.//nets/net'):
        for n in net.findall('node'):
            sch[(n.get('ref'), n.get('pin'))] = (net.get('name').lstrip('/'), n.get('pinfunction') or '', n.get('pintype') or '')
    return pads, comps, sch
out = []
summary = []
boards = {}
for b in args.boards:
    pads, comps, sch = load(b); boards[b] = pads
    pads_by_key = {(p['ref'],p['pad']) for p in pads if p['pad']}
    for ref, pin in sorted(sch.keys() - pads_by_key):
        bad.append((b, ref, pin, 'missing PCB pad'))
    summary.append(f"| {b} | {len(comps)} | {len(pads_by_key)} |")
    out.append(f'\n### {b} pin map\n\n| Ref | Value | Footprint | Pad | Symbol pin | Schematic net | PCB pad net | Side, x, y (mm) |\n| --- | --- | --- | --- | --- | --- | --- | --- |')
    for p in sorted(pads, key=lambda r: (r['ref'], int(r['pad']) if r['pad'].isdigit() else 0)):
        if not p['pad']: continue
        s = sch.get((p['ref'], p['pad']))
        sn = s[0] if s else '(none)'
        pn = p['net'].lstrip('/')
        ok = (sn == pn) or (sn.startswith('unconnected') and pn.startswith('unconnected'))
        if not ok: bad.append((b, p['ref'], p['pad'], sn, pn))
        name = s[1] if s else ''
        if p['ref'] == 'U1' and b == 'carrier': name += ' = ' + XIAO_GPIO[p['pad']]
        out.append(f"| {p['ref']} | {p['value']} | {p['fp']} | {p['pad']} | {name} | `{sn}` | `{pn}`{'' if ok else ' **MISMATCH**'} | {p['side']}, {p['x']-100:.3f}, {p['y']-80:.3f} |")
# Harness contract is checked by contact number on the carrier. Binder colours are from the socket drawing.
expected = [('brown', 'SENSOR_1', 'MOSI', '+Ud'), ('white', 'SENSOR_2', 'CS', '-Ud'),
            ('blue', 'SENSOR_3', 'SCK', 'open'), ('black', 'GND', 'GND', '-Us'),
            ('grey', 'SENSOR_5', 'MISO', 'open'), ('pink', 'SENSOR_6', '3.3 V', '+Us')]
p4 = {p['pad']: p['net'].lstrip('/') for p in boards['carrier'] if p['ref'] == 'P4'}
harness = ['## Binder M8 to P4 (contact number to contact number)\n']
harness.append('| Contact | Binder wire | Carrier net | IIS3DWB | DMS |\n| --- | --- | --- | --- | --- |')
for i, (colour, net, spi, dms) in enumerate(expected, 1):
    assert p4[str(i)] == net, (i, p4[str(i)], net)
    harness.append(f'| {i} | {colour} | {net} | {spi} | {dms} |')
if bad:
    print(*bad, sep='\n', file=sys.stderr)
    sys.exit(1)
header = """# Rev A wiring check

[Carrier schematic](../carrier/carrier.pdf) · [Assembly options](../carrier/bom.csv) · [M8 harness](p4-sensoranschluss.md)

**Zero net mismatches.** [The build](../tools/build.ps1) exports KiCad XML netlists, [reads PCB pads](wiring/dump_pads.py) and [compares both directions](wiring/wiring_check.py) by reference and pad number. This checks assigned nets. Copper connectivity requires DRC. Datasheet pin assignments, cable continuity and electrical behavior need separate verification.

| Board | Schematic parts | Numbered pads |
| --- | ---: | ---: |"""
intro = """
The archived DF40 vibration card is checked independently. The Rev A carrier uses an external sensor head. Select either the SPI or DMS population before assembly. Match M8 and P4 by contact number and check the actual cable before power-up. Keep P1 and P2 clearly labeled because their housings are interchangeable.
"""
report = '\n'.join([header,*summary,intro,*harness,'\n## Pad coordinates relative to the KiCad auxiliary origin (100, 80 mm)',*out])+'\n'
if args.output:
    args.output.write_text(report,encoding='utf8')
    print(*summary,'0 mismatches',sep='\n')
else:
    print(report)
