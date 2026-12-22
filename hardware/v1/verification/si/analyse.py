"""Signal and power integrity estimates for the routed V1 boards (carrier + vibration board).

Reads out/boards.json (written by extract_boards.py) and writes
  out/results.json   all numbers
  out/tables.md      the tables used in ../signal-integrity.md
  figures/*.svg      reference-plane maps and simulated waveforms
Run this file directly to repeat the archived DF40 analysis from the saved out/boards.json. run.py
models Rev A instead and uses the functions here. Inputs that are assumptions, not datasheet values, are collected in
ASSUME below and printed into tables.md.
"""
import heapq
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import csc_matrix, identity, lil_matrix
from scipy.sparse.linalg import splu

import fieldsolve as fs

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out'
FIG = HERE / 'figures'
B = json.loads((OUT / ('rev-a-boards.json' if '--rev-a' in sys.argv else 'boards.json')).read_text(encoding='utf-8'))

# --- Datasheet values (cited in signal-integrity.md) -----------------------------------
DS = {
    'iis_tc_ns': 100, 'iis_fmax_MHz': 10, 'iis_tsu_cs': 5, 'iis_th_cs': 20, 'iis_tsu_si': 5, 'iis_th_si': 15,
    'iis_tv_so': 50, 'iis_th_so': 5, 'iis_tdis_so': 50,              # DS12569 Rev 8, Table 5, p. 8
    'iis_idd_typ_mA': 1.1, 'iis_idd_max_mA': 1.3,                    # Table 4, p. 6
    'iis_vih': 0.7, 'iis_vil': 0.3, 'iis_ioh_mA': 4, 'iis_voh_drop': 0.2,  # Table 4, p. 6 (x VDD_IO)
    'esp_cin_pF': 2, 'esp_vih': 0.75, 'esp_vil': 0.25,               # ESP32-S3 datasheet v2.2, Table 5-4, p. 65
    'esp_ioh_mA_drv3': 40, 'esp_voh_drv3': 2.64, 'esp_iol_mA_drv3': 28, 'esp_vol_drv3': 0.495,
    'esp_default_drive_mA': 20,                                      # p. 18 note 5: all other pins 20 mA
    'df40_rc_max_ohm': 0.090, 'df40_rated_A': 0.3,                  # DF40 catalogue, Product Specifications, p. 5
}
VDD = 3.3
RHO_CU = 1.72e-8  # Ohm m at 20 C
T_CU_M = 35e-6

# --- Assumptions (not datasheet values) ---------------------------------------------
ASSUME = {
    'esp_rout_drv2_ohm': (VDD - DS['esp_voh_drv3']) / (DS['esp_ioh_mA_drv3'] / 2 * 1e-3),   # 20 mA setting -> 33 Ohm
    'esp_rout_drv3_ohm': (VDD - DS['esp_voh_drv3']) / (DS['esp_ioh_mA_drv3'] * 1e-3),        # 16.5 Ohm
    'esp_tr_fast_ns': 0.5, 'esp_tr_nom_ns': 1.0,       # intrinsic 10-90 % edge of the pad driver, not specified
    'iis_rout_ohm': DS['iis_voh_drop'] / (DS['iis_ioh_mA'] * 1e-3),                         # <= 50 Ohm from VOH at 4 mA
    'iis_tr_ns': 2.0,                                   # SDO driver edge, not specified
    'iis_cin_pF': 4.0,                                  # SPC/SDI/CS input capacitance, not specified
    'sx1262_cin_pF': 3.0,                               # Wio-SX1262 pin load, not checked
    'xiao_internal_mm': 12.0, 'xiao_z0': 55.0,           # ESP32-S3 pin to XIAO pad on the module
    'wio_stub_mm': 20.0,                                # XIAO to Wio-SX1262 SPI branch (B2B), not measured
    'df40_L_nH': 1.2, 'df40_C_pF': 0.15,                # per mated contact incl. pads, typical for 0.4 mm B2B
    'tht_pad_pF': 0.4, 'smd_pad_pF': 0.1, 'tp_pF': 0.2,
    'mask_er': fs.ER_MASK,
    'esp_out_delay_ns': (0, 5), 'esp_in_delay_ns': (0, 25), 'esp_setup_ns': (0, 5),  # pad + GPIO matrix, not specified for S3
    'mid_node_pF': 1.5,                                 # MID_A/MID_B node parasitic (pads + traces) excl. coupling
}

STACK = {'F.Cu': ('In1.Cu', 'In2.Cu', 0.2), 'B.Cu': ('In2.Cu', 'In1.Cu', 0.2), 'In2.Cu': ('In1.Cu', None, 1.04)}


def seglen(t):
    return math.hypot(t['b'][0] - t['a'][0], t['b'][1] - t['a'][1])


# --- Field-solved line parameters (cached) --------------------------------------------
def field_tables(force=False):
    path = OUT / 'fieldsolve.json'
    if path.exists() and not force:
        return json.loads(path.read_text())
    res = {'single': {}, 'pair_outer': {}, 'pair_in2': {}, 'broadside': {}}
    for w in (0.16, 0.2, 0.24):
        res['single'][f'outer_{w}'] = fs.line_params(*fs.outer_microstrip([w]).solve())
        res['single'][f'outer_{w}']['HJ_Z0'], res['single'][f'outer_{w}']['HJ_eeff'] = fs.hammerstad_jensen(w, fs.H_PRE, fs.T_CU, fs.ER_FR4)
        res['single'][f'outer_{w}']['IPC_Z0'] = fs.ipc2141_microstrip(w, fs.H_PRE, fs.T_CU, fs.ER_FR4)
    res['single']['in2_0.16'] = fs.line_params(*fs.in2_lines([0.16]).solve())
    res['single']['in2_0.16']['IPC_Z0'] = fs.ipc2141_embedded(0.16, fs.H_CORE, fs.T_CU, fs.ER_FR4, fs.H_PRE)[0]
    res['single']['in2_0.2'] = fs.line_params(*fs.in2_lines([0.2]).solve())
    res['single']['bcu_far_0.16'] = fs.line_params(*fs.bcu_over_broken_in2([0.16]).solve())
    for g in (0.1, 0.16, 0.25, 0.4, 0.6):
        res['pair_outer'][str(g)] = fs.pair_params(*fs.outer_microstrip([0.16, g, 0.16], dx=0.01, box=(4.0, 1.6)).solve())
    for g in (0.16, 0.25, 0.4, 0.6):
        res['pair_in2'][str(g)] = fs.pair_params(*fs.in2_lines([0.16, g, 0.16], dx=0.02).solve())
    for off in (0.0, 0.25, 0.5):
        res['broadside'][str(off)] = fs.pair_params(*fs.in2_lines([0.16], dx=0.02, broadside=(off, 0.16)).solve())
    path.write_text(json.dumps(res, indent=1, default=float))
    return res


FT = field_tables('--resolve' in sys.argv)


def line_of(layer, w, cls='solid'):
    if layer == 'In2.Cu':
        return FT['single']['in2_0.2' if w >= 0.2 else 'in2_0.16']
    if cls == 'far':
        return FT['single']['bcu_far_0.16']
    k = min((0.16, 0.2, 0.24), key=lambda x: abs(x - w))
    return FT['single'][f'outer_{k}']


def interp_pair(table, gap):
    keys = sorted(table, key=float)
    xs = np.array([float(k) for k in keys])
    out = {}
    for f in ('Kb', 'Kf_half', 'Cm_pF_per_mm', 'Cm_over_C', 'Lm_over_L', 'tpd_ps_per_mm'):
        ys = np.array([table[k][f] for k in keys])
        out[f] = float(np.interp(gap, xs, ys))
    return out


# --- Geometry helpers ------------------------------------------------------------------
def poly_rings(board, layer):
    rings = []
    for z in B[board]['zones']:
        if z['layer'] == layer and z['net'] == 'GND':
            for p in z['filled']:
                rings.append(np.array(p['outline']))
                rings += [np.array(h) for h in p['holes']]
    return rings


def inside(rings, pts):
    """Even-odd point in polygon for an (n, 2) array against all rings."""
    pts = np.atleast_2d(pts)
    res = np.zeros(len(pts), dtype=bool)
    for r in rings:
        x1, y1 = r[:, 0], r[:, 1]
        x2, y2 = np.roll(x1, -1), np.roll(y1, -1)
        px, py = pts[:, 0:1], pts[:, 1:2]
        cond = (y1 > py) != (y2 > py)
        xint = x1 + (py - y1) * (x2 - x1) / np.where(y2 - y1 == 0, 1e-12, y2 - y1)
        res ^= (np.sum(cond & (px < xint), axis=1) % 2).astype(bool)
    return res


PLANES = {b: {l: poly_rings(b, l) for l in ('In1.Cu', 'In2.Cu')} for b in B}


