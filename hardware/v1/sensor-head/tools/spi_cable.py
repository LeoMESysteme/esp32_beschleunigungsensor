"""Signal, supply and ESD calculations of the sensor head with the 0.30 m cable.

Uses the routed carrier copper and the solver of verification/si (analyse.py, rev-a-boards.json) and adds
the cable cross-section (own 2D field solution, coupled lines), the head copper, D1, RN1 and the sensor.
Writes verification/spi-cable.json and verification/waveforms.svg.
Usage: .venv\\Scripts\\python.exe hardware/v1/sensor-head/tools/spi_cable.py
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEAD, SI = HERE.parent, HERE.parents[1] / 'verification' / 'si'
sys.path[:0] = [str(HERE), str(SI)]
sys.argv = [sys.argv[0], '--rev-a']   # analyse.py picks the Rev A copper with this switch
import numpy as np  # noqa: E402
from scipy.sparse import coo_matrix, identity, lil_matrix  # noqa: E402
from scipy.sparse.linalg import splu  # noqa: E402
import analyse as a  # noqa: E402
import params as P  # noqa: E402

EPS0, C0 = 8.8541878e-12, 299792458.0
BUS = {'SCK': ('SCK', '9', 'R29', '3', ('R23', 'SD_SCK', '3')), 'MOSI': ('MOSI', '11', 'R30', '1', ('R24', 'SD_DI', '5')),
       'CS1': ('HEAD_CS', '4', 'R15', '2', None), 'MISO': ('MISO', '10', 'R14', '5', ('R25', 'SD_DO', '6'))}
CONTACT = {'SCK': 3, 'MOSI': 1, 'CS1': 2, 'MISO': 5}
LENGTH = 300.0          # mm, longest cable allowed
SD_PF, PLUG_PF, ESD_PF, IIS_PF, SDO_PF = 5, 1, .5, a.ASSUME['iis_cin_pF'], 3
CARRIER_R, HEAD_R = 82, 33
copper = json.loads((HEAD / 'verification/check.json').read_text('utf8'))['copper_mm']


# --- 1. Cable cross-section ------------------------------------------------------------------
def cable(er_core=2.3, er_fill=1.6, core=P.CORE_D, order=(1, 2, 3, 4, 5, 6), n=361):
    """Capacitance and inductance matrices of six cores around a filler inside the braid, per metre.

    Assumed, not in the data sheet: core order, core diameter, PP insulation 2.3, mixed filler 1.6, braid 0.1 mm outside
    the cores. Conductor 0 is the braid (reference for the 6 x 6 matrices)."""
    ring = core                      # six equal circles around one of the same size
    shield = 1.5 * core + .1
    h = 2 * (shield + .1) / (n - 1)
    x = np.linspace(-(shield + .1), shield + .1, n)
    X, Y = np.meshgrid(x, x)
    eps, cond = np.full(X.shape, er_fill), np.full(X.shape, -1)
    for k, c in enumerate(order):
        t = k * math.pi / 3
        r = np.hypot(X - ring * math.cos(t), Y - ring * math.sin(t))
        eps[r <= core / 2] = er_core
        cond[r <= P.STRAND_D / 2] = c
    cond[np.hypot(X, Y) >= shield] = 0

    def matrix(e):
        free = cond < 0
        idx = -np.ones(cond.shape, int)
        idx[free] = np.arange(free.sum())
        r_, c_, v_ = [], [], []
        rhs = np.zeros((free.sum(), 7))
        diag = np.zeros(free.sum())
        links = []
        for (s0, s1) in (((slice(None), slice(None, -1)), (slice(None), slice(1, None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None)))):
            w = 2 * e[s0] * e[s1] / (e[s0] + e[s1])
            links.append((idx[s0].ravel(), idx[s1].ravel(), cond[s0].ravel(), cond[s1].ravel(), w.ravel()))
        for i, j, ci, cj, w in links:
            for p, q, cq in ((i, j, cj), (j, i, ci)):
                m = p >= 0
                np.add.at(diag, p[m], w[m])
                both = m & (q >= 0)
                r_.append(p[both]), c_.append(q[both]), v_.append(-w[both])
                edge = m & (q < 0)
                np.add.at(rhs, (p[edge], cq[edge]), w[edge])
        k = np.arange(free.sum())
        A = coo_matrix((np.concatenate(v_ + [diag]), (np.concatenate(r_ + [k]), np.concatenate(c_ + [k]))), shape=(k.size, k.size)).tocsc()
        phi = splu(A).solve(rhs)
        Q = np.zeros((7, 7))
        for i, j, ci, cj, w in links:
            vi = np.where(i[:, None] >= 0, phi[np.maximum(i, 0)], np.eye(7)[np.maximum(ci, 0)])
            vj = np.where(j[:, None] >= 0, phi[np.maximum(j, 0)], np.eye(7)[np.maximum(cj, 0)])
            f = w[:, None] * (vi - vj)
            for c in range(7):
                Q[c] += f[(i < 0) & (ci == c)].sum(0) - f[(j < 0) & (cj == c)].sum(0)
        return EPS0 * Q[1:, 1:]
    C = matrix(eps)
    L = np.linalg.inv(matrix(np.ones_like(eps))) / C0 ** 2
    return C, L


def reduce(C, L, ground=(4, 6), braid_grounded=False):
    """Signals 1, 2, 3, 5 against the supply pair as return. The braid is grounded at one end only, so it carries no
    signal return and is left floating: a conservative choice for inductance and coupling. braid_grounded=True treats it
    as an ideal ground instead, the best case. The real cable lies between the two."""
    g = [i - 1 for i in ground]
    s = [i for i in range(6) if i not in g]
    if braid_grounded:
        Li = L[np.ix_(s, s)] - L[np.ix_(s, g)] @ np.linalg.inv(L[np.ix_(g, g)]) @ L[np.ix_(g, s)]
        return C[np.ix_(s, s)], (Li + Li.T) / 2, [i + 1 for i in s]
    # floating braid: conductor 0 as an extra node with zero total charge
    full = np.zeros((7, 7))
    full[1:, 1:] = C
    full[0, 1:] = -C.sum(0)
    full[1:, 0] = -C.sum(1)
    full[0, 0] = C.sum()
    keep = [i + 1 for i in s]
    Cs = full[np.ix_(keep, keep)] - np.outer(full[keep, 0], full[0, keep]) / full[0, 0]
    # inductance: currents of the signals return through the two ground cores (equal voltage drop, sum of currents zero)
    n = len(g)
    Lss, Lsg, Lgg = L[np.ix_(s, s)], L[np.ix_(s, g)], L[np.ix_(g, g)]
    K = np.zeros((n + 1, n + 1))
    K[:n, :n], K[:n, n], K[n, :n] = Lgg, -1, 1
    rhs = np.vstack([-Lsg.T, -np.ones((1, len(s)))])
    sol = np.linalg.solve(K, rhs)
    Ig, V0 = sol[:n], sol[n]
    Ls = Lss + Lsg @ Ig - V0
    return Cs, (Ls + Ls.T) / 2, [i + 1 for i in s]


# --- 2. Coupled network: carrier copper + four coupled cable lines + head -------------------
FR = a.fs.hammerstad_jensen(.2, P.PCB_T - .09, .035, 4.5)
Z_HEAD = FR[0] if isinstance(FR, (tuple, list)) else 120.0
T_HEAD = 5.9


class Coupled(a.Circuit):
    """a.Circuit with coupling capacitors and mutual inductance in equal sections."""

    def __init__(self):
        super().__init__()
        self.Cm, self.M = [], []

    def cable(self, near, far, C, L, r_mm=.00008, sections=40):
        n, d = len(near), LENGTH / 1000 / sections
        prev = list(near)
        for k in range(sections):
            nxt = list(far) if k == sections - 1 else [f'cab{i}#{k}' for i in range(n)]
            first = len(self.L)
            for i in range(n):
                self.ind(prev[i], nxt[i], L[i, i] * d, r_mm * d * 1000)
                for j in range(n):
                    if j > i:
                        for q in (prev, nxt):
                            self.Cm.append((q[i], q[j], -C[i, j] * d / 2))
                own = C[i].sum() * d / 2
                self.cap(prev[i], own), self.cap(nxt[i], own)
            self.M += [(first + i, first + j, L[i, j] * d) for i in range(n) for j in range(n) if i != j]
            prev = nxt

    def run(self, sources, t_end=50e-9, dt=2e-11):
        """sources: node -> (resistance, voltage function). Trapezoidal rule on C v' + G v + A i = b, L i' = A' v - R i."""
        N, M = len(self.n), len(self.L)
        ix = self.n
        E, F = lil_matrix((N + M, N + M)), lil_matrix((N + M, N + M))
        for k, c in self.C.items():
            E[ix[k], ix[k]] += max(c, 1e-16)
        for p, q, c in self.Cm:
            E[ix[p], ix[p]] += c
            E[ix[q], ix[q]] += c
            E[ix[p], ix[q]] -= c
            E[ix[q], ix[p]] -= c
        for p, q, g in self.G + [(k, None, 1 / r) for k, (r, _) in sources.items()]:
            F[ix[p], ix[p]] += g
            if q is not None:
                F[ix[q], ix[q]] += g
                F[ix[p], ix[q]] -= g
                F[ix[q], ix[p]] -= g
        for k, (p, q, L, R) in enumerate(self.L):
            F[ix[p], N + k] += 1
            F[ix[q], N + k] -= 1
            F[N + k, ix[p]] -= 1
            F[N + k, ix[q]] += 1
            F[N + k, N + k] += R
            E[N + k, N + k] += L
        for i, j, m in self.M:
            E[N + i, N + j] += m
        lu = splu((E + dt / 2 * F).tocsc())
        B = (E - dt / 2 * F).tocsr()
        steps = int(t_end / dt)
        t = np.arange(steps + 1) * dt
        b = np.zeros((N + M, steps + 1))
        for k, (r, f) in sources.items():
            b[ix[k]] += np.array([f(q) for q in t]) / r
        x = np.zeros((N + M, steps + 1))
        x[:, 0] = splu((F + 1e-12 * identity(N + M)).tocsc()).solve(b[:, 0])
        for s in range(steps):
            x[:, s + 1] = lu.solve(B @ x[:, s] + dt / 2 * (b[:, s] + b[:, s + 1]))
        return t, {k: x[i] for k, i in ix.items()}


