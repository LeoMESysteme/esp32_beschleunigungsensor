"""Generate the KiCad project of the external sensor head: schematic, footprints, board, parts list.

Runs under the KiCad 8.0.9 Python like tools/gen.py and tools/pcb.py, whose footprint table and
helpers it uses. All geometry is in this file and params.py: change it here, not in KiCad.
Usage: build.ps1, or <KiCad 8>\\bin\\python.exe hardware/v1/sensor-head/tools/board.py
"""
import csv
import json
import math
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'tools')]
import pcbnew  # noqa: E402
import gen  # noqa: E402
import params as P  # noqa: E402

NAME = 'sensor-head'
OUT = HERE.parent / 'board'
OX, OY = 100.0, 100.0


def uid(s):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'local:v1:sensor-head:' + s))


ROOT = uid('root')

# --- Footprints: courtyard w, h and pads (x, y, w, h) ------------------------------------------
fp = {k: gen.fp[k] for k in ('C0402', 'C0603', 'R0603')}
# TN0018 section 3.7: land = package pad + 0.1 mm for pad gaps above 0.2 mm. Pads 0.475 x 0.25 (DS12569, page 49).
L, W = .575, .35
fp['LGA14'] = (3.6, 3.1, [(-1.1625, y, L, W) for y in (-.75, -.25, .25, .75)] + [(x, .9125, W, L) for x in (-.5, 0, .5)] +
               [(1.1625, y, L, W) for y in (.75, .25, -.25, -.75)] + [(x, -.9125, W, L) for x in (.5, 0, -.5)])
# TI land pattern DQA0010A, SLVSBO7 page 29.
fp['USON10_DQA'] = (1.7, 2.8, [(-.4175, y, .565, .4 if y == 0 else .2) for y in (-1, -.5, 0, .5, 1)] +
                    [(.4175, y, .565, .4 if y == 0 else .2) for y in (1, .5, 0, -.5, -1)])
# TI land pattern DYA0002A, SLVSBO7 page 25.
fp['SOD523_DYA'] = (2.4, 1.1, [(-.74, 0, .67, .4), (.74, 0, .67, .4)])
# Convex array 2.0 x 1.0 mm, pitch 0.5 mm: pads of the KiCad footprint R_Array_Convex_4x0402.
fp['RArray4x0402'] = (1.8, 2.4, [(-.5, y, .5, .4 if abs(y) > .5 else .3) for y in (-.75, -.25, .25, .75)] +
                      [(.5, y, .5, .4 if abs(y) > .5 else .3) for y in (.75, .25, -.25, -.75)])
fp['WirePads6'] = (0, 0, [(*P.WIRE_PADS[i], P.PAD_L, P.PAD_W) for i in range(1, 7)])
fp['PinContact'] = (1.5, 1.5, [(0, 0, 1.5, 1.5)])      # plated hole: 0.2 mm ring around the contact pin
fp['PinHole'] = (1.7, 1.7, [])
# Diodes DS43394, page 6: suggested pad layout DO-219AA
fp['DO219AA'] = (4.4, 2.1, [(-1.43, 0, 1.34, 1.8), (1.43, 0, 1.34, 1.8)])
MODEL = {'DO219AA': 'Diode_SMD.3dshapes/D_SMF.step',
         'LGA14': 'Package_LGA.3dshapes/LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y.step',
         'USON10_DQA': 'Package_SON.3dshapes/USON-10_2.5x1.0mm_P0.5mm.step',
         'SOD523_DYA': 'Diode_SMD.3dshapes/D_SOD-523.step',
         'RArray4x0402': 'Resistor_SMD.3dshapes/R_Array_Convex_4x0402.step',
         'R0603': 'Resistor_SMD.3dshapes/R_0603_1608Metric.step',
         'C0603': 'Capacitor_SMD.3dshapes/C_0603_1608Metric.step',
         'C0402': 'Capacitor_SMD.3dshapes/C_0402_1005Metric.step'}

# --- Parts: value, footprint, x, y, angle, nets, pin names, manufacturer, part number, purpose ----
SIG = {i: c[0] for i, c in P.CONTACTS.items()}
PARTS = {
    'J1': ('M8 CABLE 6x0.25', 'WirePads6', 0, 0, 0, [SIG[i] for i in range(1, 7)], [SIG[i] for i in range(1, 7)],
           'Binder', '77 3505 0000 50706-0200', 'Cable with M8 plug, cut to 0.30 m, soldered to six pads'),
    'D1': ('TPD4E05U06DQAR', 'USON10_DQA', -4.9, 0, 0,
           'CS SCK GND MOSI MISO MISO MOSI GND SCK CS'.split(), 'D1+ D1- GND D2+ D2- NC6 NC7 GND8 NC9 NC10'.split(),
           'Texas Instruments', 'TPD4E05U06DQAR', 'ESD clamp of the four signals, flow-through'),
    'D2': ('TPD1E05U06DYAR', 'SOD523_DYA', -.05, -4.36, 270, ['3V3', 'GND'], ['IO', 'GND'],
           'Texas Instruments', 'TPD1E05U06DYAR', 'ESD clamp of the supply contact'),
    'RN1': ('4x33R', 'RArray4x0402', -2.85, 0, 0, 'CS SCK MOSI MISO SDO SDI SPC CS_U'.split(), [str(i) for i in range(1, 9)],
            'Panasonic', 'EXB-28V330JX', 'MISO source resistor; limits the ESD current into the three inputs'),
    'R1': ('4R7', 'R0603', 1.95, -4.9, 0, ['3V3', 'VS'], ['1', '2'],
           'Yageo', 'RC0603FR-074R7L', 'Damps cable inductance and capacitors'),
    'C1': ('100n', 'C0402', .9, -2.6, 0, ['VS', 'GND'], ['1', '2'], 'Murata', 'GRM155R71C104KA88D', 'VDD, pin 8'),
    'C2': ('100n', 'C0402', 2.35, .5, 90, ['VS', 'GND'], ['1', '2'], 'Murata', 'GRM155R71C104KA88D', 'VDD_IO, pin 5'),
    'C3': ('1u', 'C0603', 3.4, -3.45, 0, ['VS', 'GND'], ['1', '2'], 'Murata', 'GRM188R71C105KE15D', 'Reservoir behind R1'),
    'D3': ('SMF4L200CA', 'DO219AA', 2.27, 4.455, 207, ['GND', 'HEAD'], ['1', '2'],
           'Diodes Incorporated', 'SMF4L200CA-7', 'ESD path from GND to the metal head, open up to 200 V'),
    'H1': ('PIN 1x4', 'PinContact', *P.PINS['H1'], 0, ['HEAD'], ['1'], 'any', 'ISO 2338 1 m6 x 4', 'Dowel pin in the head: alignment and ESD contact'),
    'U1': ('IIS3DWBTR', 'LGA14', 0, 0, 90, 'SDO GND GND - VS GND GND VS - - - CS_U SPC SDI'.split(),
           'SDO RES RES INT1 VDD_IO GND GND VDD INT2 RES RES CS SPC SDI'.split(),
           'STMicroelectronics', 'IIS3DWBTR', 'Vibration sensor'),
}
NETS = sorted({n for p in PARTS.values() for n in p[5] if n != '-'})


