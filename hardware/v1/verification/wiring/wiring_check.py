"""Wiring cross-checks for the V1 boards (read-only).

Inputs: <dir>/carrier_pads.json and vibration_pads.json from dump_pads.py, and
<dir>/carrier.xml and vibration.xml from `kicad-cli sch export netlist --format kicadxml`.
The population of each part comes from <board>/bom.csv.
Prints the page wiring.md: result, harness, index of nets and the pads of every part.
Exits non-zero on any mismatch, so a written page always shows zero mismatches.
Usage: python wiring_check.py <dir> [--output report.md] [carrier [vibration]]"""
import sys, csv, json, argparse, os, re, xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('directory',type=Path)
parser.add_argument('boards',nargs='*',default=['carrier','vibration'])
parser.add_argument('--output',type=Path)
args = parser.parse_args()
d = args.directory
V1 = Path(os.environ.get('PCB_V1_OUTPUT', Path(__file__).resolve().parents[2]))
bad = []
XIAO_GPIO = {'1': 'D0 / GPIO1', '2': 'D1 / GPIO2', '3': 'D2 / GPIO3', '4': 'D3 / GPIO4', '5': 'D4 / GPIO5', '6': 'D5 / GPIO6',
             '7': 'D6 / GPIO43 (U0TXD)', '8': 'D7 / GPIO44 (U0RXD)', '9': 'D8 / GPIO7', '10': 'D9 / GPIO8', '11': 'D10 / GPIO9',
             '12': '3V3', '13': 'GND', '14': '5V', '15': 'TP5 / GPIO39', '16': 'TP4 / GPIO40', '17': 'TP3 / GPIO41'}
BUILDS = {('Fit', 'Fit'): 'both builds', ('Fit', 'DNP'): 'SPI build', ('DNP', 'Fit'): 'DMS build', ('DNP', 'DNP'): 'not fitted'}
SIDE = {'F': 'front', 'B': 'back'}
TITLE = {'carrier': 'Carrier Rev A', 'vibration': 'Vibration board (archived)'}


def natural(ref):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', ref)]


def load(b):
    pads = json.loads((d / f'{b}_pads.json').read_text())
    x = ET.parse(d / f'{b}.xml')
    comps = {c.get('ref'): (c.findtext('value'), c.findtext('footprint')) for c in x.findall('.//components/comp')}
    sch = {}
    for net in x.findall('.//nets/net'):
        for n in net.findall('node'):
            sch[(n.get('ref'), n.get('pin'))] = (net.get('name').lstrip('/'), n.get('pinfunction') or '', n.get('pintype') or '')
    with (V1 / b / 'bom.csv').open(encoding='utf8') as file:
        bom = {row['Reference']: row for row in csv.DictReader(file)}
    return pads, comps, sch, bom


def fitted(row):
    spi, dms = row['Assembly'], row.get('DMS assembly') or row['Assembly']
    if spi == 'Mechanical': return 'test pad'
    if 'DMS assembly' not in row: return 'fitted' if spi == 'Fit' else 'not fitted'
    return BUILDS[(spi, dms)]


def show(net):
    return 'open' if net.startswith('unconnected') else f'`{net}`'


def at(p):
    return f"{p['x']-100:.3f}, {p['y']-80:.3f}"