def ref_class(board, t, step=0.05):
    """Per sample along a track: 'solid', 'edge', 'far' or 'none' (see report)."""
    layer = t['layer']
    near, far, h = STACK[layer]
    a, b = np.array(t['a']), np.array(t['b'])
    L = np.linalg.norm(b - a)
    n = max(1, int(math.ceil(L / step)))
    s = (np.arange(n) + 0.5) / n
    c = a + np.outer(s, b - a)
    d = (b - a) / L if L else np.array([1, 0])
    nrm = np.array([-d[1], d[0]])
    off = t['w'] / 2 + 3 * min(h, 0.2)
    if layer == 'In2.Cu':
        cls = np.where(inside(PLANES[board]['In1.Cu'], c), 'in2', 'none')
    else:
        mid = inside(PLANES[board][near], c)
        sides = inside(PLANES[board][near], c + off * nrm) & inside(PLANES[board][near], c - off * nrm)
        farp = inside(PLANES[board][far], c)
        cls = np.where(mid & sides, 'solid', np.where(mid, 'edge', np.where(farp, 'far', 'none')))
    # A missing plane within a via or hole clearance (antipad, about 1 mm across) is not a split.
    holes = HOLES[board]
    if len(holes):
        dmin = np.min(np.hypot(c[:, 0:1] - holes[:, 0], c[:, 1:2] - holes[:, 1]) - holes[:, 2], axis=1)
        cls = np.where(np.isin(cls, ['far', 'none']) & (dmin < 0.05), 'antipad', cls)
    return cls, L / n, c


def _holes(board):
    """Centre and plane clearance radius of every via and plated hole (zone clearance 0.2 mm)."""
    out = [(v['at'][0], v['at'][1], v['size'] / 2 + 0.2) for v in B[board]['vias']]
    for p in B[board]['pads']:
        if len(p['layers']) == 4:
            x1, y1, x2, y2 = p['bbox']
            out.append(((x1 + x2) / 2, (y1 + y2) / 2, max(x2 - x1, y2 - y1) / 2 + 0.2))
    return np.array(out)


HOLES = {b: _holes(b) for b in B}


# --- Net graphs ------------------------------------------------------------------------
class NetGraph:
    def __init__(self, board, net):
        self.board, self.net = board, net
        D = B[board]
        tr = [t for t in D['tracks'] if t['net'] == net]
        self.vias = [v for v in D['vias'] if v['net'] == net]
        self.pads = [p for p in D['pads'] if p['net'] == net]
        # Split tracks at T-junctions (an endpoint of another track on its interior).
        ends = [(tuple(t[k]), t['layer']) for t in tr for k in ('a', 'b')]
        segs = []
        for t in tr:
            a, b = np.array(t['a']), np.array(t['b'])
            L = np.linalg.norm(b - a)
            cuts = [0.0, 1.0]
            for (p, l) in ends:
                if l != t['layer'] or L == 0:
                    continue
                u = np.dot(np.array(p) - a, b - a) / L ** 2
                if 1e-6 < u < 1 - 1e-6 and np.linalg.norm(a + u * (b - a) - np.array(p)) < 2e-3:
                    cuts.append(u)
            cuts = sorted(set(cuts))
            for u1, u2 in zip(cuts, cuts[1:]):
                segs.append({**t, 'a': list(a + u1 * (b - a)), 'b': list(a + u2 * (b - a))})
        self.segs = segs
        self.adj = defaultdict(list)
        key = lambda p, l: (round(p[0], 3), round(p[1], 3), l)
        for i, s in enumerate(segs):
            ka, kb = key(s['a'], s['layer']), key(s['b'], s['layer'])
            self.adj[ka].append((kb, seglen(s), ('seg', i)))
            self.adj[kb].append((ka, seglen(s), ('seg', i)))
        pts = {k for k in list(self.adj)}
        for j, v in enumerate(self.vias):
            vk = ('via', j)
            for k in pts:
                if math.hypot(k[0] - v['at'][0], k[1] - v['at'][1]) <= v['size'] / 2 + 2e-3:
                    self.adj[vk].append((k, 0, ('via', j)))
                    self.adj[k].append((vk, 0, ('via', j)))
        for p in self.pads:
            pk = ('pad', p['ref'], p['pad'])
            x1, y1, x2, y2 = p['bbox']
            for k in pts:
                if k[2] in p['layers'] and x1 - 2e-3 <= k[0] <= x2 + 2e-3 and y1 - 2e-3 <= k[1] <= y2 + 2e-3:
                    self.adj[pk].append((k, 0, ('pad',)))
                    self.adj[k].append((pk, 0, ('pad',)))
            for j, v in enumerate(self.vias):
                if x1 <= v['at'][0] <= x2 and y1 <= v['at'][1] <= y2:
                    self.adj[pk].append((('via', j), 0, ('pad',)))
                    self.adj[('via', j)].append((pk, 0, ('pad',)))

    def nearest_via(self, ref, pad):
        """Track length from a pad to the nearest via of the net (GND: the plane connection)."""
        best = None
        for j in range(len(self.vias)):
            q = self.path(ref, pad, None, j)
            if q and (best is None or q['length'] < best['length']):
                best = {**q, 'via': self.vias[j]}
        return best

    def path(self, ref_a, pad_a, ref_b, pad_b):
        src = ('pad', ref_a, pad_a)
        dst = ('via', pad_b) if ref_b is None else ('pad', ref_b, pad_b)
        dist, prev = {src: 0}, {}
        q = [(0, 0, src)]
        cnt = 0
        while q:
            d, _, u = heapq.heappop(q)
            if u == dst:
                break
            if d > dist.get(u, 1e9):
                continue
            for v, w, e in self.adj[u]:
                if d + w < dist.get(v, 1e9) - 1e-9:
                    dist[v] = d + w
                    prev[v] = (u, e)
                    cnt += 1
                    heapq.heappush(q, (d + w, cnt, v))
        if dst not in dist:
            return None
        edges, u = [], dst
        while u != src:
            u, e = prev[u]
            edges.append(e)
        edges.reverse()
        segs = [self.segs[e[1]] for e in edges if e[0] == 'seg']
        vias = sorted({e[1] for e in edges if e[0] == 'via'})
        return {'segs': segs, 'vias': [self.vias[j] for j in vias], 'length': dist[dst]}

    def total(self):
        out = defaultdict(float)
        for s in self.segs:
            out[s['layer']] += seglen(s)
        return dict(out)


GRAPHS = {}


def graph(board, net):
    if (board, net) not in GRAPHS:
        GRAPHS[(board, net)] = NetGraph(board, net)
    return GRAPHS[(board, net)]


def gnd_stitches(board):
    pts = [v['at'] for v in B[board]['vias'] if v['net'] == 'GND']
    pts += [p['at'] for p in B[board]['pads'] if p['net'] == 'GND' and 'In1.Cu' in p['layers'] and 'In2.Cu' in p['layers']]
    return np.array(pts)


STITCH = {b: gnd_stitches(b) for b in B}


def describe_path(board, net, a, b, label):
    g = graph(board, net)
    p = g.path(*a, *b)
    if p is None:
        return {'board': board, 'net': net, 'label': label, 'error': 'no path'}
    per_layer = defaultdict(float)
    cls_len = defaultdict(float)
    gaps = []
    delay = 0.0
    z_seen = []
    for s in p['segs']:
        per_layer[s['layer']] += seglen(s)
        cls, dl, pts = ref_class(board, s)
        for c, pt in zip(cls, pts):
            cls_len[c] += dl
            lp = line_of(s['layer'], s['w'], 'far' if c in ('far', 'none') else 'solid')
            delay += dl * lp['tpd_ps_per_mm']
            z_seen.append(lp['Z0'])
            if c in ('far', 'none'):
                gaps.append((round(float(pt[0]) - 100, 2), round(float(pt[1]) - 80, 2), s['layer']))
    vias = []
    for v in p['vias']:
        d = np.min(np.hypot(*(STITCH[board] - np.array(v['at'])).T)) if len(STITCH[board]) else 99
        # Noise across the In1/In2 cavity while the return current detours to the nearest
        # stitch: V = L di/dt, with the launched wave VDD / (33 + 22 + 69 Ohm) rising in 1 ns.
        L = cavity_L(d)
        vias.append({'at': [round(v['at'][0] - 100, 2), round(v['at'][1] - 80, 2)], 'gnd_mm': round(float(d), 2),
                     'L_return_nH': round(L, 2), 'cavity_mV': round(L * 1e-9 * VDD / 124 / 1e-9 * 1e3, 1)})
    # Group gap samples into stretches for the report.
    stretches = []
    for x, y, l in gaps:
        if stretches and stretches[-1]['layer'] == l and math.hypot(x - stretches[-1]['end'][0], y - stretches[-1]['end'][1]) < 0.15:
            stretches[-1]['end'] = (x, y)
            stretches[-1]['mm'] += 0.05
        else:
            stretches.append({'layer': l, 'start': (x, y), 'end': (x, y), 'mm': 0.05})
    return {'board': board, 'net': net, 'label': label, 'length': round(p['length'], 2),
            'per_layer': {k: round(v, 2) for k, v in per_layer.items()}, 'vias': vias,
            'ref': {k: round(v, 2) for k, v in cls_len.items()}, 'gap_stretches': stretches,
            'delay_ps': round(delay, 1), 'Z_range': [round(min(z_seen), 1), round(max(z_seen), 1)] if z_seen else None}


def cavity_L(d_mm, h_mm=1.04, r_mm=0.15):
    """Inductance of the return detour between a signal via and a GND via at distance d through
    the In1/In2 cavity: L ~ mu0 h / pi * ln(d / r) (two vias in a parallel-plate pair)."""
    if d_mm <= r_mm:
        return 0.0
    return fs.MU0 * h_mm * 1e-3 / math.pi * math.log(d_mm / r_mm) * 1e9