def netname(n):
    return n if n == 'GND' else '/' + n


# ================================================================================ schematic ====
def schematic():
    lib, items, symbols = {}, [], []

    def ef(z=1.27, just='', hide=False):
        return f'(effects (font (size {z} {z}))' + (f' (justify {just})' if just else '') + (' (hide yes)' if hide else '') + ')'

    def poly(pts, w=.254, fill='none', color=''):
        return '(polyline (pts ' + ' '.join(f'(xy {a} {b})' for a, b in pts) + f') (stroke (width {w}) (type default){color}) (fill (type {fill})))'

    def rect(x1, y1, x2, y2, fill='background'):
        return f'(rectangle (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.254) (type default)) (fill (type {fill})))'

    def label_in(t, x, y, z=1.0, just=''):
        return f'(text "{t}" (at {x} {y} 0) {ef(z, just)})'

    def sym(name, pre, body, pins, hide_num=False, hide_name=False, power=False, bom=True):
        pp = ''.join(f'(pin {kind} line (at {x} {y} {a}) (length {ln}) (name "{nm}" {ef(1.1)}) (number "{no}" {ef(1.0)}))'
                     for no, nm, kind, x, y, a, ln in pins)
        flags = ('(power) ' if power else '') + ('(pin_numbers hide) ' if hide_num else '') + \
            ('(pin_names (offset 0.5) hide) ' if hide_name else '(pin_names (offset 0.7)) ')
        yn = 'yes' if bom else 'no'
        lib[name] = (f'(symbol "V1:{name}" {flags}(exclude_from_sim no) (in_bom {yn}) (on_board {yn}) '
                     f'(property "Reference" "{pre}" (at 0 0 0) {ef()}) (property "Value" "{name}" (at 0 2 0) {ef()}) '
                     f'(property "Footprint" "" (at 0 0 0) {ef(hide=True)}) (property "Datasheet" "" (at 0 0 0) {ef(hide=True)}) '
                     f'(symbol "{name}_0_1" {body}) (symbol "{name}_1_1" {pp}))')
        return {p[0]: (p[3], p[4]) for p in pins}

    where = {}

    def place(ref, name, x, y, pins, rx, ry, vx, vy, value=None, foot='', just='left', bom=True, hide_ref=False):
        value = value or PARTS[ref][0]
        extra = ''
        if ref in PARTS:
            extra = ''.join(f' (property "{k}" "{v}" (at {x} {y} 0) {ef(hide=True)})' for k, v in
                            (('Manufacturer', PARTS[ref][7]), ('MPN', PARTS[ref][8]), ('Purpose', PARTS[ref][9])))
        yn = 'yes' if bom else 'no'
        symbols.append(f'(symbol (lib_id "V1:{name}") (at {x} {y} 0) (unit 1) (exclude_from_sim no) (in_bom {yn}) (on_board {yn}) (dnp no) '
                       f'(uuid "{uid(ref)}") (property "Reference" "{ref}" (at {rx} {ry} 0) {ef(1.27, just, hide_ref)}) '
                       f'(property "Value" "{value}" (at {vx} {vy} 0) {ef(1.27, just)}) (property "Footprint" "{foot}" (at {x} {y} 0) {ef(hide=True)}) '
                       f'(property "Datasheet" "" (at {x} {y} 0) {ef(hide=True)}){extra} ' +
                       ' '.join(f'(pin "{n}" (uuid "{uid(ref + ":pin" + n)}"))' for n in pins) +
                       f' (instances (project "{NAME}" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
        for n, (px, py) in pins.items():
            where[ref, n] = (round(x + px, 3), round(y - py, 3))

    count = [0]

    def nid(kind):
        count[0] += 1
        return uid(f'{kind}{count[0]}')

    def wire(*pts):
        for a, b in zip(pts, pts[1:]):
            items.append(f'(wire (pts (xy {a[0]} {a[1]}) (xy {b[0]} {b[1]})) (stroke (width 0) (type default)) (uuid "{nid("w")}"))')

    def junction(x, y):
        items.append(f'(junction (at {x} {y}) (diameter 0) (color 0 0 0 0) (uuid "{nid("j")}"))')

    def label(net, x, y, just='left bottom'):
        items.append(f'(label "{net}" (at {x} {y} 0) {ef(1.27, just)} (uuid "{nid("l")}"))')

    def nc(ref, pin):
        x, y = where[ref, pin]
        items.append(f'(no_connect (at {x} {y}) (uuid "{nid("nc")}"))')

    def text(x, y, t, z=1.5):
        items.append(f'(text "{t}" (exclude_from_sim no) (at {x} {y} 0) {ef(z, "left top")} (uuid "{nid("t")}"))')

    def box(x, y, w, h, title):
        items.append(f'(rectangle (start {x} {y}) (end {x + w} {y + h}) (stroke (width 0.2) (type dash) (color 39 104 118 1)) (fill (type none)) (uuid "{nid("b")}"))')
        text(x + 2, y + 2, title, 2.0)

    # Library
    res = rect(-1.016, 2.54, 1.016, -2.54, 'none')
    cap = poly([(-2.032, .762), (2.032, .762)], .5) + poly([(-2.032, -.762), (2.032, -.762)], .5)
    vert = lambda a, b: [('1', a, 'passive', 0, 3.81, 270, 1.27), ('2', b, 'passive', 0, -3.81, 90, 1.27)]  # noqa: E731
    capv = [('1', '1', 'passive', 0, 3.81, 270, 3.048), ('2', '2', 'passive', 0, -3.81, 90, 3.048)]
    p_c = sym('Capacitor', 'C', cap, capv, True, True)
    p_r = sym('Resistor', 'R', rect(-2.54, 1.016, 2.54, -1.016, 'none'),
              [('1', '1', 'passive', -3.81, 0, 0, 1.27), ('2', '2', 'passive', 3.81, 0, 180, 1.27)], True, True)
    tvs = poly([(0, 2.54), (0, -2.54)]) + poly([(-1.27, -1.27), (1.27, -1.27), (0, 1.27), (-1.27, -1.27)], fill='outline') + \
        poly([(-1.78, .77), (-1.27, 1.27), (1.27, 1.27), (1.78, 1.77)])
    p_d2 = sym('TVS_1', 'D', tvs, vert('IO', 'GND'), False, True)
    rows = {'CS': 7.62, 'SCK': 2.54, 'MOSI': -2.54, 'MISO': -7.62}
    order = ['CS', 'SCK', 'MOSI', 'MISO']
    body = rect(-7.62, 11.43, 7.62, -15.24)
    p_d1 = sym('TVS_4_flow', 'D', body,
               [(n, nm, 'passive', -12.7, y, 0, 5.08) for n, nm, y in
                (('1', 'D1+', 7.62), ('2', 'D1-', 2.54), ('4', 'D2+', -2.54), ('5', 'D2-', -7.62), ('3', 'GND', -12.7))] +
               [(n, nm, 'passive', 12.7, y, 180, 5.08) for n, nm, y in
                (('10', 'NC', 7.62), ('9', 'NC', 2.54), ('7', 'NC', -2.54), ('6', 'NC', -7.62), ('8', 'GND', -12.7))])
    body = rect(-6.35, 11.43, 6.35, -11.43) + ''.join(
        rect(-2.54, y + .9, 2.54, y - .9, 'none') + poly([(-6.35, y), (-2.54, y)]) + poly([(2.54, y), (6.35, y)]) for y in rows.values())
    p_rn = sym('Array_4R', 'RN', body, [(str(i + 1), str(i + 1), 'passive', -10.16, rows[s], 0, 3.81) for i, s in enumerate(order)] +
               [(str(8 - i), str(8 - i), 'passive', 10.16, rows[s], 180, 3.81) for i, s in enumerate(order)], False, True)
    left = [('12', 'CS', 'input', 7.62), ('13', 'SPC', 'input', 2.54), ('14', 'SDI', 'input', -2.54), ('1', 'SDO', 'tri_state', -7.62),
            ('2', 'RES', 'input', -15.24), ('3', 'RES', 'input', -17.78)]
    right = [('8', 'VDD', 'power_in', 7.62), ('5', 'VDD_IO', 'power_in', 2.54), ('4', 'INT1', 'bidirectional', -2.54), ('9', 'INT2', 'output', -5.08),
             ('10', 'RES', 'passive', -7.62), ('11', 'RES', 'passive', -10.16), ('6', 'GND', 'power_in', -15.24), ('7', 'GND', 'power_in', -17.78)]
    p_u = sym('IIS3DWB', 'U', rect(-12.7, 12.7, 12.7, -20.32), [(n, nm, k, -17.78, y, 0, 5.08) for n, nm, k, y in left] +
              [(n, nm, k, 17.78, y, 180, 5.08) for n, nm, k, y in right])
    jy = {6: 45.72, 2: 7.62, 3: 2.54, 1: -2.54, 5: -7.62, 4: -20.32}
    body = rect(-12.7, 50.8, 5.08, -25.4) + ''.join(label_in(P.CONTACTS[i][1], -10.9, y, 1.27, 'left') for i, y in jy.items())
    p_j = sym('Cable_M8_6', 'J', body, [(str(i), P.CONTACTS[i][0], 'power_out' if i in (4, 6) else 'passive', 10.16, y, 180, 5.08) for i, y in jy.items()])
    gnd = poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)])
    p_g = sym('GND', '#PWR', gnd, [('1', 'GND', 'power_in', 0, 0, 270, 0)], True, True, power=True, bom=False)
    p_f = sym('PWR_FLAG', '#FLG', poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)]),
              [('1', 'pwr', 'power_out', 0, 0, 90, 0)], True, True, power=True, bom=False)
    g = [0]

    def ground(x, y):
        g[0] += 1
        place(f'#PWR{g[0]:02d}', 'GND', x, y, p_g, x, y + 6, x, y + 4.2, 'GND', just='', bom=False, hide_ref=True)

    p_sg = sym('TVS_2', 'D', poly([(-2.54, 0), (2.54, 0)]) + poly([(-2.54, 1.27), (-2.54, -1.27), (0, 0), (-2.54, 1.27)], fill='outline') +
               poly([(2.54, 1.27), (2.54, -1.27), (0, 0), (2.54, 1.27)], fill='outline') + poly([(-.5, 1.7), (0, 1.27), (0, -1.27), (.5, -1.7)]),
               [('1', '1', 'passive', -6.35, 0, 0, 3.81), ('2', '2', 'passive', 6.35, 0, 180, 3.81)], False, True)
    p_h = sym('Contact_pin', 'H', '(circle (center 0 0) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type background)))',
              [('1', 'PIN', 'passive', -5.08, 0, 0, 3.81)], True, True)
    fpn = lambda r: 'V1:' + PARTS[r][1]  # noqa: E731
    yp, ym = 50.8, 96.52
    place('J1', 'Cable_M8_6', 33.02, ym, p_j, 20.32, 42.5, 27, 42.5, foot=fpn('J1'))
    place('D1', 'TVS_4_flow', 83.82, ym, p_d1, 76.2, 83, 82, 83, foot=fpn('D1'))
    place('RN1', 'Array_4R', 124.46, ym, p_rn, 118.11, 83, 125, 83, foot=fpn('RN1'))
    place('U1', 'IIS3DWB', 177.8, ym, p_u, 165.1, 81.8, 171, 81.8, foot=fpn('U1'))
    for s, jn, dl, dr, rl, rr, un, uname in (('CS', '2', '1', '10', '1', '8', '12', 'CS_U'), ('SCK', '3', '2', '9', '2', '7', '13', 'SPC'),
                                             ('MOSI', '1', '4', '7', '3', '6', '14', 'SDI'), ('MISO', '5', '5', '6', '4', '5', '1', 'SDO')):
        wire(where['J1', jn], where['D1', dl])
        wire(where['D1', dr], where['RN1', rl])
        wire(where['RN1', rr], where['U1', un])
        y = where['J1', jn][1]
        label(s, 50.8, y)
        label(s, 100.33, y)
        label(uname, 140.97, y)
    # Ground pins
    x, y = where['J1', '4']
    wire((x, y), (53.34, y), (53.34, 121.92))
    ground(53.34, 121.92)
    for pin, dx in (('3', -2.54), ('8', 2.54)):
        x, y = where['D1', pin]
        wire((x, y), (x + dx, y), (x + dx, 116.84))
        ground(x + dx, 116.84)
    for pins, dx in ((('2', '3'), -2.54), (('6', '7'), 2.54)):
        (x, y1), (_, y2) = where['U1', pins[0]], where['U1', pins[1]]
        wire((x, y1), (x + dx, y1), (x + dx, y2), (x + dx, 121.92))
        wire((x, y2), (x + dx, y2))
        junction(x + dx, y2)
        ground(x + dx, 121.92)
    for pin in ('4', '9', '10', '11'):
        nc('U1', pin)
    # Supply rail
    for ref, name, x, pins in (('D2', 'TVS_1', 76.2, p_d2), ('C3', 'Capacitor', 132.08, p_c), ('C1', 'Capacitor', 154.94, p_c), ('C2', 'Capacitor', 177.8, p_c)):
        place(ref, name, x, yp + 6.35, pins, x + 3.2, yp + 5.2, x + 3.2, yp + 7.7, foot=fpn(ref))
        wire((x, yp), where[ref, '1'])
        junction(x, yp)
        wire(where[ref, '2'], (x, yp + 12.7))
        ground(x, yp + 12.7)
    place('R1', 'Resistor', 104.14, yp, p_r, 100.4, yp - 3, 104.8, yp - 3, foot=fpn('R1'))
    wire(where['J1', '6'], (76.2, yp))
    wire((76.2, yp), where['R1', '1'])
    xs = 208.28
    wire(where['R1', '2'], (116.84, yp))
    wire((116.84, yp), (132.08, yp))
    wire((132.08, yp), (154.94, yp))
    wire((154.94, yp), (177.8, yp))
    wire((177.8, yp), (xs, yp), (xs, where['U1', '8'][1]))
    wire((xs, where['U1', '8'][1]), (xs, where['U1', '5'][1]), where['U1', '5'])
    wire(where['U1', '8'], (xs, where['U1', '8'][1]))
    junction(xs, where['U1', '8'][1])
    place('#FLG01', 'PWR_FLAG', 116.84, yp, p_f, 116.84, yp - 6, 116.84, yp - 4.2, 'PWR_FLAG', just='', bom=False, hide_ref=True)
    junction(116.84, yp)
    label('3V3', 52.07, yp)
    label('VS', 120.65, yp)
    text(158.1, yp + 9.4, 'at pin 8', 1.27)
    text(181, yp + 9.4, 'at pin 5', 1.27)
    # ESD path to the head
    ye = 154.94
    place('D3', 'TVS_2', 45.72, ye, p_sg, 43, ye - 3.2, 48.5, ye - 3.2, foot=fpn('D3'))
    place('H1', 'Contact_pin', 76.2, ye, p_h, 78.5, ye - 1.2, 78.5, ye + 1.4, foot=fpn('H1'))
    wire((30.48, ye + 2.54), (30.48, ye), where['D3', '1'])
    ground(30.48, ye + 2.54)
    wire(where['D3', '2'], where['H1', '1'])
    label('HEAD', 58.42, ye)
    # Frames and notes
    box(14, 142, 212, 24, 'E   ESD path to the metal head')
    text(98, 146.5, 'D3 blocks up to 200 V: the head stays insulated from GND, also with an ungrounded USB adapter.\\nA discharge into the unmated plug then reaches the head and the machine through\\nD3 and the dowel pin, and not through the 0.1 mm glue under the board.', 1.27)
    box(14, 26, 46, 112, 'A   M8 cable')
    box(63, 26, 163, 46.5, 'B   Supply filter')
    box(63, 75, 82, 63, 'C   ESD clamps and 33R series resistors')
    box(148, 75, 78, 63, 'D   Vibration sensor, 4-wire SPI')
    text(16, 33, 'Solder by NUMBER. The colours\\ndiffer from the carrier leads.', 1.27)
    text(65, 126, 'D1 passes straight through: pins 10, 9, 7 and 6 have no\\ninternal connection, the copper joins them to 1, 2, 4 and 5.', 1.27)
    text(150, 130, 'INT1, INT2 and pins 10, 11 stay open and are soldered. Pins 2 and 3\\nto GND (DS12569 Rev 8, pages 3 and 4).', 1.27)
    text(232, 28, 'Carrier Rev A, P4', 2.0)
    text(232, 34, 'No   Signal   Cable    Carrier lead', 1.5)
    for k, i in enumerate(range(1, 7)):
        s, col, _, net, carrier = P.CONTACTS[i]
        for dx, t in ((0, str(i)), (6.5, s), (18.5, col), (30.5, carrier)):
            text(232 + dx, 39 + 5 * k, t, 1.5)
        for dx, c in ((16.9, col), (28.9, carrier)):     # wire colours
            fill = ' '.join(str(round(255 * v)) for v in P.WIRE_RGB[c])
            items.append(f'(circle (center {232 + dx} {39.95 + 5 * k}) (radius 0.85) (stroke (width 0.12) (type default) (color 60 70 80 1)) (fill (type color) (color {fill} 1)) (uuid "{nid("c")}"))')
    for k, t in enumerate(('R1 with C1 to C3 damps the cable:', 'no overshoot when it is plugged in live.', '',
                           'RN1 terminates MISO at its source.', '82R on the carrier terminate SCK, MOSI', 'and CS at theirs.', '',
                           'The cable shield ends in the head without', 'contact. Ground it at the carrier: Rev A', 'needs a wire from the M8 flange to TP5.', '',
                           'The metal head meets GND only through D3,', 'and only during an ESD pulse.')):
        if t:
            text(232, 78 + 4.6 * k, t, 1.27)
    title = (f'(title_block (title "Sensor node  /  EXTERNAL SENSOR HEAD") (date "2026-12-22") (rev "A DRAFT") '
             f'(comment 1 "Engineering draft - no fabrication release"))')
    (OUT / 'V1.kicad_sym').write_text('(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor")\n' +
                                      '\n'.join(lib.values()).replace('"V1:', '"') + ')\n', encoding='utf8', newline='\n')
    (OUT / (NAME + '.kicad_sch')).write_text(
        f'(kicad_sch (version 20231120) (generator "eeschema") (uuid "{ROOT}") (paper "A4") {title}\n(lib_symbols ' + '\n'.join(lib.values()) +
        ')\n' + '\n'.join(items + symbols) + '\n(sheet_instances (path "/" (page "1"))))\n', encoding='utf8', newline='\n')