def network(C, L, order, carrier_r=CARRIER_R):
    c = Coupled()
    near, far = {}, {}
    for sig, (host, pin, res, contact, branch) in BUS.items():
        cpu = a.build_net(c, 'carrier', host, 'cpu' + sig, {})
        port = a.build_net(c, 'carrier', 'SENSOR_' + contact, 'port' + sig, {})
        c.line('ESP' + sig, cpu['U1', pin], a.ASSUME['xiao_internal_mm'], a.ASSUME['xiao_z0'], 6.5, sec_mm=3)
        c.cap('ESP' + sig, a.DS['esp_cin_pF'] * 1e-12)
        c.res(cpu[res, '1'], port[res, '2'], .01 if sig == 'MISO' else carrier_r)
        if branch:
            r, sdn, sp = branch
            sd = a.build_net(c, 'carrier', sdn, 'sd' + sig, {('U7', sp): SD_PF * 1e-12})
            i, j = ('2', '1') if sig == 'MISO' else ('1', '2')
            c.res(cpu[r, i], sd[r, j], 33)
        if sig == 'CS1':
            c.res(port['R31', '2'], None, 10000)
        near[CONTACT[sig]] = port['P4', contact]
        c.cap(near[CONTACT[sig]], (PLUG_PF + ESD_PF) * 1e-12)
        pad, clamp, pinn = 'PAD' + sig, 'D1' + sig, 'IC' + sig
        far[CONTACT[sig]] = pad
        c.cap(pad, .3e-12)
        n1, n2 = {'SCK': ('SCK', 'SPC'), 'MOSI': ('MOSI', 'SDI'), 'CS1': ('CS', 'CS_U'), 'MISO': ('MISO', 'SDO')}[sig]
        c.line(pad, clamp, copper[n1], Z_HEAD, T_HEAD, sec_mm=2)
        c.cap(clamp, ESD_PF * 1e-12)
        c.res(clamp, 'RN' + sig, HEAD_R)
        c.line('RN' + sig, pinn, copper[n2], Z_HEAD, T_HEAD, sec_mm=2)
        c.cap(pinn, (SDO_PF if sig == 'MISO' else IIS_PF) * 1e-12)
    c.cable([near[k] for k in order], [far[k] for k in order], C, L)
    return c


