"""Wiring cross-checks for the V1 boards (read-only).

Inputs: <dir>/carrier_pads.json and vibration_pads.json from dump_pads.py, and
<dir>/carrier.xml and vibration.xml from `kicad-cli sch export netlist --format kicadxml`.
Prints Markdown tables: pin map per part (symbol pin name -> pad -> net -> PCB pad net),
the DF40 J1 cross-board table by physical position, the XIAO GPIO table and the
mounting-hole alignment. Exits non-zero on any mismatch.
Usage: python wiring_check.py <dir>"""
import sys, json, xml.etree.ElementTree as ET
from pathlib import Path
d = Path(sys.argv[1]); bad = []
XIAO_GPIO = {'1': 'D0 / GPIO1', '2': 'D1 / GPIO2', '3': 'D2 / GPIO3', '4': 'D3 / GPIO4', '5': 'D4 / GPIO5', '6': 'D5 / GPIO6',
             '7': 'D6 / GPIO43 (U0TXD)', '8': 'D7 / GPIO44 (U0RXD)', '9': 'D8 / GPIO7', '10': 'D9 / GPIO8', '11': 'D10 / GPIO9',
             '12': '3V3', '13': 'GND', '14': '5V'}
def load(b):
    pads = json.loads((d / f'{b}_pads.json').read_text())
    x = ET.parse(d / f'{b}.xml')
    comps = {c.get('ref'): (c.findtext('value'), c.findtext('footprint')) for c in x.findall('.//components/comp')}
    pinname = {}
    for lp in x.findall('.//libparts/libpart'):
        for p in lp.findall('.//pins/pin'):
            pinname[(lp.get('part'), p.get('num'))] = p.get('name')
    sch = {}
    for net in x.findall('.//nets/net'):
        for n in net.findall('node'):
            sch[(n.get('ref'), n.get('pin'))] = (net.get('name').lstrip('/'), n.get('pinfunction') or '', n.get('pintype') or '')
    return pads, comps, sch
out = []
total_parts = total_pins = 0
boards = {}
for b in ('carrier', 'vibration'):
    pads, comps, sch = load(b); boards[b] = pads
    out.append(f'\n### {b} pin map\n\n| Ref | Value | Footprint | Pad | Symbol pin | Schematic net | PCB pad net | Side, x, y (mm) |\n| --- | --- | --- | --- | --- | --- | --- | --- |')
    total_parts += len(comps)
    for p in sorted(pads, key=lambda r: (r['ref'], int(r['pad']) if r['pad'].isdigit() else 0)):
        if not p['pad']: continue
        s = sch.get((p['ref'], p['pad']))
        sn = s[0] if s else '(none)'
        pn = p['net'].lstrip('/')
        ok = (sn == pn) or (sn.startswith('unconnected') and pn.startswith('unconnected'))
        if not ok: bad.append((b, p['ref'], p['pad'], sn, pn))
        total_pins += 1
        name = s[1] if s else ''
        if p['ref'] == 'U1' and b == 'carrier': name += ' = ' + XIAO_GPIO[p['pad']]
        out.append(f"| {p['ref']} | {p['value']} | {p['fp']} | {p['pad']} | {name} | `{sn}` | `{pn}`{'' if ok else ' **MISMATCH**'} | {p['side']}, {p['x']-100:.3f}, {p['y']-80:.3f} |")
# DF40 cross-board table by physical position (both boards share the same origin; the plug sits on the
# daughterboard underside, so its pads face the carrier receptacle pads at the same x, y).
c = [p for p in boards['carrier'] if p['ref'] == 'J1']; v = [p for p in boards['vibration'] if p['ref'] == 'J1']
out.append('\n### J1 DF40 cross-board table (matched by position, not by pad number)\n\n| Carrier pad | Carrier x, y (mm) | Carrier net | Facing plug pad | Plug x, y (mm) | Daughterboard net | Result |\n| --- | --- | --- | --- | --- | --- | --- |')
for cp in sorted(c, key=lambda r: int(r['pad'])):
    # nearest plug pad in the same column (same y within 0.05 mm for contacts) and the same row side
    side = 1 if cp['x'] > 114.8 else -1
    cand = [vp for vp in v if (1 if vp['x'] > 114.8 else -1) == side]
    vp = min(cand, key=lambda r: abs(r['y'] - cp['y']) + (0 if int(r['pad']) <= 12 else 0.0))
    if int(cp['pad']) > 12:
        vp = min(cand, key=lambda r: abs(r['y'] - cp['y']) if int(r['pad']) > 12 else 9)
    cn, vn = cp['net'].lstrip('/'), vp['net'].lstrip('/')
    if int(cp['pad']) <= 12 and abs(vp['y'] - cp['y']) > 0.05: bad.append(('J1 column offset', cp['pad'], vp['pad']))
    if vn.startswith('unconnected'): res = 'daughterboard leaves it open'
    elif cn == vn and cp['pad'] == vp['pad']: res = 'match'
    else: res = '**MISMATCH**'; bad.append(('J1', cp['pad'], cn, vp['pad'], vn))
    out.append(f"| {cp['pad']} | {cp['x']-100:.3f}, {cp['y']-80:.3f} | `{cn}` | {vp['pad']} | {vp['x']-100:.3f}, {vp['y']-80:.3f} | `{vn}` | {res} |")
out.append('\n### Mounting holes\n\n| Hole | Carrier x, y | Daughterboard x, y |\n| --- | --- | --- |')
for h in ('H1', 'H2'):
    a = [p for p in boards['carrier'] if p['ref'] == h][0]; b2 = [p for p in boards['vibration'] if p['ref'] == h][0]
    if abs(a['x'] - b2['x']) > 0.01 or abs(a['y'] - b2['y']) > 0.01: bad.append(('hole', h))
    out.append(f"| {h} | {a['x']-100:.2f}, {a['y']-80:.2f} | {b2['x']-100:.2f}, {b2['y']-80:.2f} |")
print('\n'.join(out))
print(f'\n{total_parts} parts (schematic components incl. mechanical), {total_pins} pads compared; mismatches: {len(bad)}')
for b in bad: print('MISMATCH', b)
sys.exit(1 if bad else 0)