# ==================================================================================== board ====
SIGNAL, POWER = .2, .25
D1L, D1R = -4.9 - .4175, -4.9 + .4175
TRACKS = [  # net, width, points
    ('CS', SIGNAL, [(-4.53, -3.6), (-3.9, -3.6), (-3.9, -1.75), (-4.3, -1.35), (-5.1, -1.35), (D1L, -1.13), (D1L, -1), (D1R, -1), (-3.86, -1), (-3.61, -.75), (-3.35, -.75)]),
    ('SCK', SIGNAL, [(-5.3, -2.2), (-5.9, -1.6), (-5.9, -.75), (-5.65, -.5), (D1L, -.5), (D1R, -.5), (-3.865, -.5), (-3.615, -.25), (-3.35, -.25)]),
    ('MOSI', SIGNAL, [(-5.3, 2.2), (-5.9, 1.6), (-5.9, .75), (-5.65, .5), (D1L, .5), (D1R, .5), (-3.865, .5), (-3.615, .25), (-3.35, .25)]),
    ('MISO', SIGNAL, [(-4.53, 3.6), (-3.9, 3.6), (-3.9, 1.75), (-4.3, 1.35), (-5.1, 1.35), (D1L, 1.13), (D1L, 1), (D1R, 1), (-3.86, 1), (-3.61, .75), (-3.35, .75)]),
    ('CS_U', SIGNAL, [(-2.35, -.75), (-1.75, -.75), (-1.5, -.5), (-.9125, -.5)]),
    ('SPC', SIGNAL, [(-2.35, -.25), (-1.75, -.25), (-1.5, 0), (-.9125, 0)]),
    ('SDI', SIGNAL, [(-2.35, .25), (-1.75, .25), (-1.5, .5), (-.9125, .5)]),
    ('SDO', SIGNAL, [(-2.35, .75), (-2.15, .75), (-1.9, 1), (-1.9, 1.35), (-1.55, 1.7), (-.95, 1.7), (-.75, 1.5), (-.75, 1.1625)]),
    ('GND', .5, [(-6.2, 0), (D1L, 0)]),
    ('GND', .3, [(D1L, 0), (-4.035, 0)]),
    ('GND', .5, [(3.54, 3.81), (2.75, 2.45)]),
    ('GND', .5, [(3.54, 3.81), (3.5, 2.1)]),
    ('HEAD', .8, [(1.0, 5.1), P.PINS['H1']]),
    ('GND', SIGNAL, [(-.25, 1.1625), (-.25, 1.9), (0, 2.15), (0, 2.6)]),
    ('GND', SIGNAL, [(.25, 1.1625), (.25, 1.9), (0, 2.15)]),
    ('GND', SIGNAL, [(.9125, 0), (2.35, 0), (2.35, -.85)]),
    ('GND', SIGNAL, [(.9125, -.5), (1.5, -.5), (1.7, -.3), (1.7, 0)]),
    ('GND', POWER, [(1.4, -2.6), (2.15, -2.4)]),
    ('GND', POWER, [(4.175, -3.45), (3.85, -2.55)]),
    ('GND', .3, [(-.05, -3.62), (-.4, -2.95)]),
    ('GND', .4, [(-3.2, 5.1), (-3.2, 4.2)]),
    ('GND', .4, [(-2.35, 5.1), (-2.35, 4.2)]),
    ('3V3', .4, [(-2.8, -5.1), (1.125, -5.1)]),
    ('VS', POWER, [(2.775, -4.9), (2.625, -4.75), (2.625, -3.45)]),
    ('VS', POWER, [(2.625, -3.45), (2.475, -3.3), (.8, -3.3), (.4, -2.9), (.4, -2.6), (.4, -2.1), (.75, -1.75), (.75, -1.1625)]),
    ('VS', POWER, [(.75, -1.75), (2.95, -1.75), (3.15, -1.55), (3.15, .8), (2.95, 1), (2.35, 1), (1.9, 1), (1.4, .5), (.9125, .5)]),
]
VIAS = [(-6.2, 0), (0, 2.6), (2.35, -.85), (2.15, -2.4), (3.85, -2.55), (2.75, 2.45), (3.5, 2.1), (-.4, -2.95), (-3.2, 4.2), (-2.35, 4.2)]
VIA_D, VIA_H = .6, .3
SMALL_VIAS = [(-4.035, 0, .45, .2)]      # between pad 8 of D1 and RN1 only a 0.2 mm drill keeps the clearance
SILK = [(*xy, t) for t, xy in (('6', (-1.55, -5.1)), ('2', (-3.3, -3.6)), ('3', (-4.15, -2.2)), ('1', (-4.15, 2.42)), ('5', (-3.35, 3.6)), ('4', (-4.05, 4.84)))]
SILK += [(4.75, -1.12 + .98 * k, ' '.join(f'{i}{P.CONTACTS[i][2]}' for i in (k + 1, k + 4))) for k in range(3)]
SILK += [(1.35, -3.8, 'R1'), (-1.3, -3.85, 'D2'), (4.0, -4.62, 'C3'), (-1.2, -2.75, 'C1'), (-3.05, 1.48, 'RN1'), (4.75, 1.95, 'REV A')]
AXIS = (-.3, 4.05)     # sensor X points up (-y in KiCad), Y to the left, Z out of the board