# --- 1. Paths --------------------------------------------------------------------------
PATHS = [
    ('carrier', 'SCK_IO', ('U1', '9'), ('R6', '2'), 'SCK: XIAO D8 to R6'),
    ('carrier', 'SCK', ('R6', '1'), ('J1', '7'), 'SCK: R6 to J1.7'),
    ('carrier', 'SCK', ('R6', '1'), ('J2', '9'), 'SCK: R6 to J2.9 (stub to front end)'),
    ('vibration', 'SCK', ('J1', '7'), ('U1', '13'), 'SCK: J1.7 to IIS3DWB SPC'),
    ('carrier', 'MOSI_IO', ('U1', '11'), ('R7', '2'), 'MOSI: XIAO D10 to R7'),
    ('carrier', 'MOSI', ('R7', '1'), ('J1', '3'), 'MOSI: R7 to J1.3'),
    ('carrier', 'MOSI', ('R7', '1'), ('J2', '10'), 'MOSI: R7 to J2.10 (stub)'),
    ('vibration', 'MOSI', ('J1', '3'), ('U1', '14'), 'MOSI: J1.3 to IIS3DWB SDI'),
    ('vibration', 'MISO', ('U1', '1'), ('J1', '5'), 'MISO: IIS3DWB SDO to J1.5'),
    ('carrier', 'MISO', ('J1', '5'), ('U1', '10'), 'MISO: J1.5 to XIAO D9'),
    ('carrier', 'MISO', ('U1', '10'), ('J2', '11'), 'MISO: XIAO D9 to J2.11 (stub)'),
    ('carrier', 'CS1_IO', ('U1', '4'), ('R8', '2'), 'CS1: XIAO D3 to R8'),
    ('carrier', 'CS1', ('R8', '1'), ('J1', '9'), 'CS1: R8 to J1.9'),
    ('vibration', 'CS1', ('J1', '9'), ('U1', '12'), 'CS1: J1.9 to IIS3DWB CS'),
    ('vibration', 'INT1', ('U1', '4'), ('J1', '11'), 'INT1: IIS3DWB to J1.11'),
    ('carrier', 'INT1', ('J1', '11'), ('R14', '1'), 'INT1: J1.11 to R14 (open bridge)'),
    ('vibration', 'INT2', ('U1', '9'), ('J1', '8'), 'INT2: IIS3DWB to J1.8'),
    ('carrier', 'INT2', ('J1', '8'), ('R34', '1'), 'INT2: J1.8 to R34 (open bridge)'),
    ('carrier', 'IRQ', ('U1', '2'), ('R33', '2'), 'IRQ: XIAO D1 to R33 (track B)'),
    ('carrier', 'DRDY', ('J2', '5'), ('R15', '1'), 'DRDY: J2.5 to R15 (open bridge)'),
    ('carrier', 'SDA', ('U1', '5'), ('J2', '3'), 'SDA: XIAO D4 to J2.3'),
    ('carrier', 'SDA', ('U1', '5'), ('U2', '7'), 'SDA: XIAO D4 to U2'),
    ('carrier', 'SDA', ('U1', '5'), ('J1', '4'), 'SDA: XIAO D4 to J1.4'),
    ('carrier', 'SCL', ('U1', '6'), ('J2', '4'), 'SCL: XIAO D5 to J2.4'),
    ('carrier', 'SCL', ('U1', '6'), ('U2', '6'), 'SCL: XIAO D5 to U2'),
    ('carrier', 'SCL', ('U1', '6'), ('J1', '6'), 'SCL: XIAO D5 to J1.6'),
]
NETS_TOTAL = [('carrier', n) for n in ('SCK_IO', 'SCK', 'MOSI_IO', 'MOSI', 'MISO', 'CS1_IO', 'CS1', 'INT1', 'INT2', 'IRQ', 'DRDY', 'SDA', 'SCL', 'V3')] + \
             [('vibration', n) for n in ('SCK', 'MOSI', 'MISO', 'CS1', 'INT1', 'INT2', 'V3', 'VS')]


def net_totals():
    rows = []
    for b, n in NETS_TOTAL:
        g = graph(b, n)
        tot = g.total()
        cls_len = defaultdict(float)
        for s in g.segs:
            cls, dl, _ = ref_class(b, s)
            for c in cls:
                cls_len[c] += dl
        cap = sum(seglen(s) * line_of(s['layer'], s['w'])['C_pF_per_mm'] for s in g.segs)
        rows.append({'board': b, 'net': n, 'per_layer': {k: round(v, 2) for k, v in tot.items()}, 'total': round(sum(tot.values()), 2),
                     'vias': len(g.vias), 'ref': {k: round(v, 2) for k, v in cls_len.items()}, 'trace_pF': round(cap, 2),
                     'pads': [f"{p['ref']}.{p['pad']}" for p in g.pads]})
    return rows


# --- 2. Crosstalk extraction -----------------------------------------------------------
def pairs(board, gap_max=0.5, step=0.05):
    D = B[board]
    segs = [t for t in D['tracks'] if t['net'] != 'GND']
    out = defaultdict(lambda: {'len': 0.0, 'gaps': []})
    for s in segs:
        a, b = np.array(s['a']), np.array(s['b'])
        L = np.linalg.norm(b - a)
        n = max(1, int(round(L / step)))
        pts = a + np.outer((np.arange(n) + .5) / n, b - a)
        for o in segs:
            if o['net'] == s['net']:
                continue
            same = o['layer'] == s['layer']
            broad = {o['layer'], s['layer']} == {'In2.Cu', 'B.Cu'}
            if not (same or broad):
                continue
            oa, ob = np.array(o['a']), np.array(o['b'])
            d = ob - oa
            ll = d @ d
            u = np.clip(((pts - oa) @ d) / (ll if ll else 1), 0, 1)
            dist = np.linalg.norm(pts - (oa + np.outer(u, d)), axis=1)
            if same:
                gap = dist - (s['w'] + o['w']) / 2
            else:
                gap = dist  # centre-to-centre offset in plan view for broadside pairs
            hit = gap < gap_max
            if hit.any():
                key = (s['layer'] if same else 'In2/B broadside', *sorted((s['net'], o['net'])))
                # Each pair is seen from both sides: count half the length per side.
                out[key]['len'] += hit.sum() * L / n / 2
                out[key]['gaps'] += list(gap[hit])
    rows = []
    for (layer, a, b), v in out.items():
        # A sample can be close to two segments of the same other net; length counts samples.
        rows.append({'board': board, 'layer': layer, 'a': a, 'b': b, 'len': round(v['len'], 2),
                     'gap_min': round(float(np.min(v['gaps'])), 3), 'gap_med': round(float(np.median(v['gaps'])), 3)})
    return sorted(rows, key=lambda r: -r['len'])


DIGITAL_FAST = {'SCK', 'SCK_IO', 'MOSI', 'MOSI_IO', 'MISO', 'CS1', 'CS1_IO', 'INT1', 'INT2', 'IRQ', 'DRDY', 'TX', 'RX', 'RPM_A', 'RPM_B'}
SLOW = {'SDA', 'SCL', 'CS2', 'CS2_S', 'STRAP', 'EN_M', 'EN_E'}
SUPPLY = {'V3', 'V5', 'VBUS', 'VS', 'VMEAS', 'SW_M', 'SW_E', 'VIN_E', 'ENC_RAW', 'VENC'}


def role(n):
    if n.startswith(('MID_', 'BASE_', 'PULSE_', 'J3_', 'PU_', 'AUX')):
        return 'analog'
    if n in DIGITAL_FAST:
        return 'fast'
    if n in SLOW:
        return 'slow'
    if n in SUPPLY:
        return 'supply'
    return 'other'


def crosstalk(rows, tr_ns):
    res = []
    for r in rows:
        if r['layer'] == 'In2/B broadside':
            k = interp_pair(FT['broadside'], r['gap_med'])
        elif r['layer'] == 'In2.Cu':
            k = interp_pair(FT['pair_in2'], r['gap_med'])
        else:
            k = interp_pair(FT['pair_outer'], r['gap_med'])
        td = r['len'] * k['tpd_ps_per_mm'] * 1e-3  # ns
        next_ = k['Kb'] * min(1.0, 2 * td / tr_ns)
        fext = abs(k['Kf_half']) * td / tr_ns
        res.append({**r, 'Kb': round(k['Kb'], 3), 'Kf': round(k['Kf_half'], 4), 'td_ps': round(td * 1e3, 1),
                    'next_pct': round(100 * next_, 2), 'fext_pct': round(100 * fext, 2),
                    'Cm_pF': round(k['Cm_pF_per_mm'] * r['len'], 3), 'roles': (role(r['a']), role(r['b']))})
    return res


