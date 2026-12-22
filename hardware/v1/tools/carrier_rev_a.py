"""Carrier Rev A placement and circuit for hardware/v1/tools/gen.py."""

# Board frame from the mechanical study. Arc entries are (mid x, mid y, end x, end y).
EDGE = [(7, 0), (48.28, 0), (48.28, 1.5), (49.66246, 4.83754, 53, 6.22),
        (54.060660, 6.659340, 54.5, 7.72), (54.5, 21.78),
        (54.060660, 22.840660, 53, 23.28), (49.66246, 24.66246, 48.28, 28),
        (48.28, 29.5), (46.4, 29.5), (46.4, 28.9), (8, 28.9), (8, 29.5), (7, 29.5), (7, 0)]

# Two middle locations from the case drilling sketch, on the y=0 wall.
CABLE_ENTRIES = {'P2': (21.40, 6.20), 'P1': (33.10, 6.20)}
CABLE_BORE = 4.9

# Coax slot (centre x, centre y, length along x, width): the antenna lies on the case floor and its plug passes
# here from below, cable last. The plug is 3.0 x 1.93 mm (Hirose U.FL catalogue, page 9, U.FL-LP-068HF).
SLOT = (16.7, 21.95, 4.6, 2.6)

BOTTOM = {'R1', 'U4', 'U5', 'U6', 'U7', 'U9', 'D4', 'D5', 'D6', 'D7', 'D8', 'D9',
          'R16', 'R17', 'R18', 'R19', 'R20', 'R21', 'R22', 'R23', 'R24', 'R25', 'R26',
          'R27', 'R28', 'C10', 'C11', 'C12', 'C13', 'C14', 'C15', 'C16'}


def footprints(fp, rows, two):
    fp['XIAO_S3'] = (*fp['XIAO'][:2], fp['XIAO'][2] + [
        # Seeed ESP32-S3 Standard v1.5 bottom view. Rotate/mirror into the carrier frame.
        (3.495, 1.27, 1.14, 1.14), (8.575, 1.27, 1.14, 1.14),
        (8.575, -1.27, 1.14, 1.14)])
    # Trim only the outer toes beside the two screw-column cutouts.
    for i, sign in ((1, -1), (12, 1)):
        x, y, w, h = fp['XIAO_S3'][2][i]
        fp['XIAO_S3'][2][i] = (x, y - sign*.12, w, h-.24)
    for n in (5, 6):
        fp[f'PicoBlade{n}'] = (11.6 + (n-5)*1.25, 5.6,
            [((i-(n-1)/2)*1.25, -1.25, .8, 1.3) for i in range(n)] +
            [(s*(5.05 + (n-5)*.625), 1.5, 2.1, 3) for s in (-1, 1)])
    # Six plated holes for the AWG26 leads of the M8 socket (7 x 0.16 mm strands, insulation 1.3 mm).
    fp['Leads6'] = (11.8, 1.9, [((i-2.5)*2.0, 0, 1.5, 1.5, .8) for i in range(6)])
    fp['R0402'] = (1.85, 1.0, two(.48, .56, .62))
    fp['C0402'] = (1.9, 1.05, two(.50, .58, .62))
    fp['R1206'] = (4.6, 2.25, two(1.40, 1.40, 1.65))
    fp['C1206'] = (4.65, 2.3, two(1.40, 1.45, 1.75))
    fp['L2520'] = (3.35, 2.65, two(.98, .95, 1.95))
    fp['SOD123F'] = (4.15, 2.0, two(1.55, .95, 1.25))
    fp['SC70_5'] = (3, 2.5, [(-.95, -.65, .65, .40), (-.95, 0, .65, .4),
        (-.95, .65, .65, .4), (.95, .65, .65, .4), (.95, -.65, .65, .4)])
    fp['WSON10_DSK'] = (3.7, 3.05, rows(5, 1.2125, .5, .825, .25) + [(0, 0, 1.2, 2)])
    fp['QFN16_RGT'] = (4.25, 4.25,
        [(-1.4625, j*.5, .825, .25) for j in (-1.5,-.5,.5,1.5)] +
        [(j*.5, 1.4625, .25, .825) for j in (-1.5,-.5,.5,1.5)] +
        [(1.4625, j*.5, .825, .25) for j in (1.5,.5,-.5,-1.5)] +
        [(j*.5, -1.4625, .25, .825) for j in (1.5,.5,-.5,-1.5)] + [(0,0,1.68,1.68)])
    fp['USON10_DQA'] = (1.9, 3.05, rows(5, .385, .5, .55, .3))
    fp['TSSOP28'] = (7.0, 10.1, rows(14, 2.8625, .65, 1.475, .4))
    # Manufacturer drawing and C50396672 land pattern, 7 mm row spacing.
    fp['SD_NAND'] = (8.6, 6.7, [
        (-3.49, -2.215, .85, .75), (-3.49, -.945, .85, .75),
        (-3.49, .325, .85, .75), (-3.49, 1.595, .85, .75),
        (3.49, 1.595, .85, .75), (3.49, .325, .85, .75),
        (3.49, -.945, .85, .75), (3.49, -2.215, .85, .75),
        (-.047, 2.215, .75, .85)])