def ramp(tr, up=True, t0=2e-9):
    d = tr / .8 * 1e-9
    return lambda t: a.VDD * (min(1, max(0, (t - t0) / d)) if up else 1 - min(1, max(0, (t - t0) / d)))


def solve(net, active, tr_esp, r_esp, up=True, quiet=0.0):
    src = {}
    for sig in BUS:
        node, r = ('ICMISO', a.ASSUME['iis_rout_ohm']) if sig == 'MISO' else ('ESP' + sig, r_esp)
        tr = a.ASSUME['iis_tr_ns'] if sig == 'MISO' else tr_esp
        src[node] = (r, ramp(tr, up) if sig in active else (lambda t: quiet))
    return net.run(src)


def edge(t, v, tr, vih, vil):
    """Rising edge: delay from the driver's 50 % point, overshoot, ring-back and monotony in the threshold band."""
    t50 = 2 + tr / 1.6
    first = lambda lim: float(t[np.argmax(v >= lim)] * 1e9 - t50)  # noqa: E731
    top = int(np.argmax(v >= vih))
    return {'t_vil_ns': round(first(vil), 2), 't50_ns': round(first(a.VDD / 2), 2), 't_vih_ns': round(first(vih), 2),
            'rise_10_90_ns': round(first(.9 * a.VDD) - first(.1 * a.VDD), 2), 'overshoot_V': round(float(v.max() - a.VDD), 3),
            'undefined_level_ns': round(first(vih) - first(vil), 2), 'falls_back_V': round(float((np.maximum.accumulate(v[:top + 1]) - v[:top + 1]).max()), 3),
            'ringback_above_VIH_V': round(float(v[top + int(.5e-9 / (t[1] - t[0])):].min() - vih), 3)}