# --- 3. Transient model of the SPI nets ------------------------------------------------
class Circuit:
    def __init__(self):
        self.C = defaultdict(float)
        self.G = []        # (a, b, g); b None = ground
        self.L = []        # (a, b, L, R)
        self.n = {}

    def node(self, name):
        if name not in self.n:
            self.n[name] = len(self.n)
        return name

    def cap(self, a, c):
        self.node(a)
        self.C[a] += c

    def res(self, a, b, r):
        self.node(a)
        if b is not None:
            self.node(b)
        self.G.append((a, b, 1 / r))

    def ind(self, a, b, L, R=1e-4):
        self.node(a), self.node(b)
        self.L.append((a, b, L, R))

    def line(self, a, b, length_mm, z0, tpd_ps, r_per_mm=0.0, sec_mm=0.5, tag=''):
        n = max(1, int(math.ceil(length_mm / sec_mm)))
        l_sec = z0 * tpd_ps * 1e-12 * length_mm / n
        c_sec = tpd_ps * 1e-12 / z0 * length_mm / n
        prev = a
        for i in range(n):
            nxt = b if i == n - 1 else f'{tag}{a}>{b}#{i}'
            self.cap(prev, c_sec / 2)
            self.cap(nxt, c_sec / 2)
            self.ind(prev, nxt, l_sec, max(r_per_mm * length_mm / n, 1e-4))
            prev = nxt

    def simulate(self, src_node, r_src, vfun, t_end, dt, probes):
        N, M = len(self.n), len(self.L)
        idx = self.n
        Cv = np.array([max(self.C[k], 1e-15) for k in sorted(idx, key=idx.get)])
        G = lil_matrix((N, N))
        for a, b, g in self.G + [(src_node, None, 1 / r_src)]:
            G[idx[a], idx[a]] += g
            if b is not None:
                G[idx[b], idx[b]] += g
                G[idx[a], idx[b]] -= g
                G[idx[b], idx[a]] -= g
        Inc = lil_matrix((N, M))
        Lv, Rv = np.zeros(M), np.zeros(M)
        for k, (a, b, L, R) in enumerate(self.L):
            Inc[idx[a], k] = 1
            Inc[idx[b], k] = -1
            Lv[k], Rv[k] = L, R
        from scipy.sparse import bmat, diags
        Ci, Li = diags(1 / Cv), diags(1 / Lv)
        A = bmat([[-Ci @ G.tocsr(), -Ci @ Inc.tocsr()], [Li @ Inc.T.tocsr(), -Li @ diags(Rv)]]).tocsc()
        bvec = np.zeros(N + M)
        bvec[idx[src_node]] = 1 / r_src / Cv[idx[src_node]]
        I = identity(N + M, format='csc')
        lu = splu((I - dt / 2 * A).tocsc())
        Ap = (I + dt / 2 * A).tocsr()
        steps = int(t_end / dt)
        x = np.zeros(N + M)
        pidx = [idx[p] for p in probes]
        wave = np.zeros((steps + 1, len(probes)))
        u0 = vfun(0)
        for s in range(1, steps + 1):
            u1 = vfun(s * dt)
            x = lu.solve(Ap @ x + dt / 2 * bvec * (u0 + u1))
            wave[s] = x[pidx]
            u0 = u1
        return np.arange(steps + 1) * dt, wave


def via_cap_pF(t_mm=1.6, d_pad=0.6, d_anti=1.0, er=4.5):
    """Johnson: C = 1.41 er T D1 / (D2 - D1) pF, dimensions in inches."""
    inch = 25.4
    return 1.41 * er * (t_mm / inch) * (d_pad / inch) / ((d_anti - d_pad) / inch)


def build_net(circ, board, net, prefix, pin_caps):
    """Add one board net as LC sections; returns the node name of every pad."""
    g = graph(board, net)
    # Union pad/via/segment-end nodes that are joined with zero length.
    parent = {}

    def find(k):
        parent.setdefault(k, k)
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for u, lst in g.adj.items():
        for v, w, e in lst:
            if w == 0:
                parent[find(u)] = find(v)
    name = lambda k: f'{prefix}:{find(k)}'
    for i, s in enumerate(g.segs):
        ka = (round(s['a'][0], 3), round(s['a'][1], 3), s['layer'])
        kb = (round(s['b'][0], 3), round(s['b'][1], 3), s['layer'])
        if seglen(s) < 1e-4 or name(ka) == name(kb):
            continue  # zero-length piece or both ends already joined (e.g. inside one pad)
        cls, _, _ = ref_class(board, s)
        far = np.mean(np.isin(cls, ['far', 'none'])) > 0.5
        lp = line_of(s['layer'], s['w'], 'far' if far else 'solid')
        r_mm = RHO_CU / (s['w'] * 1e-3 * T_CU_M) * 1e-3
        circ.line(name(ka), name(kb), seglen(s), lp['Z0'], lp['tpd_ps_per_mm'], r_mm, tag=f'{prefix}{i}:')
    cv = via_cap_pF() * 1e-12
    for j, v in enumerate(g.vias):
        circ.cap(name(('via', j)), cv)
    pads = {}
    for p in g.pads:
        k = ('pad', p['ref'], p['pad'])
        nm = name(k)
        circ.node(nm)
        tht = len(p['layers']) == 4
        c = ASSUME['tht_pad_pF'] if tht else ASSUME['tp_pF'] if p['ref'].startswith('TP') else ASSUME['smd_pad_pF']
        circ.cap(nm, c * 1e-12 + pin_caps.get((p['ref'], p['pad']), 0))
        pads[(p['ref'], p['pad'])] = nm
    return pads


def spi_case(sig, drive='nom', wio=True):
    """sig in SCK, MOSI, CS1 (driven by the ESP32-S3) or MISO (driven by the IIS3DWB)."""
    c = Circuit()
    pf = 1e-12
    vin = {'SCK': ('13',), 'MOSI': ('14',), 'CS1': ('12',), 'MISO': ('1',)}[sig]
    j1 = {'SCK': '7', 'MOSI': '3', 'CS1': '9', 'MISO': '5'}[sig]
    upin = {'SCK': '9', 'MOSI': '11', 'CS1': '4', 'MISO': '10'}[sig]
    sres = {'SCK': 'R6', 'MOSI': 'R7', 'CS1': 'R8', 'MISO': None}[sig]
    daughter_load = {('U1', vin[0]): (0 if sig == 'MISO' else ASSUME['iis_cin_pF']) * pf}
    vp = build_net(c, 'vibration', sig, 'V', daughter_load)
    if sig == 'CS1':
        c.res(vp[('R1', '1')], None, 10e3)
    if sres:
        cp = build_net(c, 'carrier', sig, 'C', {})
        cio = build_net(c, 'carrier', sig + '_IO', 'X', {})
        c.res(cp[(sres, '1')], cio[(sres, '2')], 22.0)
        xiao_pad = cio[('U1', upin)]
        if sig == 'CS1':
            c.res(cp[('R10', '2')], None, 10e3)
    else:
        cp = build_net(c, 'carrier', sig, 'C', {})
        xiao_pad = cp[('U1', upin)]
    # DF40 contact: series L, small C at both ends (already part of pad C).
    c.ind(cp[('J1', j1)], vp[('J1', j1)], ASSUME['df40_L_nH'] * 1e-9, DS['df40_rc_max_ohm'])
    c.cap(cp[('J1', j1)], ASSUME['df40_C_pF'] / 2 * pf)
    c.cap(vp[('J1', j1)], ASSUME['df40_C_pF'] / 2 * pf)
    # XIAO module: ESP32-S3 pin, internal trace, optional branch to the Wio-SX1262.
    esp = 'ESP'
    c.line(esp, xiao_pad, ASSUME['xiao_internal_mm'], ASSUME['xiao_z0'], 6.5, tag='xiao')
    c.cap(esp, DS['esp_cin_pF'] * pf)
    if wio and sig != 'CS1':
        c.line(esp, 'WIO', ASSUME['wio_stub_mm'], ASSUME['xiao_z0'], 6.5, tag='wio')
        c.cap('WIO', ASSUME['sx1262_cin_pF'] * pf)
    if sig == 'MISO':
        src, rs, tr = vp[('U1', '1')], ASSUME['iis_rout_ohm'], ASSUME['iis_tr_ns']
        probes = [src, esp, cp[('J2', '11')], 'WIO' if wio else esp]
        names = ['IIS3DWB SDO pin', 'ESP32-S3 pin', 'J2.11 (stub end)', 'Wio-SX1262 pin']
        c.cap(src, 3 * pf)  # driver pad capacitance, assumption
    else:
        src = esp
        rs = ASSUME['esp_rout_drv3_ohm'] if drive == 'fast' else ASSUME['esp_rout_drv2_ohm']
        tr = ASSUME['esp_tr_fast_ns'] if drive == 'fast' else ASSUME['esp_tr_nom_ns']
        j2 = {'SCK': ('J2', '9'), 'MOSI': ('J2', '10'), 'CS1': ('R10', '2')}[sig]
        probes = [esp, xiao_pad, cp[j2], vp[('U1', vin[0])]]
        names = ['ESP32-S3 pin', 'XIAO pad', f'{j2[0]}.{j2[1]} (stub end)', 'IIS3DWB pin']
    return response(c, src, rs, tr, probes, names, sig, drive, wio)


