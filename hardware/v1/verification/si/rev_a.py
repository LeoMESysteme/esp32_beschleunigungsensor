"""Rev A SPI with SD branch and an assumed external M8 cable. Run via run.py."""
import json
import sys
if '--rev-a' not in sys.argv:
    raise SystemExit('Use run.py to refresh the Rev A copper extraction first')
import analyse as a

# Host net, XIAO pin, head resistor, port pin, optional SD branch (resistor, net, U7 pin).
BUS = {
    'SCK': ('SCK', '9', 'R29', '3', ('R23', 'SD_SCK', '3')),
    'MOSI': ('MOSI', '11', 'R30', '1', ('R24', 'SD_DI', '5')),
    'CS1': ('HEAD_CS', '4', 'R15', '2', None),
    'MISO': ('MISO', '10', 'R14', '5', ('R25', 'SD_DO', '6')),
}
CABLE = dict(length_mm=300, z0_ohm=100, delay_ps_mm=5, sd_input_pF=5,
             connector_pF=1, esd_pF=.5, head_output_series_ohm=33)


def model(sig, drive='nom', series=82):
    host, pin, resistor, contact, branch = BUS[sig]
    c = a.Circuit()
    cpu = a.build_net(c, 'carrier', host, 'cpu', {})
    sensor = a.build_net(c, 'carrier', 'SENSOR_' + contact, 'port', {})
    c.line('ESP', cpu['U1', pin], a.ASSUME['xiao_internal_mm'], a.ASSUME['xiao_z0'], 6.5)
    c.cap('ESP', a.DS['esp_cin_pF'] * 1e-12)
    c.res(cpu[resistor, '1'], sensor[resistor, '2'], .01 if sig == 'MISO' else series)
    if branch:
        r, net, sd_pin = branch
        sd = a.build_net(c, 'carrier', net, 'sd', {('U7', sd_pin): CABLE['sd_input_pF'] * 1e-12})
        i, j = ('2', '1') if sig == 'MISO' else ('1', '2')
        c.res(cpu[r, i], sd[r, j], 33)
    if sig == 'CS1':
        c.res(sensor['R31', '2'], None, 10000)
    port = sensor['P4', contact]
    c.cap(port, (CABLE['connector_pF'] + CABLE['esd_pF']) * 1e-12)
    c.line(port, 'remote', CABLE['length_mm'], CABLE['z0_ohm'], CABLE['delay_ps_mm'],
           r_per_mm=.0003, sec_mm=3)
    c.cap('remote', (CABLE['connector_pF'] + CABLE['esd_pF']) * 1e-12)
    if sig == 'MISO':
        c.res('remote', 'SDO', CABLE['head_output_series_ohm'])
        c.cap('SDO', 3e-12)
        src, rs, tr = 'SDO', a.ASSUME['iis_rout_ohm'], a.ASSUME['iis_tr_ns']
    else:
        c.cap('remote', a.ASSUME['iis_cin_pF'] * 1e-12)
        src = 'ESP'
        rs = a.ASSUME['esp_rout_drv3_ohm' if drive == 'fast' else 'esp_rout_drv2_ohm']
        tr = a.ASSUME['esp_tr_fast_ns' if drive == 'fast' else 'esp_tr_nom_ns']
    result = a.response(c, src, rs, tr, ['ESP', port, 'remote'],
                        ['ESP32-S3 pin', 'P4', 'Remote line' if sig == 'MISO' else 'IIS3DWB pin'], sig, drive)
    del result['_wave']
    return result


def main():
    paths, sim = [], {}
    for sig, (host, pin, r, contact, branch) in BUS.items():
        def path(net, start, end):
            result = a.describe_path('carrier', net, start, end, f'{start} to {end}')
            if 'error' in result:
                raise ValueError(result)
            paths.append(result)
        path(host, ('U1', pin), (r, '1'))
        path('SENSOR_' + contact, (r, '2'), ('P4', contact))
        if branch:
            sd_r, sd_net, sd_pin = branch
            i, j = ('2', '1') if sig == 'MISO' else ('1', '2')
            path(host, ('U1', pin), (sd_r, i))
            path(sd_net, (sd_r, j), ('U7', sd_pin))
        if sig == 'MISO':
            sim[sig] = model(sig)
        else:
            for speed in ('nom', 'fast'):
                sim[sig + '_' + speed] = model(sig, speed)

    power = {net: a.r_path('carrier', net, start, end) for net, start, end in [
        ('BAT_IN', ('P2','2'), ('D1','2')), ('BAT_RECT', ('D1','1'), ('F1','1')),
        ('BAT_PROT', ('F1','2'), ('U3','5')), ('VBUCK', ('U3','1'), ('R1','1')),
        ('V3', ('R1','2'), ('U1','12'))]}
    a.DIGITAL_FAST.update(('HEAD_CS', 'SENSOR_1', 'SENSOR_2', 'SENSOR_3', 'SENSOR_5',
                           'SD_SCK', 'SD_DI', 'SD_DO', 'SD_CS', 'ADC_DOUT', 'ADC_SCLK'))
    a.SUPPLY.update(('SD_3V3', 'HEAD_3V3', 'SENSOR_6', 'ENC_3V3', 'AVDD', 'VBUCK', 'BAT_PROT'))
    xt = a.crosstalk(a.pairs('carrier'), 1)
    sweep = {}
    for r in (33, 68, 82):
        sweep[r] = {}
        for sig in ('SCK', 'MOSI', 'CS1'):
            for drive in ('nom', 'fast'):
                case = sim[sig+'_'+drive] if r == 82 else model(sig, drive, r)
                sweep[r][sig+'_'+drive] = case['probes']['IIS3DWB pin']
    result = dict(head_series_ohm=82, sweep=sweep, cable=CABLE, paths=paths, transient=sim, timing=a.timing(sim), copper_25C=power,
                  coupling_1ns=sorted(xt, key=lambda x: -x['next_pct'])[:25])
    (a.OUT / 'rev-a.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    print(result['timing'], power, result['coupling_1ns'][:2])


if __name__ == '__main__':
    main()