def rot(dx, dy, a):
    return {0: (dx, dy), 90: (dy, -dx), 180: (-dx, -dy), 270: (-dy, dx)}[a]


def board():
    c = lambda x, y: f'{OX + x:.5f} {OY + y:.5f}'  # noqa: E731
    code = {n: i + 1 for i, n in enumerate(NETS)}
    seg = [f'(net {i} "{netname(n)}")' for n, i in code.items()]
    line = lambda a, b, w, l: seg.append(f'(gr_line (start {c(*a)}) (end {c(*b)}) (stroke (width {w}) (type default)) (layer "{l}"))')  # noqa: E731
    seg.append(f'(gr_circle (center {c(0, 0)}) (end {c(P.PCB_D / 2, 0)}) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))')
    for ref, (val, f, x, y, ang, nets, pins, _, _, _) in PARTS.items():
        w, h, pads = fp[f]
        hand = f == 'WirePads6'

        def rects(layer, grow):
            if hand:
                return ''.join(f'(fp_rect (start {px - pw / 2 - grow:.5f} {py - ph / 2 - grow:.5f}) (end {px + pw / 2 + grow:.5f} {py + ph / 2 + grow:.5f}) '
                               f'(stroke (width 0.05) (type default)) (fill none) (layer "{layer}"))' for px, py, pw, ph in pads)
            return (f'(fp_rect (start {-w / 2:.5f} {-h / 2:.5f}) (end {w / 2:.5f} {h / 2:.5f}) (stroke (width 0.05) (type default)) (fill none) (layer "{layer}"))')
        graphics = rects('F.CrtYd', .15)
        if not hand:
            graphics += f'(fp_rect (start {-w / 2 + .2:.5f} {-h / 2 + .2:.5f}) (end {w / 2 - .2:.5f} {h / 2 - .2:.5f}) (stroke (width 0.1) (type default)) (fill none) (layer "F.Fab"))'
        px, py = pads[0][:2]
        if f in ('LGA14', 'USON10_DQA', 'SOD523_DYA'):
            graphics += f'(fp_circle (center {px:.5f} {py:.5f}) (end {px + .15:.5f} {py:.5f}) (stroke (width 0.05) (type default)) (fill solid) (layer "F.Fab"))'
        model = f'(model "${{KICAD8_3DMODEL_DIR}}/{MODEL[f]}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))' if f in MODEL else ''
        attr = '(attr smd exclude_from_pos_files)' if hand else '(attr through_hole exclude_from_pos_files)' if f == 'PinContact' else '(attr smd)'
        # Solder mask web 0.10 mm between the LGA lands: opening 0.025 mm larger per side.
        margin = '(solder_mask_margin 0.025)' if f in ('LGA14', 'USON10_DQA', 'RArray4x0402') else ''

        def props(r, v, a):
            return (f'(property "Reference" "{r}" (at 0 0 {a}) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08)))) '
                    f'(property "Value" "{v}" (at 0 {h / 2 + 1} {a}) (layer "F.Fab") (hide yes) (effects (font (size 0.5 0.5) (thickness 0.08)))) ')
        fields = ''.join(f'(property "{k}" "{v}" (at 0 0 {ang}) (layer "F.Fab") (hide yes) (effects (font (size 0.5 0.5) (thickness 0.08)))) '
                         for k, v in zip(('Manufacturer', 'MPN', 'Purpose'), PARTS[ref][7:]))
        mod = f'(footprint "V1:{f}" (layer "F.Cu") (uuid "{uid("pcb" + ref)}") (at {c(x, y)} {ang}) ' + props(ref, val, ang) + fields + \
            f'(path "/{uid(ref)}") (sheetname "/") (sheetfile "{NAME}.kicad_sch") {margin} {attr} ' + graphics
        libt = f'(footprint "{f}" (version 20240108) (generator "pcbnew") (layer "F.Cu") ' + props('REF**', f, 0) + f'{margin} {attr} ' + graphics
        for i, (dx, dy, pw, ph) in enumerate(pads):
            n = nets[i]
            if n == '-':
                nn = f'unconnected-({ref}-{pins[i]}-Pad{i + 1})'
                code[nn] = len(code) + 1
                seg.insert(0, f'(net {code[nn]} "{nn}")')
                net = f'(net {code[nn]} "{nn}")'
            else:
                net = f'(net {code[n]} "{netname(n)}")'
            layers = '"F.Cu" "F.Mask"' if hand else '"F.Cu" "F.Paste" "F.Mask"'
            if f == 'PinContact':
                one = lambda nt: f'(pad "1" thru_hole circle (at 0 0) (size {pw} {ph}) (drill {P.PIN_HOLE}) (layers "*.Cu" "*.Mask") {nt})'  # noqa: E731,B023
                mod += one(net)
                libt += one('')
                continue
            shape = 'roundrect' if not hand else 'rect'
            rr = '(roundrect_rratio 0.15) ' if shape == 'roundrect' else ''
            # TN0018 section 3.3: stencil opening 70 to 90 % of the land.
            paste = '(solder_paste_margin_ratio -0.05) ' if f == 'LGA14' else ''
            one = lambda a, nt: f'(pad "{i + 1}" smd {shape} (at {dx:.5f} {dy:.5f} {a}) (size {pw:.5f} {ph:.5f}) (layers {layers}) {rr}{nt} {paste})'  # noqa: E731,B023
            mod += one(ang, net)
            libt += one(0, '')
        seg.append(mod + model + ')')
        (OUT / 'V1.pretty' / (f + '.kicad_mod')).write_text(libt + model + ')\n', encoding='utf8', newline='\n')
    # Second pin hole, not plated: a slot that points at H1, so that the board drops over both pins. No symbol
    (x1, y1), (x2, y2) = P.PINS['H1'], P.PINS['H2']
    turn = round(math.degrees(math.atan2(y1 - y2, x2 - x1)), 2)
    hole = lambda a: f'(pad "" np_thru_hole oval (at 0 0 {a}) (size {P.PIN_SLOT} {P.PIN_HOLE}) (drill oval {P.PIN_SLOT} {P.PIN_HOLE}) (layers "*.Cu" "*.Mask"))'  # noqa: E731
    attr = '(attr board_only exclude_from_pos_files exclude_from_bom)'
    texts = lambda ref: (f'(property "Reference" "{ref}" (at 0 0 0) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08)))) '  # noqa: E731
                         '(property "Value" "PIN 1x4" (at 0 1.5 0) (layer "F.Fab") (hide yes) (effects (font (size 0.5 0.5) (thickness 0.08)))) ')
    seg.append(f'(footprint "V1:PinHole" (layer "F.Cu") (uuid "{uid("pcbH2")}") (at {c(*P.PINS["H2"])} {turn}) {texts("H2")}{attr} {hole(turn)})')
    (OUT / 'V1.pretty/PinHole.kicad_mod').write_text(f'(footprint "PinHole" (version 20240108) (generator "pcbnew") (layer "F.Cu") {texts("REF**")}{attr} {hole(0)})\n', encoding='utf8', newline='\n')
    for n, w, pts in TRACKS:
        for a, b in zip(pts, pts[1:]):
            seg.append(f'(segment (start {c(*a)}) (end {c(*b)}) (width {w}) (layer "F.Cu") (net {code[n]}))')
    for x, y, vd, vh in [(*v, VIA_D, VIA_H) for v in VIAS] + SMALL_VIAS:
        seg.append(f'(via (at {c(x, y)}) (size {vd}) (drill {vh}) (layers "F.Cu" "B.Cu") (net {code["GND"]}))')
    # Notes for the board maker, beside the outline
    for k, t in enumerate(('Fabrication notes', '1. Fill the via 0.45/0.2 beside pad 8 of D1 with resin and cover it (IPC-4761 type VI): it touches a solder pad.',
                           '2. Finished holes H1 (plated) 1.10 and slot H2 (not plated) 1.10 x 1.40, both +-0.08.', '3. Keep the solder mask webs of 0.10 between the sensor lands.',
                           '4. FR4 1.0 thick, ENIG, vias covered with solder mask on both sides.')):
        seg.append(f'(gr_text "{t}" (at {c(-7, 10 + 1.8 * k)} 0) (layer "Cmts.User") (effects (font (size 1 1) (thickness 0.15)) (justify left)))')
    # Silkscreen
    for x, y, t in SILK:
        wide = .56 if ' ' in t else .8
        seg.append(f'(gr_text "{t}" (at {c(x, y)} 0) (layer "F.SilkS") (effects (font (size 0.8 {wide}) (thickness 0.13))))')
    for x, y in ((-1.2, 2.05), (-5.95, -1.2)):
        seg.append(f'(gr_circle (center {c(x, y)}) (end {c(x + .1, y)}) (stroke (width 0.1) (type default)) (fill yes) (layer "F.SilkS"))')
    # Corners of the cap over the sensor
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * P.CAP_X / 2, sy * P.CAP_Y / 2
            line((x - .4 * sx, y), (x, y), .12, 'F.SilkS')
            line((x, y), (x, y - .4 * sy), .12, 'F.SilkS')
    ax, ay = AXIS
    for (dx, dy), t, tx, ty in (((0, -1.5), 'X', -.62, -1.0), ((-1.5, 0), 'Y', -1.85, -.58)):
        tip = (ax + dx, ay + dy)
        line((ax + dx * .17, ay + dy * .17), tip, .15, 'F.SilkS')
        for s in (-1, 1):
            line(tip, (tip[0] - dx * .25 + s * abs(dy) * .17, tip[1] - dy * .25 + s * abs(dx) * .17), .15, 'F.SilkS')
        seg.append(f'(gr_text "{t}" (at {c(ax + tx, ay + ty)} 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.13))))')
    seg.append(f'(gr_circle (center {c(ax, ay)}) (end {c(ax + .25, ay)}) (stroke (width 0.12) (type default)) (fill none) (layer "F.SilkS"))')
    seg.append(f'(gr_circle (center {c(ax, ay)}) (end {c(ax + .05, ay)}) (stroke (width 0.05) (type default)) (fill yes) (layer "F.SilkS"))')
    seg.append(f'(gr_text "Z" (at {c(ax + .68, ay - .5)} 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.13))))')

    def zone(name, layer, pts, rules, net=0):
        body = ' '.join(f'(xy {c(*p)})' for p in pts)
        if rules:
            allow = ' '.join(f'({k} {"not_allowed" if k in rules else "allowed"})' for k in ('tracks', 'vias', 'pads', 'copperpour', 'footprints'))
            seg.append(f'(zone (net 0) (net_name "") (layer "{layer}") (name "{name}") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.2) '
                       f'(keepout {allow}) (fill (thermal_gap 0.3) (thermal_bridge_width 0.3)) (polygon (pts {body})))')
        else:
            seg.append(f'(zone (net {net}) (net_name "GND") (layer "{layer}") (name "{name}") (hatch edge 0.5) (connect_pads yes (clearance 0.2)) (min_thickness 0.2) '
                       f'(fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) (polygon (pts {body})))')
    zone('GND plane', 'B.Cu', [(6.5 * math.cos(k * math.pi / 36), 6.5 * math.sin(k * math.pi / 36)) for k in range(72)], None, code['GND'])
    # 0.5 mm between GND and everything at the potential of the head
    for (x, y), rk in ((P.PINS['H1'], 1.25), (P.PINS['H2'], P.PIN_SLOT / 2 + .5)):
        zone('Distance to the head', 'B.Cu', [(x + rk * math.cos(k * math.pi / 18), y + rk * math.sin(k * math.pi / 18)) for k in range(36)], ('copperpour',))
    # TN0018 sections 3.2 and 3.9: nothing on the top layer under the sensor.
    zone('No copper under the sensor', 'F.Cu', [(-.6, -.84), (.6, -.84), (.6, .84), (-.6, .84)], ('tracks', 'vias', 'copperpour'))
    zone('No vias under the sensor', 'F.Cu', [(-1.3, -1.55), (1.3, -1.55), (1.3, 1.55), (-1.3, 1.55)], ('vias', 'copperpour'))
    core = P.PCB_T - .09
    lay = lambda n, t, e='': f'(layer "{n}" (type "{t}"){e})'  # noqa: E731
    stack = '(stackup ' + ' '.join([
        lay('F.SilkS', 'Top Silk Screen', ' (color "White")'), lay('F.Paste', 'Top Solder Paste'), lay('F.Mask', 'Top Solder Mask', ' (color "Green") (thickness 0.01)'),
        lay('F.Cu', 'copper', ' (thickness 0.035)'),
        f'(layer "dielectric 1" (type "core") (color "FR4 natural") (thickness {core:.3f}) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))',
        lay('B.Cu', 'copper', ' (thickness 0.035)'), lay('B.Mask', 'Bottom Solder Mask', ' (color "Green") (thickness 0.01)'), lay('B.Paste', 'Bottom Solder Paste'),
        lay('B.SilkS', 'Bottom Silk Screen', ' (color "White")'), '(copper_finish "ENIG") (dielectric_constraints no))'])
    pre = f'''(kicad_pcb (version 20240108) (generator "pcbnew") (general (thickness {P.PCB_T})) (paper "A4")
 (title_block (title "External sensor head") (date "2026-12-22") (rev "A DRAFT") (comment 1 "Engineering draft - no fabrication release"))
 (layers (0 "F.Cu" signal) (31 "B.Cu" power) (32 "B.Adhes" user) (33 "F.Adhes" user) (34 "B.Paste" user) (35 "F.Paste" user)
 (36 "B.SilkS" user) (37 "F.SilkS" user) (38 "B.Mask" user) (39 "F.Mask" user) (40 "Dwgs.User" user) (41 "Cmts.User" user)
 (42 "Eco1.User" user) (43 "Eco2.User" user) (44 "Edge.Cuts" user) (45 "Margin" user) (46 "B.CrtYd" user) (47 "F.CrtYd" user)
 (48 "B.Fab" user) (49 "F.Fab" user))
 (setup {stack} (pad_to_mask_clearance 0.05) (aux_axis_origin {OX} {OY}) (grid_origin {OX} {OY}))'''
    file = OUT / (NAME + '.kicad_pcb')
    file.write_text(pre + '\n' + '\n'.join(seg) + ')\n', encoding='utf8', newline='\n')
    b = pcbnew.LoadBoard(str(file))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(str(file), b)
    print('pads', len(b.GetPads()), 'tracks and vias', len(b.GetTracks()))