def design(g):
    add, r, c, tp = g.add, g.r, g.c, g.tp
    groups = {}
    def section(name):
        groups[name] = len(g.parts)

    section('Host and service')
    add('U1', 'XIAO ESP32S3 Standard', 'XIAO_S3', 44.212, 14.75,
        'RPM_A RPM_B VBAT_ADC HEAD_CS SDA SCL TX RX SCK MISO MOSI V3 GND VBUS ADC_SCLK ADC_DOUT SD_CS',
        'D0_IO1 D1_IO2 D2_IO3 D3_IO4 D4_IO5 D5_IO6 D6_TX D7_RX D8_IO7 D9_IO8 D10_IO9 3V3 GND 5V TP5_IO39 TP4_IO40 TP3_IO41')
    add('P5', 'UART 3V3', 'UART_3', 23.0, 10.6, 'TX RX GND', 'TX RX GND')
    for i, x, y, net in [(1, 23.8, 13.1, 'GND'), (2, 21.8, 13.1, 'V3'),
                        (3, 42.0, 4.4, 'VBUS'), (4, 20.2, 6.25, 'BAT_PROT')]:
        tp(i, x, y, net)

    section('Battery and 3.3 V')
    add('P2', '53398-0571 BAT', 'PicoBlade5', 20.47, 2.18,
        '- BAT_IN - GND - - -', 'NC1 BAT NC3 GND NC5 TAB_L TAB_R')
    add('D1', 'PMEG1020EH', 'SOD123F', 24.15, 6.4, 'BAT_RECT BAT_IN', 'K A')
    add('F1', '1206L110TH or 0R', 'R1206', 29.1, 6.45, 'BAT_RECT BAT_PROT')
    # Open R1 for USB bench bring-up. Install only after the standalone battery test.
    r(1, '0R BAT MODE', 49.0, 20.5, 'VBUCK', 'V3', 90, True, 'R0805')
    add('U3', 'TPS63031DSKR', 'WSON10_DSK', 42.0, 26.65,
        'VBUCK SW2 GND SW1 BAT_PROT BAT_PROT GND VINA GND VBUCK GND',
        'VOUT L2 PGND L1 VIN EN PS_SYNC VINA GND FB EP', 180)
    add('L1', '1.5uH XFL2520-152', 'L2520', 45.4, 26.0, 'SW2 SW1', angle=90)
    add('C1', '100u 6.3V X5R', 'C1206', 24.3, 8.8, 'BAT_PROT GND')
    c(2, '10u', 42.5, 24.72, 'BAT_PROT')
    c(3, '10u', 39.05, 26.7, 'VBUCK', ang=90)
    c(4, '10u', 36.0, 26.7, 'VBUCK', ang=90)
    r(2, '100R', 40.1, 24.2, 'BAT_PROT', 'VINA', 90, foot='R0402')
    add('C5', '100n', 'C0402', 39.55, 24.3, 'VINA GND', angle=90)
    r(3, '1M 0.1%', 37.2, 4.55, 'BAT_PROT', 'VBAT_ADC', foot='R0402')
    r(4, '1M 0.1%', 39.3, 4.55, 'VBAT_ADC', 'GND', foot='R0402')
    add('C6', '100n', 'C0402', 37.4, 2.85, 'VBAT_ADC GND')

    section('I2C and supplies')
    add('U2', 'TCA6408ARGTR', 'QFN16_RGT', 29.5, 14.8,
        'IOX_RST - EN_E EN_SD EN_HEAD GND ADC_A0 ADC_A1 ADC_PD EXC_EN - SCL SDA V3 V3 GND GND',
        'RESET P0 P1 P2 P3 GND P4 P5 P6 P7 INT SCL SDA VCCP VCCI ADDR EP')
    for i, x, y, net in [(5, 26.25, 12.65, 'IOX_RST'), (6, 29, 11.6, 'SDA'), (7, 31.3, 11.6, 'SCL')]:
        r(i, '4k7' if i > 5 else '10k', x, y, 'V3', net, foot='R0402')
    c(7, '100n', 26.0, 14.3, 'V3')
    for i, x, y, net in [(8, 24.0, 16.75, 'EN_HEAD'), (9, 26.0, 16.6, 'EN_SD'),
                         (10, 25.7, 18.1, 'EN_E'),
                         (12, 31.3, 17.45, 'EXC_EN'), (13, 28.3, 17.45, 'ADC_PD')]:
        r(i, '100k', x, y, net, 'GND', foot='R0402', dnp=i >= 12)
    def switch(ref, x, y, vin, en, vo, angle=0, dnp=False):
        add(ref, 'TPS22919DCKR', 'SC70_6', x, y, f'{vin} GND {en} - {vo} {vo}',
            'VIN GND ON NC QOD VOUT', angle, dnp)

    section('M8 sensor port / SPI option')
    add('P4', 'M8 LEADS 6x AWG26 SOLDER', 'Leads6', 14.9, 14.45,
        'SENSOR_1 SENSOR_2 SENSOR_3 GND SENSOR_5 SENSOR_6',
        'MOSI_OR_SIGP CS_OR_SIGN SCK GND MISO SUPPLY', 90)
    switch('U8', 17.3, 21.2, 'V3', 'EN_HEAD', 'HEAD_3V3')
    c(8, '1u', 13.55, 21.2, 'HEAD_3V3')
    c(9, '100n', 20.5, 21.2, 'V3')
    add('D2', 'TPD4E05U06DQAR', 'USON10_DQA', 11.0, 20.35,
        'SENSOR_1 SENSOR_2 GND SENSOR_3 SENSOR_5 - - GND - -',
        'IO1 IO2 GND1 IO3 IO4 NC6 NC7 GND2 NC9 NC10')
    for i, x, y, a, b in [(14, 9.0, 20.0, 'MISO', 'SENSOR_5'), (15, 9.0, 11.3, 'HEAD_CS', 'SENSOR_2'),
        (29, 33.8, 25.65, 'SCK', 'SENSOR_3'), (30, 35.8, 25.0, 'MOSI', 'SENSOR_1')]:
        r(i, '82R' if i != 14 else '0R HEAD SOURCE 33R', x, y, a, b, 90, foot='R0402')
    r(31, '10k', 10.3, 18.55, 'HEAD_3V3', 'SENSOR_2', foot='R0402')
    r(36, '0R SPI supply', 21.3, 19.55, 'HEAD_3V3', 'SENSOR_6', foot='R0402')
    tp(5, 8.0, 22.2, 'GND')  # Optional short bond from the M8 flange/nut.

    section('Speed A and B')
    add('P1', '53398-0571 SPEED', 'PicoBlade5', 13.25, 10.0,
        'ENC_3V3 GND PULSE_A PULSE_B - - -', 'VENC GND A B AUX TAB_L TAB_R')
    switch('U4', 15.0, 4.5, 'V3', 'EN_E', 'ENC_3V3')
    for i, x in enumerate((10.4, 17.35)):
        a = 'AB'[i]
        add(f'U{5+i}', '74LVC1G17GW', 'SC70_5', x, 12.7,
            f'- IN_{a} GND RPM_{a} V3', 'NC A GND Y VCC')
        add(f'D{4+i}', 'TSD36DYFR', 'SOD323', x, 8.0, f'PULSE_{a} GND', 'K A')
        add(f'D{6+i}', 'BZX384-C5V1', 'SOD323', x, 17.0, f'IN_{a} GND', 'K A')
        add(f'D{8+i}', '1N4148WS OC only', 'SOD323', x, 19.1, f'PULSE_{a} PU_{a}', 'K A', dnp=True)
        r(16+i, '22k 1%', x, 10.2, f'PULSE_{a}', f'IN_{a}')
        r(18+i, '33k 1%', x, 15.1, f'IN_{a}', 'GND')
        r(20+i, '2k2 OC only', x+3.1, 19.15, 'OC_5V', f'PU_{a}', dnp=True, foot='R0402')
        add(f'C{10+i}', '100p C0G', 'C0402', x+2.35, 15.2, f'IN_{a} GND')
        add(f'C{12+i}', '100n', 'C0402', x+2.55, 12.7, 'V3 GND', angle=90)
    r(22, '0R USB 5V OC only', 21.4, 17.75, 'VBUS', 'OC_5V', 90, True, 'R0402')
    c(14, '1u', 14.0, 6.65, 'ENC_3V3')

    section('SD NAND shared SPI')
    add('U7', 'CSNP4GCR01-DPW', 'SD_NAND', 25.0, 22.0,
        '- SD_CS SD_SCK GND SD_DI SD_DO - SD_3V3 -', 'DAT2 CS CLK VSS DI DO DAT1 VCC MP', 90)
    switch('U9', 26.5, 12.55, 'V3', 'EN_SD', 'SD_3V3')
    c(15, '1u', 25.5, 16.0, 'SD_3V3')
    c(16, '100n', 25.0, 26.45, 'SD_3V3')
    for i, x, y, a, b, v in [(23, 29.6, 20.7, 'SCK', 'SD_SCK', '33R'),
        (24, 21.0, 22.1, 'MOSI', 'SD_DI', '33R'), (25, 21.0, 24.1, 'SD_DO', 'MISO', '33R'),
        (26, 29.65, 22.65, 'SD_3V3', 'SD_CS', '10k'), (27, 21.1, 20.25, 'SD_3V3', 'SD_DI', '47k'),
        (28, 21.05, 26.15, 'SD_3V3', 'SD_DO', '47k')]:
        r(i, v, x, y, a, b, 90, foot='R0402')

    section('M8 sensor port / DMS option')
    add('U12', 'ADS1234IPW', 'TSSOP28', 30.0, 22.45,
        'V3 GND GND - GND GND ADC_A1 ADC_A0 CAP_P CAP_N AINP AINN - - - - - - REFN REFP GND AVDD V3 V3 GND ADC_PD ADC_SCLK ADC_DOUT',
        'DVDD DGND CLKIN XTAL2 DGND2 DGND3 A1 A0 CAP1 CAP2 AINP1 AINN1 AINP3 AINN3 AINN4 AINP4 AINN2 AINP2 REFN REFP AGND AVDD GAIN0 GAIN1 SPEED PDWN SCLK DOUT', dnp=True)
    switch('U13', 17.0, 26.15, 'V3', 'EXC_EN', 'EXC_3V3', dnp=True)
    for i, x, y, a, b, v in [(40, 21.2, 25.6, 'EXC_3V3', 'SENSOR_6', '0R BRIDGE'),
        (41, 22.1, 22.4, 'SENSOR_1', 'AINP', '100R'), (42, 22.1, 23.8, 'SENSOR_2', 'AINN', '100R'),
        (44, 24, 23.0, 'SENSOR_6', 'REFP', '100R'),
        (45, 24, 24.4, 'GND', 'REFN', '100R'), (46, 34.2, 22.9, 'V3', 'AVDD', '600R@100MHz FB')]:
        r(i, v, x, y, a, b, foot='R0402', dnp=True)
    for ref, x, y, a, b, val in [('C21', 24.05, 21.5, 'CAP_P', 'CAP_N', '100n'),
        ('C22', 22.1, 21.0, 'AINP', 'AINN', '10n C0G'), ('C23', 24.15, 25.85, 'REFP', 'REFN', '10n C0G'),
        ('C24', 34.6, 21.5, 'AVDD', 'GND', '100n'), ('C25', 25.4, 26.0, 'V3', 'GND', '100n'),
        ('C26', 17.3, 23.65, 'EXC_3V3', 'GND', '1u')]:
        add(ref, val, 'C0402', x, y, f'{a} {b}', dnp=True)

    section('Mounting')
    for i, y in enumerate((4.75, 24.75), 1):
        add(f'H{i}', 'M2.5', 'Hole', 9.75, y, '-')
    if hasattr(g, 'apply_placement'):
        for ref, (x, y, angle) in PLACEMENT.items():
            value, footprint, _, _, nets, pins, _, dnp = g.parts[ref]
            g.parts[ref] = (value, footprint, x, y, nets, pins, angle, dnp)
    refs = list(g.parts)
    stops = [*list(groups.values())[1:], len(refs)]
    return {name: refs[start:stop] for (name, start), stop in zip(groups.items(), stops)}