def response(c, src, rs, tr, probes, names, sig, drive, wio=False):
    ramp = tr / 0.8 * 1e-9  # linear ramp whose 10-90 % time is tr

    def vfun(t):
        t0 = 2e-9
        return VDD * min(1.0, max(0.0, (t - t0) / ramp))

    t, w = c.simulate(src, rs, vfun, 30e-9, 2e-12, probes)
    t_src50 = 2e-9 + ramp / 2
    res = {'signal': sig, 'drive': drive, 'wio': wio, 'tr_ns': tr, 'r_src': round(rs, 1), 'nodes': len(c.n), 'probes': {}}
    for k, nm in enumerate(names):
        v = w[:, k]
        vih = (DS['esp_vih'] if 'ESP' in nm else DS['iis_vih']) * VDD
        vil = (DS['esp_vil'] if 'ESP' in nm else DS['iis_vil']) * VDD
        i_hi = np.argmax(v >= vih) if (v >= vih).any() else None
        i50 = np.argmax(v >= VDD / 2)
        i_lo = np.argmax(v >= vil)
        # Lowest voltage after the first peak, relative to the high threshold: a negative
        # value would mean the edge re-enters the threshold band (double clocking on SCK).
        ringback = float(np.min(v[np.argmax(v):]) - vih) if i_hi else None
        res['probes'][nm] = {'overshoot_V': round(float(v.max() - VDD), 3), 'undershoot_after_V': round(float(VDD - np.min(v[np.argmax(v):])), 3),
                             't50_ns': round((t[i50] - t_src50) * 1e9, 3), 't_vih_ns': round((t[i_hi] - t_src50) * 1e9, 3) if i_hi else None,
                             't_vil_ns': round((t[i_lo] - t_src50) * 1e9, 3),
                             'ringback_margin_V': round(ringback, 3) if ringback is not None else None,
                             'rise_10_90_ns': round((t[np.argmax(v >= .9 * VDD)] - t[np.argmax(v >= .1 * VDD)]) * 1e9, 3)}
    res['_wave'] = (t[::10].tolist(), w[::10].tolist(), names)
    return res


# --- 4. Timing budget -------------------------------------------------------------------
def timing(sim):
    """Mode 0: SDO launched on SCK falling edge, sampled by the master on the next rising
    edge, half a period later. Worst case: all delays at their maximum."""
    sck = sim['SCK_nom']['probes']['IIS3DWB pin']
    miso = sim['MISO']['probes']
    sck_flight = sck['t_vih_ns']                  # ESP pin 50 % -> IIS3DWB pin at 0.7 VDDIO (worst threshold)
    sck_flight_min = sim['SCK_fast']['probes']['IIS3DWB pin']['t_vil_ns']
    # SDO: tv(SO) is specified at the pin (0.3/0.7 VDD_IO). Board flight from the SDO pin
    # crossing 0.7 VDD_IO to the ESP32-S3 pin crossing 0.75 VDD.
    # Conservative: from the SDO driver's own 50 % point (no board load) to the ESP32-S3 pin at
    # 0.75 VDD, so the slower SDO edge under the board load is charged to the board, too.
    miso_flight = miso['ESP32-S3 pin']['t_vih_ns']
    rows = []
    for f in (1, 5, 8, 10):
        half = 1e3 / f / 2
        for case, (o, i, su) in {'best': (ASSUME['esp_out_delay_ns'][0], ASSUME['esp_in_delay_ns'][0], ASSUME['esp_setup_ns'][0]),
                                 'worst': (ASSUME['esp_out_delay_ns'][1], ASSUME['esp_in_delay_ns'][1], ASSUME['esp_setup_ns'][1])}.items():
            used = o + sck_flight + DS['iis_tv_so'] + miso_flight + i + su
            rows.append({'f_MHz': f, 'case': case, 'half_period_ns': half, 'sck_out': o, 'sck_flight': round(sck_flight, 2),
                         'tv_so': DS['iis_tv_so'], 'miso_flight': round(miso_flight, 2), 'esp_in': i, 'esp_setup': su,
                         'used_ns': round(used, 2), 'margin_ns': round(half - used, 2)})
    # Hold at the master: SDO hold th(SO) >= 5 ns after the falling edge, i.e. half a period
    # after the sampling edge; trivially met. Slave input side (MOSI/CS vs SCK skew):
    skew_mosi = sim['MOSI_nom']['probes']['IIS3DWB pin']['t50_ns'] - sck['t50_ns']
    skew_cs = sim['CS1_nom']['probes']['IIS3DWB pin']['t50_ns'] - sck['t50_ns']
    slave = []
    for f in (5, 10):
        half = 1e3 / f / 2
        slave.append({'f_MHz': f, 'sdi_setup_margin': round(half - abs(skew_mosi) - DS['iis_tsu_si'], 1),
                      'sdi_hold_margin': round(half - abs(skew_mosi) - DS['iis_th_si'], 1),
                      'skew_mosi_ns': round(skew_mosi, 2), 'skew_cs_ns': round(skew_cs, 2)})
    fmax = {}
    for case, (o, i, su) in {'best': (0, 0, 0), 'worst': (5, 25, 5)}.items():
        used = o + sck_flight + DS['iis_tv_so'] + miso_flight + i + su
        fmax[case] = round(1e3 / (2 * used), 2)
    return {'master_read': rows, 'slave_input': slave, 'fmax_MHz': fmax, 'sck_flight_ns': round(sck_flight, 2),
            'sck_flight_min_ns': round(sck_flight_min, 2), 'miso_flight_ns': round(miso_flight, 2)}


# --- 5. Power ---------------------------------------------------------------------------
def r_path(board, net, a, b, temp_c=25):
    g = graph(board, net)
    p = g.path(*a, *b)
    k = 1 + 0.00393 * (temp_c - 20)
    r_tr = sum(RHO_CU * k * seglen(s) * 1e-3 / (s['w'] * 1e-3 * T_CU_M) for s in p['segs'])
    r_via = len(p['vias']) * RHO_CU * k * 1.6e-3 / (math.pi * 0.3e-3 * 25e-6)  # 25 um barrel plating, assumption
    return {'length': round(p['length'], 2), 'r_trace_mohm': round(r_tr * 1e3, 1), 'vias': len(p['vias']), 'r_via_mohm': round(r_via * 1e3, 2),
            'widths': sorted({s['w'] for s in p['segs']})}