def board(b):
    """Compare one board and return its result row and its Markdown sections."""
    pads, comps, sch, bom = load(b)
    named = [p for p in pads if p['pad']]
    pads_by_key = {(p['ref'],p['pad']) for p in named}
    for ref, pin in sorted(sch.keys() - pads_by_key):
        bad.append((b, ref, pin, 'missing PCB pad'))
    parts, nets = defaultdict(list), defaultdict(list)
    for p in sorted(named, key=lambda r: (natural(r['ref']), int(r['pad']) if r['pad'].isdigit() else 0)):
        s = sch.get((p['ref'], p['pad']))
        sn, pn = s[0] if s else '(none)', p['net'].lstrip('/')
        if sn != pn and not (sn.startswith('unconnected') and pn.startswith('unconnected')):
            bad.append((b, p['ref'], p['pad'], sn, pn))
        name = s[1] if s else ''
        if p['ref'] == 'U1' and b == 'carrier': name = f"{name} = {XIAO_GPIO[p['pad']]}"
        parts[p['ref']].append((p, name, pn))
        if not pn.startswith('unconnected'): nets[pn].append(f"{p['ref']}.{p['pad']}")
    unnumbered = Counter(p['ref'] for p in pads if not p['pad'])
    result = f"| {TITLE[b]} | {len(comps)} | {len(pads_by_key)} | {len(nets)} | {sum(pn.startswith('unconnected') for rows in parts.values() for _, _, pn in rows)} | 0 |"

    out = ['| Net | Pads (part.pad) |', '| --- | --- |']
    for net in sorted(nets, key=natural):
        out.append(f"| `{net}` | {', '.join(nets[net])} |")
    index, out = out, []
    big = {r: rows for r, rows in parts.items() if len(rows) > 2 or re.match(r'[PJ]\d', r)}
    tag = 'Vibration board, ' if b == 'vibration' else ''
    for title, pick in (('Connectors', lambda r: r[0] in 'PJ'), ('ICs and modules', lambda r: r[0] not in 'PJ')):
        heading = 'connectors' if tag and title == 'Connectors' else title
        out.append(f'\n#### {tag}{heading}\n')
        for ref in sorted((r for r in big if pick(r)), key=natural):
            rows = big[ref]; p = rows[0][0]
            out.append(f"##### {tag}{ref}: {p['value']}\n\nFootprint {p['fp']}, {SIDE[p['side']]} side, {fitted(bom[ref])}.\n")
            out.append('| Part.pad | Pin | Net | x, y (mm) |\n| --- | --- | --- | --- |')
            out += [f"| {ref}.{p['pad']} | {name} | {show(pn)} | {at(p)} |" for p, name, pn in rows]
            out.append('')
    out.append(f'#### {tag}{"two-pad parts" if tag else "Two-pad parts"}\n')
    out.append('Diodes: pad 1 is the cathode (K), pad 2 the anode (A).\n' if b == 'carrier' else '')
    out.append('| Part | Value | Footprint | Pad 1 net | Pad 2 net | Side | Pad 1 x, y | Pad 2 x, y | Fitted in |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |')
    for ref in sorted((r for r in parts if r not in big and len(parts[r]) == 2), key=natural):
        (p, _, n1), (q, _, n2) = parts[ref]
        out.append(f"| {ref} | {p['value']} | {p['fp']} | {show(n1)} | {show(n2)} | {SIDE[p['side']]} | {at(p)} | {at(q)} | {fitted(bom[ref])} |")
    out.append(f'\n#### {tag}{"test points" if tag else "Test points"}\n\n| Part | Net | Side | x, y (mm) |\n| --- | --- | --- | --- |')
    for ref in sorted((r for r in parts if len(parts[r]) == 1), key=natural):
        p, _, pn = parts[ref][0]
        out.append(f"| {ref} | {show(pn)} | {SIDE[p['side']]} | {at(p)} |")
    return result, index, out, parts, unnumbered


boards = {b: board(b) for b in args.boards}
# Harness contract is checked by contact number on the carrier. Binder colours are from the socket drawing.
expected = [('brown', 'SENSOR_1', 'MOSI', '+Ud'), ('white', 'SENSOR_2', 'CS', '-Ud'),
            ('blue', 'SENSOR_3', 'SCK', 'open'), ('black', 'GND', 'GND', '-Us'),
            ('grey', 'SENSOR_5', 'MISO', 'open'), ('pink', 'SENSOR_6', '3.3 V', '+Us')]
p4 = {p['pad']: pn for p, _, pn in boards['carrier'][3]['P4']}
harness = ['| Contact | Binder wire | Carrier net | SPI build (IIS3DWB) | DMS build (strain-gauge bridge) |\n| --- | --- | --- | --- | --- |']
for i, (colour, net, spi, dms) in enumerate(expected, 1):
    if p4[str(i)] != net: bad.append(('carrier', 'P4', str(i), net, p4[str(i)]))
    harness.append(f'| {i} | {colour} | `{net}` | {spi} | {dms} |')
if bad:
    print(*bad, sep='\n', file=sys.stderr)
    sys.exit(1)