def main():
    nom, fast = (a.ASSUME['esp_tr_nom_ns'], a.ASSUME['esp_rout_drv2_ohm']), (a.ASSUME['esp_tr_fast_ns'], a.ASSUME['esp_rout_drv3_ohm'])
    C, L = cable()
    Cs, Ls, order = reduce(C, L)
    z = [math.sqrt(Ls[i, i] / Cs[i, i]) for i in range(4)]
    td = [math.sqrt(Ls[i, i] * Cs[i, i]) * 1e9 for i in range(4)]
    # supply loop: contact 6 out, contact 4 back
    e = np.zeros(6)
    e[5], e[3] = 1, -1
    L_loop = float(e @ L @ e) * LENGTH / 1000
    out = {'cable': {'signals': order, 'C_pF_per_m': np.round(Cs * 1e12, 1).tolist(), 'L_nH_per_m': np.round(Ls * 1e9, 0).tolist(), 'Z_ohm': np.round(z, 0).tolist(),
                     'delay_ns_per_m': np.round(td, 2).tolist(), 'supply_loop_nH': round(L_loop * 1e9, 0), 'head_trace_Z_ohm': round(float(Z_HEAD), 0)}}
    vih, vil = .7 * a.VDD, .3 * a.VDD
    evih, evil = a.DS['esp_vih'] * a.VDD, a.DS['esp_vil'] * a.VDD
    net = network(Cs, Ls, order)
    waves, edges = {}, {}
    for name, (tr, r) in (('nom', nom), ('fast', fast)):
        for sig in ('SCK', 'MOSI', 'CS1'):
            t, v = solve(net, [sig], tr, r)
            edges[f'{sig} {name}'] = edge(t, v['IC' + sig], tr, vih, vil)
            waves[f'{sig} {name}'] = (t, v['ESP' + sig], v['IC' + sig])
    t, v = solve(net, ['MISO'], *nom)
    edges['MISO'] = edge(t, v['ESPMISO'], a.ASSUME['iis_tr_ns'], evih, evil)
    waves['MISO'] = (t, v['ICMISO'], v['ESPMISO'])
    out['edges'] = edges
    # Crosstalk with the edges that really coincide in mode 0. The victim is static and low.
    # MOSI changes with the falling SCK edge, MISO up to 50 ns later, the rising SCK edge stands alone.
    xt = {}
    orders = {'number order': (1, 2, 3, 4, 5, 6), 'SCK between MOSI and MISO': (1, 3, 5, 4, 2, 6), 'SCK between GND and 3V3': (4, 3, 6, 1, 2, 5)}
    for oname, o in orders.items():
        for braid in (False, True):
            Ci, Li, od = reduce(*cable(order=o), braid_grounded=braid)
            n2 = network(Ci, Li, od)
            worst = {}
            for aggr in ('SCK', 'MOSI', 'MISO'):
                t, v = solve(n2, [aggr], *nom)
                for victim, node, lim in (('SCK', 'ICSCK', vil), ('CS1', 'ICCS1', vil), ('MISO', 'ESPMISO', evil)):
                    if victim != aggr and not (victim == 'MISO' and aggr == 'MOSI'):
                        pk = round(float(np.abs(v[node]).max()), 2)
                        if pk > worst.get(victim, (0,))[0]:
                            worst[victim] = (pk, aggr, round(lim, 2))
            xt[f'{oname}, braid {"ideal ground" if braid else "floating"}'] = {k: {'peak_V': w[0], 'from': w[1], 'limit_V': w[2]} for k, w in worst.items()}
    out['crosstalk'] = xt
    # Carrier series resistor against this cable
    sweep = {}
    for rc in (82, 56, 47, 33):
        n2 = network(Cs, Ls, order, rc)
        for name, drv in (('nom', nom), ('fast', fast)):
            t, v = solve(n2, ['SCK'], *drv)
            q = edge(t, v['ICSCK'], drv[0], vih, vil)
            sweep[f'{rc} Ohm {name}'] = {k: q[k] for k in ('t_vih_ns', 'undefined_level_ns', 'falls_back_V', 'overshoot_V', 'ringback_above_VIH_V')}
    out['carrier_resistor'] = sweep
    # Timing, mode 0: SDO starts on the falling edge, the master samples on the next rising edge
    timing = []
    for f in (1, 4, 5, 10):
        for case, (o, i, su) in {'ideal controller': (0, 0, 0), 'slow controller': (5, 25, 5)}.items():
            used = o + edges['SCK nom']['t_vih_ns'] + a.DS['iis_tv_so'] + edges['MISO']['t_vih_ns'] + i + su
            timing.append({'MHz': f, 'case': case, 'half_period_ns': 500 / f, 'used_ns': round(used, 1), 'read_margin_ns': round(500 / f - used, 1)})
    # The S3 has no usable input delay in IDF 6.0.2, so only the clock sets the reserve
    burst = (1 + 64 * 7) * 8                 # address and 64 FIFO words, every 2.4 ms at 26,667 samples per second
    out['bus_load_percent'] = {f'{f} MHz': round(100 * burst / (f * 1e6) / (64 / 26667)) for f in (4, 5, 10)}
    skew = edges['MOSI nom']['t50_ns'] - edges['SCK nom']['t50_ns']
    out['timing'] = timing
    out['highest_clock_MHz'] = {k: round(500 / next(q['used_ns'] for q in timing if q['case'] == k), 2) for k in ('ideal controller', 'slow controller')}
    out['write_margin_ns'] = {f'{f} MHz': {'setup': round(500 / f - abs(skew) - a.DS['iis_tsu_si'], 1), 'hold': round(500 / f - abs(skew) - a.DS['iis_th_si'], 1)} for f in (1, 4, 5, 10)}
    # Impedance spread: the core geometry is assumed
    spread = {}
    for label, kw in (('thin core 1.10', dict(core=1.10)), ('thick core 1.35', dict(core=1.35)), ('dense filler 2.3', dict(er_fill=2.3))):
        Ci, Li, od = reduce(*cable(**kw))
        n2 = network(Ci, Li, od)
        t, v = solve(n2, ['SCK'], *nom)
        s = edge(t, v['ICSCK'], nom[0], vih, vil)
        t, v = solve(n2, ['MISO'], *nom)
        m = edge(t, v['ESPMISO'], a.ASSUME['iis_tr_ns'], evih, evil)
        spread[label] = {'Z_SCK_ohm': round(math.sqrt(Li[2, 2] / Ci[2, 2])), 'SCK overshoot_V': s['overshoot_V'], 'read margin 5 MHz slow_ns': round(100 - 35 - s['t_vih_ns'] - a.DS['iis_tv_so'] - m['t_vih_ns'], 1)}
    out['spread'] = spread

    # --- 3. Supply: plugging the head into a live 3.3 V, with and without R1 ---------------------
    r_src = .09 + 2 * .3 * .079 + .02        # TPS22919 90 mOhm typ, two cores at 79 Ohm/km, contacts
    supply = {}
    for name, rd in (('without R1', 0.0), ('with R1 4.7 Ohm', 4.7)):
        cap = 1.2e-6 * .85                   # DC bias and tolerance
        dt, i, vc, vmax = 1e-10, 0.0, 0.0, 0.0
        for _ in range(400000):
            i += dt / L_loop * (a.VDD - (r_src + rd) * i - vc)
            vc += dt / cap * i
            vmax = max(vmax, vc)
        z0 = math.sqrt(L_loop / cap)
        supply[name] = {'peak_V': round(vmax, 2), 'damping': round((r_src + rd) / 2 / z0, 2), 'resonance_kHz': round(1e-3 / (2 * math.pi * math.sqrt(L_loop * cap)))}
    small = 1 / (2 * math.pi * math.sqrt(L_loop * .2e-6))
    supply['C1 and C2 alone, no R1'] = {'resonance_kHz': round(small / 1e3), 'damping': round(r_src / 2 / math.sqrt(L_loop / .2e-6), 2)}
    supply['limit_V'] = 4.8
    supply['R1 drop at 1.3 mA, mV'] = 6.1
    supply['corner with R1, kHz'] = round(1e-3 / (2 * math.pi * 4.7 * 1.2e-6), 1)
    q = LENGTH / 1000 * Cs[3, 3] * a.VDD + 10e-12 * a.VDD
    supply['dip per SDO edge, mV'] = round(q / 1.2e-6 * 1e3, 2)
    out['supply'] = supply

    # --- 4. ESD on the open plug, IEC 61000-4-2 contact 8 kV: 30 A peak, 16 A at 30 ns ---------------
    esd = {}
    for amp, when in ((30, 'peak'), (16, '30 ns')):
        v = 10 + .8 * (amp - 1)              # TPD4E05U06: 10 V at 1 A TLP, 0.8 Ohm dynamic
        esd[when] = {'line_A': amp, 'clamp_V': round(v, 1), 'sensor pin through 33 Ohm, A': round((v - 4.0) / 33, 2)}
    esd['sensor rating, HBM 2 kV peak current, A'] = round(2000 / 1500, 2)
    esd['supply: charge 150 pF x 8 kV into 1.2 uF, V'] = round(150e-12 * 8000 / 1.2e-6, 2)
    # Inductance from the ground pads of D1 to the plane adds to the clamp voltage while the current rises (0.8 ns)
    via = lambda d: .2 * P.PCB_T * (math.log(4 * P.PCB_T / d) + 1)                       # nH  # noqa: E731
    strip = lambda w, n: .2 * n * (math.log(2 * n / w) + .5) if n > w else .3 * n       # nH, flat strip  # noqa: E731
    one = via(.3) + strip(.2, .88)
    paths = (via(.3) + strip(.5, .88), via(.2) + strip(.3, .45))
    for name, nh in (('one via and 0.2 mm track', one), ('two vias, as drawn', 1 / sum(1 / q for q in paths))):
        kick = nh * 30 / .8
        esd[f'rising edge, {name}'] = {'inductance_nH': round(nh, 2), 'added_V': round(kick), 'sensor pin, A, upper bound for about 1 ns': round((10 + .8 * 29 + kick - 4) / 33, 1)}
    # Ground plane to head: solder mask 20 um and glue in series, 124 mm2 of copper (check.json)
    e0, mm2 = 8.854e-12, 124e-6
    cap = e0 * mm2 / (.02e-3 / 3.5 + P.GLUE * 1e-3 / 4)
    esd['board to head'] = {'capacitance_pF': round(cap * 1e12), 'voltage without D3 at 8 kV, V': round(8000 * 150e-12 / (150e-12 + cap), -2),
                            'glue and mask at 20 kV/mm, V': round(20000 * (P.GLUE + .02)), 'D3 SMF4L200CA, clamp at 1.2 A, V': 324,
                            'D3 at 30 A, upper bound, V': round(248 + 30 * (324 - 248) / 1.2)}    # slope of the 10/1000 us pulse, heating included
    # Ungrounded USB adapter: board GND floats at half the mains voltage
    ctotal = cap + 33e-12                    # DS43394 figure 5: about 33 pF for the bidirectional 200 V type
    esd['floating USB supply'] = {'GND to head, 230 V mains, V peak': round(115 * math.sqrt(2)), 'at 253 V mains, V peak': round(126.5 * math.sqrt(2)),
                                  'D3 stand-off, V': 200, 'current through glue and D3 at 115 V 50 Hz, uA': round(2 * math.pi * 50 * ctotal * 115 * 1e6, 1), 'D3 leakage at 200 V, max uA': 1.0}
    out['esd'] = esd
    (HEAD / 'verification/spi-cable.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf8', newline='\n')
    print(json.dumps(out, indent=1))
    plot(waves, vih, vil)