def power():
    res = {}
    for t in (25, 85):
        c = r_path('carrier', 'V3', ('U1', '12'), ('J1', '1'), t)
        v = r_path('vibration', 'V3', ('J1', '1'), ('R2', '2'), t)
        vs5 = r_path('vibration', 'VS', ('R2', '1'), ('U1', '5'), t)
        vs8 = r_path('vibration', 'VS', ('R2', '1'), ('U1', '8'), t)
        r_df40 = DS['df40_rc_max_ohm']
        r_gnd = DS['df40_rc_max_ohm'] / 2 + 2 * 0.49e-3 * (1 + 0.00393 * (t - 20)) * 2  # 2 contacts parallel + ~2 squares of plane per board
        r_supply = (c['r_trace_mohm'] + c['r_via_mohm'] + v['r_trace_mohm'] + v['r_via_mohm']) * 1e-3 + r_df40
        r_total = r_supply + 4.7 + max(vs5['r_trace_mohm'], vs8['r_trace_mohm']) * 1e-3 + r_gnd
        res[f'{t}C'] = {'carrier_V3': c, 'vibration_V3': v, 'VS_to_pin5': vs5, 'VS_to_pin8': vs8, 'r_df40_ohm': r_df40,
                        'r_gnd_return_ohm': round(r_gnd, 4), 'r_total_ohm': round(r_total, 3),
                        'drop_typ_mV': round(r_total * DS['iis_idd_typ_mA'], 2), 'drop_max_mV': round(r_total * DS['iis_idd_max_mA'], 2),
                        'drop_without_R2_max_mV': round((r_total - 4.7) * DS['iis_idd_max_mA'], 3)}
    # Other V3 loads on the carrier.
    res['carrier_V3_branches'] = {k: r_path('carrier', 'V3', ('U1', '12'), pad) for k, pad in
                                  {'J2.1 VLOG': ('J2', '1'), 'U3.1 VMEAS switch': ('U3', '1'), 'U2.8 expander': ('U2', '8'), 'R32 (V3 to speed sensor, DNP)': ('R32', '1')}.items()}
    # Decoupling on the vibration board.
    dec = {}
    D = B['vibration']
    pads = {(p['ref'], p['pad']): p for p in D['pads']}
    gv = np.array([v['at'] for v in D['vias'] if v['net'] == 'GND'])
    for cap, pin in (('C1', '5'), ('C2', '8'), ('C3', '5')):
        pth = graph('vibration', 'VS').path(cap, '1', 'U1', pin)
        g_cap = np.min(np.hypot(*(gv - np.array(pads[(cap, '2')]['at'])).T))
        # GND path: cap GND pad -> track -> GND via -> In1 plane -> GND via -> track -> IC GND pin.
        gg = graph('vibration', 'GND')
        qc = gg.nearest_via(cap, '2')
        best = None
        for gp in ('6', '7', '2', '3'):
            q = gg.nearest_via('U1', gp)
            if q and (best is None or q['length'] < best[1]['length']):
                best = (gp, q)
        plane_mm = math.hypot(qc['via']['at'][0] - best[1]['via']['at'][0], qc['via']['at'][1] - best[1]['via']['at'][1])
        dist_direct = math.hypot(pads[(cap, '1')]['at'][0] - pads[('U1', pin)]['at'][0], pads[(cap, '1')]['at'][1] - pads[('U1', pin)]['at'][1])
        L_tr = sum(seglen(s) * line_of(s['layer'], s['w'])['L_nH_per_mm'] for s in pth['segs'])
        gnd_tr = sum(seglen(s) * line_of(s['layer'], s['w'])['L_nH_per_mm'] for s in qc['segs'] + best[1]['segs'])
        L_via = 0.1  # nH, F.Cu to In1 (0.235 mm) per via, Johnson's formula
        L_esl = 0.6  # nH, 0603 MLCC mounted ESL, typical, assumption
        # Plane between the two GND vias: the loop closes over the VS track above In1, already
        # counted as the VS track's L' (microstrip over the plane). Add two vias.
        L_loop = L_tr + gnd_tr + 2 * L_via + L_esl
        dec[f'{cap}->pin{pin}'] = {'vs_track_mm': round(pth['length'], 2), 'centre_distance_mm': round(dist_direct, 2),
                                   'cap_gnd_track_to_via_mm': round(qc['length'], 2), 'ic_gnd_pin': best[0], 'ic_gnd_track_to_via_mm': round(best[1]['length'], 2),
                                   'via_to_via_over_plane_mm': round(plane_mm, 2),
                                   'cap_gnd_pad_to_gnd_via_mm': round(float(g_cap), 2),
                                   'L_vs_track_nH': round(L_tr, 2), 'L_gnd_tracks_vias_nH': round(gnd_tr + 2 * L_via, 2), 'L_loop_nH': round(L_loop, 2),
                                   'f_srf_100n_MHz': round(1 / (2 * math.pi * math.sqrt(L_loop * 1e-9 * 100e-9)) / 1e6, 1)}
    res['decoupling'] = dec
    # I2C rise time on the carrier (4k7 pull-ups R12/R13): 30-70 % = 0.8473 R C.
    i2c = {}
    for net in ('SDA', 'SCL'):
        g = graph('carrier', net)
        c_tr = sum(seglen(s) * line_of(s['layer'], s['w'])['C_pF_per_mm'] for s in g.segs)
        c_via = len(g.vias) * via_cap_pF()
        c_pins = DS['esp_cin_pF'] + 10.0 + ASSUME['tht_pad_pF'] + ASSUME['tp_pF'] + 2 * ASSUME['smd_pad_pF']  # ESP, U2 (I2C max Ci), J2, TP, R, J1
        c = c_tr + c_via + c_pins
        i2c[net] = {'C_trace_pF': round(c_tr, 2), 'C_vias_pF': round(c_via, 2), 'C_pins_pF': round(c_pins, 1), 'C_total_pF': round(c, 1),
                    'tr_30_70_ns': round(0.8473 * 4.7e3 * c * 1e-12 * 1e9, 1),
                    'room_for_J2_card_pF_at_400kHz': round(300e-9 / (0.8473 * 4.7e3) * 1e12 - c, 0)}
    res['i2c'] = i2c
    # GND contacts across the DF40 and their distance to signal contacts.
    J = {p['pad']: p['at'] for p in B['carrier']['pads'] if p['ref'] == 'J1'}
    nets = {p['pad']: p['net'] for p in B['carrier']['pads'] if p['ref'] == 'J1'}
    vnets = {p['pad']: p['net'] for p in B['vibration']['pads'] if p['ref'] == 'J1'}
    gnd = [k for k in J if nets[k] == 'GND']
    near = {}
    for k in J:
        if int(k) > 12 or nets[k] == 'GND':
            continue
        d = min(math.hypot(J[k][0] - J[g][0], J[k][1] - J[g][1]) for g in gnd)
        near[f"{k} {nets[k]}/{vnets[k] if not vnets[k].startswith('unconnected') else 'open'}"] = round(d, 2)
    # GND vias next to the J1 GND pads on both boards.
    jg = {}
    for b in ('carrier', 'vibration'):
        for p in B[b]['pads']:
            if p['ref'] == 'J1' and p['net'] == 'GND':
                d = np.min(np.hypot(*(STITCH[b] - np.array(p['at'])).T))
                jg[f'{b} J1.{p["pad"]}'] = round(float(d), 2)
    loop = df40_loop()
    # Ground bounce in the two GND contacts (parallel, coupled): L_gnd ~ (L_self + M) / 2.
    l_gnd = (loop['L_self_nH'] + loop['M adjacent 0.4 mm']) / 2
    c_load = ASSUME['iis_cin_pF'] + 1.0          # IIS3DWB input + daughterboard trace, pF
    t10_90 = 1.24                                 # ns, simulated SCK edge at the IIS3DWB pin (nominal drive)
    di_dt = c_load * 1e-12 * VDD / (t10_90 * 1e-9) / (t10_90 / 2 * 1e-9)   # triangular current pulse
    c_miso = 10.0                                 # pF on the carrier side seen by SDO (trace, ESP, Wio, J2, XIAO)
    di_dt_miso = c_miso * 1e-12 * VDD / 2.2e-9 / 1.1e-9
    res['df40'] = {'gnd_contacts': gnd, 'signal_to_nearest_gnd_mm': near, 'gnd_pad_to_gnd_via_mm': jg,
                   'loop_L_est_nH': loop, 'L_gnd_pair_nH': round(l_gnd, 2),
                   'bounce_per_input_line_mV': round(l_gnd * 1e-9 * di_dt * 1e3, 1),
                   'bounce_3_lines_mV': round(3 * l_gnd * 1e-9 * di_dt * 1e3, 1),
                   'bounce_miso_mV': round(l_gnd * 1e-9 * di_dt_miso * 1e3, 1)}
    return res


def df40_loop():
    """Partial inductances of the mated contact path (round-wire approximation)."""
    mu = fs.MU0 / (2 * math.pi)
    l, r = 2.0e-3, 0.06e-3   # ~2 mm current path through plug and receptacle contact, equivalent radius
    Ls = mu * l * (math.log(2 * l / r) - 0.75)

    def M(d):
        return mu * l * (math.log(2 * l / d) - 1 + d / l)
    out = {'L_self_nH': round(Ls * 1e9, 2)}
    for name, d in (('SCK-GND12 (0.8 mm row offset)', math.hypot(0.8, 3.08)), ('adjacent 0.4 mm', 0.4e-3), ('V3-GND2 across rows', 3.08e-3)):
        d = d * (1e-3 if d > 0.1 else 1)
        out[f'M {name}'] = round(M(d) * 1e9, 3)
        out[f'L_loop {name}'] = round((2 * Ls - 2 * M(d)) * 1e9, 2)
    return out


# --- 6. Speed input victims -----------------------------------------------------------
def analog_victims(xt):
    out = []
    for r in xt:
        ra, rb = r['roles']
        if 'analog' not in (ra, rb) or ra == rb:
            continue
        victim = r['a'] if ra == 'analog' else r['b']
        aggr = r['b'] if victim == r['a'] else r['a']
        cm = r['Cm_pF']
        cn = ASSUME['mid_node_pF']
        dv_aggr = 0 if role(aggr) == 'supply' else VDD
        peak = dv_aggr * cm / (cm + cn)
        # MID node: 10k to the input, 10k to BASE (100 pF to GND); charge into C6/C8.
        q = cm * 1e-12 * dv_aggr
        base_mv = q / 100e-12 * 0.5 * 1e3
        out.append({'board': r['board'], 'layer': r['layer'], 'victim': victim, 'aggressor': aggr, 'len': r['len'], 'gap_med': r['gap_med'],
                    'Cm_pF': cm, 'mid_peak_V': round(peak, 3), 'tau_ns': round(5e3 * (cm + cn) * 1e-12 * 1e9, 1), 'base_mV': round(base_mv, 2)})
    return out


# --- SVG helpers -------------------------------------------------------------------------
COL = {'solid': '#1a9850', 'edge': '#fdae61', 'far': '#d73027', 'none': '#7f0000', 'in2': '#7b3294', 'antipad': '#80cdc1'}