def project():
    for kind, target in (('fp', 'V1.pretty'), ('sym', 'V1.kicad_sym')):
        (OUT / f'{kind}-lib-table').write_text(f'({kind}_lib_table (version 7) (lib (name "V1")(type "KiCad")(uri "${{KIPRJMOD}}/{target}")(options "")(descr "Sensor head")))\n',
                                               encoding='utf8', newline='\n')
    pr = json.loads((gen.K / 'template/kicad.kicad_pro').read_text())
    pr['meta']['filename'] = NAME + '.kicad_pro'
    # JLCPCB two-layer limits with reserve: 0.10/0.10 mm track and gap, 0.3 mm drill, 0.15 mm ring, 0.2 mm to the routed edge.
    pr['board']['design_settings'].update(meta={'version': 2}, rules=dict(
        min_clearance=.127, min_copper_edge_clearance=.3, min_hole_clearance=.2, min_hole_to_hole=.5, min_track_width=.15, min_via_annular_width=.12,
        min_via_diameter=.45, min_through_hole_diameter=.2, solder_mask_to_copper_clearance=.03, min_silk_clearance=0, min_text_height=.8, min_text_thickness=.12))
    pr['net_settings'] = dict(classes=[dict(name='Default', clearance=.145, track_width=.2, via_diameter=.6, via_drill=.3)], meta=dict(version=3))
    pr['sheets'] = [[ROOT, NAME]]
    (OUT / (NAME + '.kicad_pro')).write_text(json.dumps(pr, indent=2) + '\n', encoding='utf8', newline='\n')
    with open(OUT / 'bom.csv', 'w', encoding='utf-8', newline='') as f:
        out = csv.writer(f, lineterminator='\n')
        out.writerow('Reference,Value,Manufacturer,Part number,Footprint,Assembly,X mm,Y mm,Angle deg,Purpose'.split(','))
        for ref, (v, foot, x, y, a, _, _, man, mpn, why) in PARTS.items():
            out.writerow([ref, v, man, mpn, foot, 'Hand solder' if ref == 'J1' else 'Press into the head' if ref == 'H1' else 'Fit', x, y, a, why])


if __name__ == '__main__':
    (OUT / 'V1.pretty').mkdir(parents=True, exist_ok=True)
    project()
    schematic()
    board()