def plot(waves, vih, vil):
    """Three panels: clock, MOSI and MISO at the driver and at the receiver."""
    W, H, pw, ph, x0, y0 = 1240, 430, 340, 270, 70, 80
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI, Arial, sans-serif"><rect width="{W}" height="{H}" fill="#fff"/>',
         '<text x="70" y="30" font-size="18" font-weight="600" fill="#1c2733">Simulated edges through 0.30 m of cable</text>',
         '<text x="70" y="52" font-size="13" fill="#4a5866">Routed carrier and head copper, coupled cable model, standard pin drive. Shaded: 0.3 to 0.7 VDD_IO, where the level is undefined.</text>']
    for k, (key, title, d, r) in enumerate((('SCK nom', 'SCK', 'ESP32-S3 pin', 'IIS3DWB pin 13'), ('MOSI nom', 'MOSI', 'ESP32-S3 pin', 'IIS3DWB pin 14'), ('MISO', 'MISO', 'IIS3DWB pin 1', 'ESP32-S3 pin'))):
        x = x0 + k * (pw + 50)
        X = lambda t: x + (t - 0) / 20 * pw  # noqa: E731,B023
        Y = lambda v: y0 + ph - (v + .3) / 4.2 * ph  # noqa: E731
        lo, hi = (vil, vih) if key != 'MISO' else (a.DS['esp_vil'] * a.VDD, a.DS['esp_vih'] * a.VDD)
        o.append(f'<rect x="{x}" y="{Y(hi):.1f}" width="{pw}" height="{Y(lo) - Y(hi):.1f}" fill="#eef1f4"/>')
        for v in range(4):
            o.append(f'<line x1="{x}" y1="{Y(v):.1f}" x2="{x + pw}" y2="{Y(v):.1f}" stroke="#d5dbe1" stroke-width="1"/><text x="{x - 8}" y="{Y(v) + 4:.1f}" font-size="12" text-anchor="end" fill="#4a5866">{v}{" V" if v == 3 else ""}</text>')
        for q in range(0, 21, 5):
            o.append(f'<text x="{X(q):.1f}" y="{y0 + ph + 18}" font-size="12" text-anchor="middle" fill="#4a5866">{q}{" ns" if q == 20 else ""}</text>')
        t, vd, vr = waves[key]
        m = t <= 20e-9
        for v, col, wid in ((vd, '#8795a1', 1.6), (vr, '#00807b', 2.4)):
            o.append(f'<polyline fill="none" stroke="{col}" stroke-width="{wid}" points="' + ' '.join(f'{X(p * 1e9):.1f},{Y(q):.1f}' for p, q in zip(t[m][::5], v[m][::5])) + '"/>')
        o.append(f'<text x="{x}" y="{y0 - 6}" font-size="14" font-weight="600" fill="#1c2733">{title}</text>')
        o.append(f'<line x1="{x}" y1="{H - 32}" x2="{x + 22}" y2="{H - 32}" stroke="#8795a1" stroke-width="1.6"/><text x="{x + 28}" y="{H - 28}" font-size="12" fill="#1c2733">{d}</text>'
                 f'<line x1="{x + 150}" y1="{H - 32}" x2="{x + 172}" y2="{H - 32}" stroke="#00807b" stroke-width="2.4"/><text x="{x + 178}" y="{H - 28}" font-size="12" fill="#1c2733">{r}</text>')
    (HEAD / 'verification/waveforms.svg').write_text('\n'.join(o) + '\n</svg>\n', encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