def svg_board(board, nets, fname, title, desc):
    D = B[board]
    x0, y0, x1, y1 = D['edge_bbox']
    s = 14 if board == 'carrier' else 30  # px per mm
    W, H = max((x1 - x0) * s + 300, 760), max((y1 - y0) * s + 70, 300)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.0f} {H:.0f}" font-family="sans-serif" font-size="11">',
         f'<title>{title}</title><desc>{desc}</desc>',
         f'<rect width="100%" height="100%" fill="white"/><text x="10" y="18" font-size="13" font-weight="bold">{title}</text>']
    tx = lambda x: (x - x0) * s + 10
    ty = lambda y: (y - y0) * s + 40
    for layer, col in (('In2.Cu', '#dfe8f5'),):
        for z in D['zones']:
            if z['layer'] == layer:
                for p in z['filled']:
                    pts = ' '.join(f'{tx(x):.1f},{ty(y):.1f}' for x, y in p['outline'])
                    o.append(f'<polygon points="{pts}" fill="{col}" stroke="none"/>')
    o.append(f'<rect x="{tx(x0):.1f}" y="{ty(y0):.1f}" width="{(x1 - x0) * s:.1f}" height="{(y1 - y0) * s:.1f}" fill="none" stroke="#444" stroke-dasharray="4 3"/>')
    for t in D['tracks']:
        if t['net'] in nets:
            continue
        grey = '#555' if t['layer'] == 'In2.Cu' else '#c8c8c8'
        o.append(f'<line x1="{tx(t["a"][0]):.1f}" y1="{ty(t["a"][1]):.1f}" x2="{tx(t["b"][0]):.1f}" y2="{ty(t["b"][1]):.1f}" stroke="{grey}" stroke-width="{t["w"] * s:.1f}" stroke-linecap="round"/>')
    for t in D['tracks']:
        if t['net'] not in nets:
            continue
        cls, dl, pts = ref_class(board, t)
        a = np.array(t['a'])
        d = (np.array(t['b']) - a)
        n = len(cls)
        for i, c in enumerate(cls):
            p1, p2 = a + d * i / n, a + d * (i + 1) / n
            dash = ' stroke-dasharray="2 1.5"' if t['layer'] == 'B.Cu' else ''
            o.append(f'<line x1="{tx(p1[0]):.1f}" y1="{ty(p1[1]):.1f}" x2="{tx(p2[0]):.1f}" y2="{ty(p2[1]):.1f}" stroke="{COL[c]}" stroke-width="{max(t["w"] * s, 2):.1f}"{dash}/>')
    for v in D['vias']:
        col = '#000' if v['net'] == 'GND' else '#555'
        fill = '#000' if v['net'] == 'GND' else 'white'
        o.append(f'<circle cx="{tx(v["at"][0]):.1f}" cy="{ty(v["at"][1]):.1f}" r="{v["size"] / 2 * s:.1f}" fill="{fill}" stroke="{col}"/>')
    for p in D['pads']:
        if p['ref'] in ('U1', 'J1', 'J2', 'R6', 'R7', 'R8') and p['pad'] in ('1',):
            o.append(f'<text x="{tx(p["at"][0]) + 4:.1f}" y="{ty(p["at"][1]) - 4:.1f}" fill="#111" font-size="13" font-weight="bold" stroke="white" stroke-width="3" paint-order="stroke">{p["ref"]}</text>')
    ly = 40
    lx = (x1 - x0) * s + 30
    for k, lab in (('solid', 'solid: GND plane below and beside the track'), ('edge', 'edge: plane below, its edge within 0.6 mm'), ('far', 'gap: no plane on the next layer'),
                   ('none', 'no plane on either inner layer'), ('antipad', 'antipad: clearance of a via or hole'), ('in2', 'In2: track runs in the plane layer')):
        o.append(f'<line x1="{lx}" y1="{ly}" x2="{lx + 22}" y2="{ly}" stroke="{COL[k]}" stroke-width="4"/><text x="{lx + 28}" y="{ly + 4}">{lab}</text>')
        ly += 18
    o.append(f'<text x="{lx}" y="{ly + 6}">dashed = B.Cu, solid = F.Cu/In2</text>')
    o.append(f'<rect x="{lx}" y="{ly + 16}" width="22" height="10" fill="#dfe8f5" stroke="#9fb3d1"/><text x="{lx + 28}" y="{ly + 25}">In2 GND fill</text>')
    o.append(f'<circle cx="{lx + 11}" cy="{ly + 42}" r="4" fill="#000"/><text x="{lx + 28}" y="{ly + 46}">GND via</text>')
    o.append(f'<circle cx="{lx + 11}" cy="{ly + 60}" r="4" fill="white" stroke="#555"/><text x="{lx + 28}" y="{ly + 64}">signal via</text>')
    o.append(f'<text x="{lx}" y="{ly + 84}">light grey = other nets on F.Cu/B.Cu</text>')
    o.append(f'<text x="{lx}" y="{ly + 100}">dark grey = other nets on In2</text>')
    o.append('</svg>')
    (FIG / fname).write_text('\n'.join(o) + '\n', encoding='utf-8', newline='\n')


def svg_waves(cases, fname, title, desc):
    """One row per case: the whole 30 ns and the edge. cases: (label, result, [(level V, text)])."""
    W, H, ml, mt, pw, ph, gap = 1080, 300 * len(cases) + 20, 50, 60, 380, 220, 50
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
         f'<title>{title}</title><desc>{desc}</desc>',
         f'<rect width="100%" height="100%" fill="white"/><text x="10" y="18" font-size="13" font-weight="bold">{title}</text>']
    cols = ['#1b9e77', '#d95f02', '#7570b3', '#e7298a']
    for row, (lab, res, levels) in enumerate(cases):
        t, w, names = res['_wave']
        t = np.array(t) * 1e9
        w = np.array(w)
        Y = mt + row * 300
        for colno, (t0, t1, dt) in enumerate(((0, 30, 5), (1, 7, 1))):
            X = ml + colno * (pw + gap)
            o.append(f'<text x="{X}" y="{Y - 10}" font-weight="bold">{lab}{" (the edge enlarged)" if colno else ""}</text>')
            o.append(f'<rect x="{X}" y="{Y}" width="{pw}" height="{ph}" fill="none" stroke="#999"/>')
            vmin, vmax = -0.5, 4.3
            fx = lambda x: X + (x - t0) / (t1 - t0) * pw
            fy = lambda v: Y + ph - (v - vmin) / (vmax - vmin) * ph
            for v in (0, 1, 2, 3, 4):
                o.append(f'<line x1="{X}" y1="{fy(v):.1f}" x2="{X + pw}" y2="{fy(v):.1f}" stroke="#eee"/><text x="{X - 6}" y="{fy(v) + 4:.1f}" text-anchor="end">{v} V</text>')
            for v, text in levels:
                o.append(f'<line x1="{X}" y1="{fy(v):.1f}" x2="{X + pw}" y2="{fy(v):.1f}" stroke="#aaa" stroke-dasharray="3 3"/>')
                if colno == 0:
                    o.append(f'<text x="{X + pw - 4}" y="{fy(v) - 4:.1f}" text-anchor="end" fill="#666">{text}</text>')
            for tt in range(t0, t1 + 1, dt):
                o.append(f'<text x="{fx(tt):.1f}" y="{Y + ph + 14}" text-anchor="middle">{tt}</text>')
            o.append(f'<text x="{X + pw / 2}" y="{Y + ph + 28}" text-anchor="middle">Time (ns)</text>')
            m = (t >= t0) & (t <= t1)
            for k in range(w.shape[1]):
                pts = ' '.join(f'{fx(a):.1f},{fy(b):.1f}' for a, b in zip(t[m], w[m, k]))
                o.append(f'<polyline points="{pts}" fill="none" stroke="{cols[k]}" stroke-width="1.4"/>')
        lx = ml + 2 * pw + gap + 16
        for k, nm in enumerate(names):
            o.append(f'<line x1="{lx}" y1="{Y + 14 + 18 * k}" x2="{lx + 22}" y2="{Y + 14 + 18 * k}" stroke="{cols[k]}" stroke-width="2"/><text x="{lx + 28}" y="{Y + 18 + 18 * k}">{nm}</text>')
    o.append('</svg>')
    (FIG / fname).write_text('\n'.join(o) + '\n', encoding='utf-8', newline='\n')


# --- Markdown tables ---------------------------------------------------------------------
def md_table(head, rows):
    out = ['| ' + ' | '.join(head) + ' |', '| ' + ' | '.join('---' for _ in head) + ' |']
    out += ['| ' + ' | '.join(str(x) for x in r) + ' |' for r in rows]
    return '\n'.join(out)