# Final placements after checking pad, assembly-courtyard and enclosure clearances.
PLACEMENT = {
    'TP4': (27.05, 3.8, 0),
    'F1': (16.1, 1.7, 0),
    'D1': (20.7, 1.7, 0),
    'R36': (19.2, 14.75, 0),
    'U8': (18.9, 17.0, 0),
    'P2': (20.55, 5.65, 0),
    'C1': (25.3, 1.5, 0),
    'C10': (12.95, 15.2, 0),
    'C11': (19.9, 15.2, 0),
    'C13': (19.9, 12.7, 90),
    'C14': (13.2, 7.45, 90),
    'C22': (23.1, 20.4, 0),
    'C24': (32.2, 28.1, 0),
    'C25': (25.8, 26.0, 90),
    'C6': (39.4, 2.85, 90),
    'C7': (25.8, 14.3, 0),
    'C8': (18.9, 19.3, 0),
    'D2': (9.25, 16.0, 0),
    'D4': (10.4, 8.6, 0),
    'L1': (45.4, 26.4, 90),
    'P1': (30.55, 6.6, 90),
    'P4': (14.9, 14.6, 90),
    'R20': (13.35, 19.1, 90),
    'P5': (23.0, 11.0, 0),
    'R10': (19.4, 11.4, 0),
    'R12': (32.3, 16.25, 90),
    'R13': (25.9, 18.45, 90),
    'R14': (13.4, 23.8, 90),
    'R15': (13.4, 6.7, 90),
    'R21': (19.85, 19.15, 90),
    'R22': (21.0, 17.75, 90),
    'R29': (30.2, 28.05, 0),
    'R3': (40.6, 2.75, 90),
    'R31': (8.5, 20.1, 0),
    'R4': (39.7, 4.35, 0),
    'R41': (22.1, 22.6, 0),
    'R46': (34.2, 28.3, 0),
    'R5': (26.25, 15.65, 0),
    'R6': (26.4, 12.6, 0),
    'R7': (22.5, 17.8, 90),
    'R8': (24.0, 17.35, 0),
    'R9': (24.4, 18.4, 0),
    'TP1': (20.6, 12.9, 0),
    'TP2': (21.8, 14.3, 0),
    'TP3': (42.0, 4.2, 0),
    'TP5': (8.0, 22.2, 0),
    'U7': (35.5, 20.0, 90),
    'U9': (36, 11, 0),
    'C26': (17.3, 24.05, 0),
    'C15': (34.85, 14.4, 180),
    'C16': (38.1, 14.4, 0),
    'R23': (34.8, 25.25, 0),
    'R24': (31.4, 17.4, 90),
    'R25': (31.4, 19.65, 90),
    'R26': (37, 25.25, 0),
    'R27': (31.4, 15.2, 90),
    'R28': (31.4, 21.85, 90),
    'C2': (38.6, 25.35, 180),
    'C5': (39, 26.67, 180),
    'C3': (38.6, 28, 180),
    'R2': (36.45, 25.65, 90),
    'C4': (34.25, 26.15, 90),
    'R30': (36.25, 27.8, 90),
}