skipped = '; '.join(f"{TITLE[b]}: " + ', '.join(f'{ref} ({n})' for ref, n in sorted(v[4].items(), key=lambda kv: natural(kv[0]))) for b, v in boards.items() if v[4])
page = ["""# Rev A wiring check

[Hardware overview](../README.md) · [Carrier schematic](../carrier/carrier.pdf) · [Bill of materials](../carrier/bom.csv) · [M8 harness](p4-sensoranschluss.md) · [Verification](README.md)

This page answers two questions. Does every pad on the board carry the net that the schematic gives it? And which net is on a given pin? Use it to trace a signal, to probe a board or to write a pin table.

**Result: no mismatch.** Every numbered pad of both boards has the net of its schematic pin. The [board build](../tools/build.ps1) runs the check and writes this page. A mismatch stops the build.

| Board | Parts in the schematic | Numbered pads compared | Nets | Pads left open on purpose | Mismatches |
| --- | ---: | ---: | ---: | ---: | ---: |"""]
page += [v[0] for v in boards.values()]
page.append(f"""
The carrier is the current design. The vibration board belongs to the earlier two-board design and has no connector on Rev A. It is checked on its own and kept for reference.

## How the check works

1. KiCad exports the netlist of the schematic: part, pin number, pin name, net.
2. [dump_pads.py](wiring/dump_pads.py) reads every pad from the board file: part, pad number, net, side, position.
3. [wiring_check.py](wiring/wiring_check.py) compares both lists by part and pad number, in both directions. A pin without a pad, a pad without a pin and a different net all count as a mismatch.
4. The script also compares the six contacts of P4 with the harness table below.

Pads without a number have no pin in the schematic and are not compared. They are mounting holes and the split solder-paste areas under U2 and U3 (number of pads in brackets). {skipped}.

## What the check cannot detect

| Not covered | Where to look |
| --- | --- |
| A wrong pin assignment that the schematic and the board share, for example a pin read wrongly from a datasheet | [Circuit review](README.md#circuit-review-of-2026-12-22) and the datasheets |
| Missing or broken copper: the check reads the net assigned to a pad, not the tracks | KiCad design rule check (DRC) in the [board build](README.md#carrier-rev-a) |
| Wrong part values and a wrong population. R36 and R40 must never be fitted together, but both are correct in the netlist | [Bill of materials](../carrier/bom.csv), columns `Assembly` and `DMS assembly` |
| The real cable: contact order, wire colours, a battery plug in P1 instead of P2 | Continuity test and the [warning on P1 and P2](../README.md#connectors) |
| Footprint geometry and electrical behaviour | [Verification overview](README.md) and tests on the first board |

## Find a pin or a net

- **You know the net:** search for it in the [net index](#net-index-of-the-carrier). It lists all pads as `part.pad`, for example `U1.10`.
- **You know the part:** search for the reference and the pad, for example `U12.27`, or open the [connectors](#connectors), the [ICs and modules](#ics-and-modules) or the [two-pad parts](#two-pad-parts).
- **You have a board in front of you:** the test points are listed [here](#test-points).

"Fitted in" and the note at each part name the build. The SPI build takes the external IIS3DWB, the DMS build a strain-gauge bridge. Both use the same board and the same nets. Parts marked "not fitted" are options (R1, and the open-collector pull-ups of the speed inputs). "open" means that the pin has no net on purpose.

## Binder M8 to P4 (contact number to contact number)

Match the M8 contact and the P4 hole by number. The wire colours are those of the Binder socket. Check the actual cable for continuity before power-up.
""")
page += harness
page.append("""
## Net index of the carrier
""")
page += boards['carrier'][1]
page.append("""
## Pad coordinates relative to the KiCad auxiliary origin (100, 80 mm)

The tables show one net per pad, because schematic and board agree. x and y are pad centres in millimetres, seen from the top for both sides: x grows towards USB, y away from the cable wall. The origin is that of the [enclosure fit](../fit.md#datum-and-outline), so the left edge of the carrier is at x = 7. The vibration board has its own frame.""")
for b, title in (('carrier', '### Carrier pin map'), ('vibration', '### Vibration pin map')):
    if b not in boards: continue
    page.append('\n' + title)
    if b == 'carrier':
        page.append('\nThe GPIO names of U1 come from the [XIAO pinout](../../../docs/hardware/xiao-esp32s3-pinout.md). TP3 to TP5 in the U1 table are pads on the underside of the XIAO, not the test points of the carrier.')
    else:
        page.append('\nThis is the archived sensor board with the Hirose DF40 plug J1. Its nets are independent of the carrier.\n')
        page += boards[b][1]
    page += boards[b][2]
report = re.sub(r'\n{3,}', '\n\n', '\n'.join(page)) + '\n'
if args.output:
    args.output.write_bytes(report.encode('utf8'))
    print(*(v[0] for v in boards.values()),'0 mismatches',sep='\n')
else:
    print(report)