def main():
    FIG.mkdir(exist_ok=True)
    R = {'datasheet': DS, 'assumptions': ASSUME, 'field': FT}
    R['paths'] = [describe_path(*p[:4], p[4]) for p in PATHS]
    R['net_totals'] = net_totals()
    xt_rows = pairs('carrier') + pairs('vibration')
    R['crosstalk_1ns'] = crosstalk(xt_rows, 1.0)
    R['analog_victims'] = analog_victims(R['crosstalk_1ns'])
    sim = {}
    for sig in ('SCK', 'MOSI', 'CS1'):
        for drive in ('nom', 'fast'):
            sim[f'{sig}_{drive}'] = spi_case(sig, drive)
    sim['SCK_fast_nowio'] = spi_case('SCK', 'fast', wio=False)
    sim['MISO'] = spi_case('MISO')
    R['sim'] = {k: {kk: vv for kk, vv in v.items() if kk != '_wave'} for k, v in sim.items()}
    R['timing'] = timing(sim)
    R['power'] = power()
    R['via_cap_pF'] = round(via_cap_pF(), 3)
    peak = {k: sim[k]['probes']['IIS3DWB pin']['overshoot_V'] for k in ('SCK_nom', 'SCK_fast')}
    iis = [(0.7 * VDD, 'VIH IIS3DWB'), (0.3 * VDD, 'VIL IIS3DWB'), (VDD + 0.3, 'IIS3DWB limit 3.6 V')]
    esp = [(DS['esp_vih'] * VDD, 'VIH ESP32-S3'), (DS['esp_vil'] * VDD, 'VIL ESP32-S3')]
    svg_waves([('SCK, drive 20 mA (33 Ohm), edge 1 ns', sim['SCK_nom'], iis), ('SCK, drive 40 mA (16.5 Ohm), edge 0.5 ns', sim['SCK_fast'], iis),
               ('MISO, sensor output 50 Ohm, edge 2 ns', sim['MISO'], esp)], 'spi-waveforms.svg', 'Simulated SPI edges of the archived DF40 design',
              f'Simulated. At the default drive the clock at the sensor overshoots by {1e3 * peak["SCK_nom"]:.0f} mV. At 40 mA and a 0.5 ns edge it overshoots by '
              f'{peak["SCK_fast"]:.2f} V and passes the limit of 3.6 V. MISO rises without ringing. The driver starts at 2 ns.')
    svg_board('carrier', {'SCK', 'SCK_IO', 'MOSI', 'MOSI_IO', 'MISO', 'CS1', 'CS1_IO', 'INT1', 'INT2', 'IRQ', 'DRDY', 'SDA', 'SCL'}, 'carrier-reference.svg',
              'Archived F2 carrier: reference plane under the SPI, interrupt and I2C tracks',
              'Top view of the routed board. Most of the tracks run over a solid GND plane. Around J1 and J2 the In2 plane is cut by tracks, and CS1, INT1, INT2, '
              'DRDY and SCK cross the gaps. SDA runs on In2 for most of its length.')
    svg_board('vibration', {'SCK', 'MOSI', 'MISO', 'CS1', 'INT1', 'INT2', 'VS', 'V3'}, 'vibration-reference.svg',
              'Archived vibration board: reference plane under the sensor tracks',
              'Top view of the routed board. The INT2 track on In2 cuts the plane, and SCK and CS1 cross that cut near J1. A second short gap of CS1 lies near the sensor U1.')
    (OUT / 'results.json').write_text(json.dumps(R, indent=1, default=float), encoding='utf-8', newline='\n')

    # tables.md
    T = []
    T.append('## Line parameters (field solver vs closed form)\n')
    T.append(md_table(['Case', 'Z0 FD (Ohm)', 'eps_eff', 'tpd (ps/mm)', "C' (pF/mm)", "L' (nH/mm)", 'Hammerstad-Jensen Z0', 'IPC-2141 Z0'],
                      [[k, f"{v['Z0']:.1f}", f"{v['eps_eff']:.2f}", f"{v['tpd_ps_per_mm']:.2f}", f"{v['C_pF_per_mm']:.3f}", f"{v['L_nH_per_mm']:.3f}",
                        f"{v['HJ_Z0']:.1f}" if 'HJ_Z0' in v else '', f"{v['IPC_Z0']:.1f}" if 'IPC_Z0' in v else ''] for k, v in FT['single'].items()]))
    T.append('\n## Coupled-line coefficients\n')
    rows = []
    for grp, lab in (('pair_outer', 'outer, edge gap'), ('pair_in2', 'In2, edge gap'), ('broadside', 'In2/B.Cu, centre offset')):
        for g, v in FT[grp].items():
            rows.append([lab, g, f"{v['Cm_over_C']:.3f}", f"{v['Lm_over_L']:.3f}", f"{v['Kb']:.3f}", f"{v['Kf_half']:.4f}", f"{v['Cm_pF_per_mm']:.4f}"])
    T.append(md_table(['Geometry', 'mm', 'Cm/C', 'Lm/L', 'Kb (NEXT)', 'Kf/2 (FEXT per tpd/tr)', "Cm' (pF/mm)"], rows))
    T.append('\n## Paths\n')
    rows = []
    for p in R['paths']:
        if 'error' in p:
            rows.append([p['label'], p['error']] + [''] * 7)
            continue
        ref = p['ref']
        tot = sum(ref.values()) or 1
        vias = '; '.join(f"({v['at'][0]}, {v['at'][1]}) {v['gnd_mm']} mm, {v['L_return_nH']} nH, {v['cavity_mV']} mV" for v in p['vias']) or '-'
        rows.append([p['label'], p['length'], ' / '.join(f"{p['per_layer'].get(l, 0):.1f}" for l in ('F.Cu', 'In2.Cu', 'B.Cu')),
                     len(p['vias']), vias, f"{100 * ref.get('solid', 0) / tot:.0f} %", f"{ref.get('edge', 0):.1f}",
                     f"{ref.get('far', 0) + ref.get('none', 0):.1f}", f"{ref.get('antipad', 0):.1f}", f"{ref.get('in2', 0):.1f}", p['delay_ps'], p['Z_range']])
    T.append(md_table(['Path', 'Length (mm)', 'F / In2 / B (mm)', 'Vias', 'Via (x, y): nearest GND stitch, detour L, cavity noise', 'Solid ref.', 'Edge (mm)', 'Gap (mm)', 'Antipad (mm)', 'On In2 (mm)', 'Delay (ps)', 'Z0 range (Ohm)'], rows))
    T.append('\n### Gap stretches (adjacent plane missing under the track centre)\n')
    rows = []
    for p in R['paths']:
        for s in p.get('gap_stretches', []):
            rows.append([p['label'], s['layer'], f"({s['start'][0]}, {s['start'][1]}) to ({s['end'][0]}, {s['end'][1]})", f"{s['mm']:.2f}"])
    T.append(md_table(['Path', 'Layer', 'From to (board mm)', 'Length (mm)'], rows) if rows else 'none')
    T.append('\n## Net totals\n')
    T.append(md_table(['Board', 'Net', 'Total (mm)', 'F / In2 / B (mm)', 'Vias', 'Solid / edge / gap / antipad / In2 (mm)', 'Trace C (pF)', 'Pads'],
                      [[r['board'], r['net'], r['total'], ' / '.join(f"{r['per_layer'].get(l, 0):.1f}" for l in ('F.Cu', 'In2.Cu', 'B.Cu')), r['vias'],
                        ' / '.join(f"{r['ref'].get(k, 0):.1f}" for k in ('solid', 'edge')) + f" / {r['ref'].get('far', 0) + r['ref'].get('none', 0):.1f} / {r['ref'].get('antipad', 0):.1f} / {r['ref'].get('in2', 0):.1f}",
                        r['trace_pF'], ' '.join(r['pads'])] for r in R['net_totals']]))
    T.append('\n## Crosstalk (aggressor edge 1 ns, pairs over 1 mm under 0.5 mm)\n')
    rows = [[r['board'], r['layer'], f"{r['a']} / {r['b']}", r['len'], r['gap_min'], r['gap_med'], r['Kb'], r['td_ps'], r['next_pct'], r['fext_pct'], r['Cm_pF'], '/'.join(r['roles'])]
            for r in R['crosstalk_1ns'] if r['len'] >= 1.0 and 'GND' not in (r['a'], r['b'])]
    T.append(md_table(['Board', 'Layer', 'Pair', 'Coupled (mm)', 'Min gap', 'Median gap', 'Kb', 'Td (ps)', 'NEXT (% of swing)', 'FEXT (%)', 'Cm (pF)', 'Roles'], rows))
    T.append('\n## Speed-input victims (capacitive divider into the MID node)\n')
    T.append(md_table(['Board', 'Layer', 'Victim', 'Aggressor', 'Coupled (mm)', 'Median gap', 'Cm (pF)', 'Peak at MID (V)', 'tau (ns)', 'Step at BASE (mV)'],
                      [[r['board'], r['layer'], r['victim'], r['aggressor'], r['len'], r['gap_med'], r['Cm_pF'], r['mid_peak_V'], r['tau_ns'], r['base_mV']] for r in R['analog_victims']]))
    T.append('\n## Transient simulation\n')
    rows = []
    for k, v in R['sim'].items():
        for nm, p in v['probes'].items():
            rows.append([k, v['r_src'], v['tr_ns'], nm, p['overshoot_V'], p['undershoot_after_V'], p['ringback_margin_V'], p['t50_ns'], p['t_vih_ns'], p['rise_10_90_ns']])
    T.append(md_table(['Case', 'Rsrc (Ohm)', 'tr (ns)', 'Probe', 'Overshoot (V)', 'Ring-down after peak (V)', 'Ring-back margin above VIH (V)', 't50 (ns)', 't at VIH (ns)', '10-90 % (ns)'], rows))
    T.append('\n## SPI read timing (master samples MISO half a period after the launching SCK edge)\n')
    T.append(md_table(['f (MHz)', 'Case', 'T/2 (ns)', 'SCK out', 'SCK flight', 'tv(SO)', 'MISO flight', 'ESP in', 'ESP setup', 'Used (ns)', 'Margin (ns)'],
                      [[r['f_MHz'], r['case'], r['half_period_ns'], r['sck_out'], r['sck_flight'], r['tv_so'], r['miso_flight'], r['esp_in'], r['esp_setup'], r['used_ns'], r['margin_ns']] for r in R['timing']['master_read']]))
    T.append(f"\nfmax from the budget: best {R['timing']['fmax_MHz']['best']} MHz, worst {R['timing']['fmax_MHz']['worst']} MHz\n")
    T.append(md_table(['f (MHz)', 'SDI setup margin (ns)', 'SDI hold margin (ns)', 'MOSI-SCK skew (ns)', 'CS-SCK skew (ns)'],
                      [[r['f_MHz'], r['sdi_setup_margin'], r['sdi_hold_margin'], r['skew_mosi_ns'], r['skew_cs_ns']] for r in R['timing']['slave_input']]))
    T.append('\n## Power\n')
    P = R['power']
    T.append('```\n' + json.dumps({k: P[k] for k in ('25C', '85C')}, indent=1) + '\n```')
    T.append('\n```\n' + json.dumps({k: P[k] for k in ('carrier_V3_branches', 'decoupling', 'df40', 'i2c')}, indent=1) + '\n```')
    T.append('\n## Assumptions\n')
    T.append(md_table(['Name', 'Value'], [[k, v] for k, v in ASSUME.items()]))
    (OUT / 'tables.md').write_text('\n'.join(T) + '\n', encoding='utf-8', newline='\n')
    print('wrote', OUT / 'results.json', OUT / 'tables.md', 'and figures')


if __name__ == '__main__':
    main()
