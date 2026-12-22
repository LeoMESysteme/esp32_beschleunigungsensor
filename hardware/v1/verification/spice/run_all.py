"""SPICE checks of the V1 carrier analog and interface circuits with the KiCad 8.0.9 ngspice DLL.

Run from the repository root:

    .venv/Scripts/python.exe hardware/v1/verification/spice/run_all.py

Writes the nominal netlists to netlists/, the SVG figures to figures/ and all numbers to
results.json (all in this folder). ../spice.md explains circuits, models and results.
Part values and nets follow hardware/v1/tools/gen.py (read-only source of truth).
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ngspice import NgSpice  # noqa: E402
import svgplot  # noqa: E402

NET = HERE / "netlists"
FIG = HERE / "figures"
NET.mkdir(exist_ok=True)
FIG.mkdir(exist_ok=True)
MODELS = (HERE / "models.lib").as_posix()
ng = NgSpice()
R = {}  # results

VDD = 3.3                      # XIAO 3V3 nominal
VIH_K, VIL_K = 0.75, 0.25      # ESP32-S3 datasheet v2.2, Table 5-4, p. 65
TEMPS = (-40, 25, 85)
RNG = np.random.default_rng(20261221)

# MMBT3904 model with spread. BF scaling 0.30..1.0 maps the model's hFE(1 mA) of 133
# to 76 at the low end (model_check; datasheet minimum 70 at 1 mA). IS scaling 0.5..2 is +-18 mV of VBE.
BJT = ("IS={is_:.4g} XTI=3 EG=1.11 VAF=74.03 BF={bf:.4g} NE=1.259 ISE=6.734f IKF=66.78m "
       "XTB=1.5 BR=0.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=0.3085 VJC=0.75 FC=0.5 "
       "CJE=4.493p MJE=0.2593 VJE=0.75 TR=239.5n TF=301.2p ITF=0.4 VTF=4 XTF=2 RB=10")


def bjt(name="QX", bf_s=1.0, is_s=1.0):
    return f".model {name} NPN(" + BJT.format(is_=6.734e-15 * is_s, bf=416.4 * bf_s) + ")"


def save(name, text):
    text = text.replace(MODELS, "../models.lib")   # the saved netlists run on any PC
    (NET / name).write_text(text + "\n", encoding="utf-8", newline="\n")


def cross(t, y, level, rising, after=-np.inf):
    """First time after `after` where y crosses level in the given direction (interpolated)."""
    s = y - level
    idx = np.where((s[:-1] < 0) & (s[1:] >= 0))[0] if rising else np.where((s[:-1] > 0) & (s[1:] <= 0))[0]
    idx = idx[t[idx] >= after]
    if not len(idx):
        return math.nan
    i = idx[0]
    return t[i] + (level - y[i]) * (t[i + 1] - t[i]) / (y[i + 1] - y[i])


# ---------------------------------------------------------------- 0. model check
def model_check():
    out = {}
    hfe = {}
    for ic in (0.1e-3, 1e-3, 10e-3):
        r = ng.run(f""".title hfe
.include {MODELS}
Vc c 0 1
Vb b 0 0.7
Q1 c b 0 MMBT3904
.dc Vb 0.4 0.9 0.0002
.end""")
        icv, ibv = -r["vc#branch"], -r["vb#branch"]
        i = np.argmin(abs(icv - ic))
        hfe[f"{ic*1e3:g} mA"] = round(float(icv[i] / ibv[i]), 1)
    out["hFE_at_VCE_1V"] = hfe
    r = ng.run(f""".title sat
.include {MODELS}
Vcc vcc 0 10
Rc vcc c 1k
Ib 0 b 1m
Q1 c b 0 MMBT3904
.op
.end""")
    # IC = (10 - VCE)/1k ~ 10 mA with IB = 1 mA
    out["VCEsat_10mA_1mA"] = round(float(r["c"][0]), 3)
    out["VBEsat_10mA_1mA"] = round(float(r["b"][0]), 3)
    # Storage time with the data sheet test circuit (MMBT3904LT1/D p. 2, Figure 2):
    # VCC 3 V, 275 ohm, 10 k base resistor, +10.9 V to -9.1 V step: IB1 = IB2 ~ 1 mA, IC ~ 10 mA.
    net = f""".title ts
.include {MODELS}
Vcc vcc 0 3
Rc vcc c 275
Vin in 0 PULSE(-9.1 10.9 0 1n 1n 2u 4u)
Rb in b 10k
Q1 c b 0 MMBT3904
Cs c 0 4p
.tran 0.5n 4.5u
.end"""
    r = ng.run(net)
    t, vc, vin = r["time"], r["c"], r["in"]
    t_off = cross(t, vin, 0.9, False, after=1e-6)
    vlow = vc[(t > 1.5e-6) & (t < 2e-6)].mean()
    ts = cross(t, vc, vlow + 0.1 * (3 - vlow), True, after=t_off) - t_off
    out["ts_ns_datasheet_circuit"] = round(ts * 1e9, 1)
    out["datasheet_limits"] = {"hFE": "40 min at 0.1 mA, 70 min at 1 mA, 100-300 at 10 mA",
                               "VCEsat": "0.2 V max", "VBEsat": "0.65-0.85 V", "ts": "200 ns max"}
    # BF range used for the spread: hFE(1 mA) at the lowest BF scale
    r = ng.run(f""".title hfelow
.include {MODELS}
{bjt('QL', 0.30)}
Vc c 0 1
Vb b 0 0.7
Q1 c b 0 QL
.dc Vb 0.4 0.9 0.0002
.end""")
    icv, ibv = -r["vc#branch"], -r["vb#branch"]
    i = np.argmin(abs(icv - 1e-3))
    j = np.argmin(abs(icv - 10e-3))
    out["spread_low_corner_hFE"] = {"1 mA": round(float(icv[i] / ibv[i]), 1),
                                    "10 mA": round(float(icv[j] / ibv[j]), 1)}
    R["model_check"] = out
    print("model check", out)


# ---------------------------------------------------------------- 1. speed input stage
# Track A per gen.py: J3_3 -R23 0R- PULSE_A -R17 10k- MID_A -R18 10k- BASE_A, R19 10k and
# C6 100p to GND, Q1 MMBT3904 (E to GND, C = RPM_A), R20 10k from V3, RPM_A to XIAO D0.
# Open-collector option (DNP): R21 4k7 from ENC_RAW to PU_A, D2 1N4148W anode PU_A,
# cathode PULSE_A. D5 PESD24VS1UA from J3_3 to GND. Track B (R26-R29, C8, Q2, D6, R30, D8)
# has the same values; RPM_B also runs through R33 0R to the shared IRQ net on D1.
def stage(p=None, oc=False, tvs=True, model="QX", track="A"):
    p = dict(dict(r17=10e3, r18=10e3, r19=10e3, r20=10e3, c6=100e-12, crpm=3e-12, v3=VDD,
                  enc=5.0), **(p or {}))
    if track == "B":
        p["crpm"] = 6e-12   # extra copper of R33, the IRQ net and its open bridges (assumed)
    lines = [
        f"* speed input stage, track {track} (values from gen.py)",
        f"V3 v3 0 {p['v3']}",
        "R23 j3 pulse 1m",
        f"R17 pulse mid {p['r17']}",
        "Cmid mid 0 0.5p",
        f"R18 mid base {p['r18']}",
        f"R19 base 0 {p['r19']}",
        f"C6 base 0 {p['c6']}",
        f"Q1 rpm base 0 {model}",
        f"R20 v3 rpm {p['r20']}",
        f"Ctrace rpm 0 {p['crpm']}",
        "XU1 rpm ESPIN",
    ]
    if tvs:
        lines.append("XD5 j3 0 PESD24VS1UA")
    if oc:
        lines += [f"Venc enc 0 {p['enc']}", "R21 enc pu 4.7k", "D2 pu pulse D1N4148"]
    return "\n".join(lines)


def spread_samples(n):
    """Monte Carlo set: resistors +-1 % uniform, BF and IS spread, V3 +-5 %, plus the corners."""
    s = []
    for _ in range(n):
        s.append(dict(r17=10e3 * RNG.uniform(0.99, 1.01), r18=10e3 * RNG.uniform(0.99, 1.01),
                      r19=10e3 * RNG.uniform(0.99, 1.01), r20=10e3 * RNG.uniform(0.99, 1.01),
                      bf=RNG.uniform(0.30, 1.0), is_=math.exp(RNG.uniform(math.log(0.5), math.log(2))),
                      v3=VDD * RNG.uniform(0.95, 1.05)))
    for hi in (True, False):   # explicit extreme corners for the threshold
        s.append(dict(r17=10.1e3 if hi else 9.9e3, r18=10.1e3 if hi else 9.9e3,
                      r19=9.9e3 if hi else 10.1e3, r20=10.1e3 if hi else 9.9e3,
                      bf=0.30 if hi else 1.0, is_=0.5 if hi else 2.0, v3=VDD * (0.95 if hi else 1.05)))
    return s


def dc_thresholds(r, v3):
    vin, rpm = r["v-sweep"], r["rpm"]
    vih, vil = VIH_K * v3, VIL_K * v3
    # Input low limit: highest input with RPM still >= VIH (GPIO reads high = input low).
    il = vin[np.where(rpm >= vih)[0][-1]] if (rpm >= vih).any() else math.nan
    ih = vin[np.where(rpm <= vil)[0][0]] if (rpm <= vil).any() else math.nan
    mid = vin[np.argmin(abs(rpm - v3 / 2))]
    return float(il), float(ih), float(mid)


def speed_dc():
    out = {}
    nominal = {}
    curves = {}
    for T in TEMPS:
        net = f""".title speed input DC transfer T={T}
.include {MODELS}
{bjt()}
{stage()}
Vin j3 0 0
.options temp={T} tnom=25
.dc Vin 0 6 0.002
.end"""
        if T == 25:
            save("speed_dc.cir", net)
        r = ng.run(net)
        nominal[T] = dc_thresholds(r, VDD)
        curves[T] = (r["v-sweep"], r["rpm"], r["base"])
    samples = spread_samples(300)
    mc = {T: [] for T in TEMPS}
    env = {T: [] for T in TEMPS}
    for T in TEMPS:
        for s in samples:
            net = f""".title mc
.include {MODELS}
{bjt('QX', s['bf'], s['is_'])}
{stage(dict(r17=s['r17'], r18=s['r18'], r19=s['r19'], r20=s['r20'], v3=s['v3']))}
Vin j3 0 0
.options temp={T} tnom=25
.dc Vin 0 6 0.005
.end"""
            r = ng.run(net)
            mc[T].append(dc_thresholds(r, s["v3"]))
            env[T].append(np.interp(np.arange(0, 6.0001, 0.005), r["v-sweep"], r["rpm"] / s["v3"]))
    tab = {}
    for T in TEMPS:
        a = np.array(mc[T])
        tab[T] = dict(nominal=[round(v, 3) for v in nominal[T]],
                      input_low_max=dict(min=round(float(np.nanmin(a[:, 0])), 3), max=round(float(np.nanmax(a[:, 0])), 3)),
                      input_high_min=dict(min=round(float(np.nanmin(a[:, 1])), 3), max=round(float(np.nanmax(a[:, 1])), 3)),
                      midpoint=dict(min=round(float(np.nanmin(a[:, 2])), 3), max=round(float(np.nanmax(a[:, 2])), 3)))
    allv = np.array([v for T in TEMPS for v in mc[T]])
    out["per_temperature"] = tab
    out["worst"] = dict(input_low_max=round(float(np.nanmin(allv[:, 0])), 3),
                        input_high_min=round(float(np.nanmax(allv[:, 1])), 3))
    out["mc_runs_per_temperature"] = len(samples)
    R["speed_dc"] = out
    print("speed dc", json.dumps(out, indent=1))
    # figure
    x = np.arange(0, 6.0001, 0.005)
    cols = {-40: "#257de0", 25: "#00b894", 85: "#f47230"}
    series, bands = [], []
    for T in TEMPS:
        e = np.array(env[T]) * VDD
        bands.append((x, e.min(axis=0), e.max(axis=0), cols[T]))
        v, rpm, _ = curves[T]
        series.append(dict(x=v, y=rpm, label=f"{T} °C nominal", colour=cols[T]))
    svgplot.panels(FIG / "speed_dc_transfer.svg", "Speed input A/B: DC transfer J3 input to RPM (GPIO)",
                   "Input voltage at J3 contact 3 or 4 (V)",
                   [dict(series=series, bands=bands, ylabel="RPM_A at XIAO D0 (V)", ylim=(-0.1, 3.6),
                         hlines=[(VIH_K * VDD, "VIH 0.75·VDD = 2.48 V"), (VIL_K * VDD, "VIL 0.25·VDD = 0.83 V")])],
                   xlim=(0, 4), subtitle="Shaded: Monte Carlo envelope (300 runs + 2 corners, R ±1 %, hFE and VBE spread, V3 ±5 %), "
                                         "RPM scaled to 3.3 V",
                   desc=f"Simulated. The input voltage at which the GPIO changes falls with temperature: midpoint {nominal[-40][2]:.2f} V at -40 °C, "
                        f"{nominal[25][2]:.2f} V at 25 °C and {nominal[85][2]:.2f} V at 85 °C. Over all parts and temperatures an input is only surely "
                        f"low below {out['worst']['input_low_max']:.3f} V and surely high above {out['worst']['input_high_min']:.3f} V.")
    return samples


def speed_levels(samples):
    """DC operating points for the assumed sensor types, all spread samples, all temperatures.
    Criterion: input high -> RPM <= VIL, input low -> RPM >= VIH."""
    cases = {
        "3.3 V push-pull (VOH >= 2.9 V, VOL <= 0.4 V)": dict(hi=2.9, lo=0.4),
        "RS-422 driver used single-ended (VOH >= 2.5 V, VOL <= 0.5 V)": dict(hi=2.5, lo=0.5),
        "5 V push-pull (VOH >= 4.0 V, VOL <= 0.5 V)": dict(hi=4.0, lo=0.5),
        "24 V HTL push-pull (VOH >= 20 V, VOL <= 2.0 V)": dict(hi=20.0, lo=2.0),
        "Open collector, R21/D2 to ENC_RAW 5 V (4.4-5.25 V), VCEsat <= 0.5 V": dict(oc=True, enc=(4.4, 5.25), lo=0.5),
        "Open collector, R21/D2 to ENC_RAW 3.3 V via R32 (3.13-3.47 V), VCEsat <= 0.5 V": dict(oc=True, enc=(3.135, 3.465), lo=0.5),
    }
    out = {}
    for name, c in cases.items():
        worst_hi, worst_lo, pulse_hi = -1, 99, 99
        for T in TEMPS:
            for s in samples[-2:] + samples[:60]:
                p = dict(r17=s["r17"], r18=s["r18"], r19=s["r19"], r20=s["r20"], v3=s["v3"])
                for state in ("hi", "lo"):
                    if c.get("oc"):
                        for enc in c["enc"]:
                            p["enc"] = enc
                            src = "Rsens j3 0 1e9" if state == "hi" else f"Vsat j3 0 {c['lo']}"
                            r = ng.run(f""".title lv
.include {MODELS}
{bjt('QX', s['bf'], s['is_'])}
{stage(p, oc=True)}
{src}
.options temp={T}
.op
.end""")
                            rpm = float(r["rpm"][0]) / s["v3"]
                            if state == "hi":
                                worst_hi = max(worst_hi, rpm)
                                pulse_hi = min(pulse_hi, float(r["pulse"][0]))
                            else:
                                worst_lo = min(worst_lo, rpm)
                    else:
                        r = ng.run(f""".title lv
.include {MODELS}
{bjt('QX', s['bf'], s['is_'])}
{stage(p)}
Vin j3 0 {c[state]}
.options temp={T}
.op
.end""")
                        rpm = float(r["rpm"][0]) / s["v3"]
                        if state == "hi":
                            worst_hi = max(worst_hi, rpm)
                        else:
                            worst_lo = min(worst_lo, rpm)
        ok = worst_hi <= VIL_K and worst_lo >= VIH_K
        out[name] = dict(rpm_when_input_high_max_xVDD=round(worst_hi, 3),
                         rpm_when_input_low_min_xVDD=round(worst_lo, 3),
                         pass_=bool(ok))
        if c.get("oc"):
            out[name]["pulse_high_level_min_V"] = round(pulse_hi, 3)
        print(name, out[name])
    R["speed_levels"] = out


# ---------------------------------------------------------------- 2. speed transient
# Assumed sources (sensor type unknown, see ../spice.md): push-pull with 50 ohm output
# resistance, 100 ns edges and a 5 m cable lumped as 500 pF at J3; open collector as a
# 20 ohm switch with the R21/D2 pull-up option fitted, same cable.
SENSORS = {
    "pp33": dict(label="3.3 V push-pull", hi=3.3),
    "pp5": dict(label="5 V push-pull", hi=5.0),
    "htl24": dict(label="24 V HTL push-pull", hi=24.0),
    "oc5": dict(label="Open collector, 4k7 + D2 to 5 V", oc=True, enc=5.0),
    "oc5min": dict(label="Open collector, 4k7 + D2 to 4.4 V", oc=True, enc=4.4),
}
CABLE = 500e-12


def tran_net(sens, freq, duty, T=25, bf=1.0, is_=1.0, track="A"):
    per = 1 / freq
    pw = duty * per
    td = 2e-6
    s = SENSORS[sens]
    if s.get("oc"):
        src = ("Vctl ctl 0 PULSE(3 0 {td} 10n 10n {pw} {per})\n"
               "S1 j3 0 ctl 0 SWM\n.model SWM SW(RON=20 ROFF=1e9 VT=1.5 VH=0.1)").format(td=td, pw=pw, per=per)
        p = dict(enc=s["enc"])
    else:
        src = f"Vsrc src 0 PULSE(0 {s['hi']} {td} 100n 100n {pw - 100e-9} {per})\nRs src j3 50"
        p = {}
    tstop = td + 3 * per
    step = min(per / 4000, 20e-9)
    return f""".title speed transient {s['label']} {freq/1e3:g} kHz duty {duty} T={T}
.include {MODELS}
{bjt('QX', bf, is_)}
{stage(p, oc=bool(s.get('oc')), track=track)}
{src}
Ccable j3 0 {CABLE}
.options temp={T} tnom=25
.tran {step} {tstop} 0 {step}
.end""", td, per, pw


def measure(r, td, per, pw, v3=VDD, k=2):
    t, rpm = r["time"], r["rpm"]
    t_on = td + k * per + 50e-9
    t_off = td + k * per + pw + 50e-9
    tf = cross(t, rpm, VIL_K * v3, False, after=t_on - 50e-9) - t_on
    tr = cross(t, rpm, VIH_K * v3, True, after=t_off - 50e-9) - t_off
    return tf, tr


def speed_transient():
    out = {}
    corners = [(25, 1.0, 1.0)] + [(T, bf, i) for T in (-40, 85) for bf in (0.3, 1.0) for i in (0.5, 2.0)]
    setups = [(10e3, 0.5), (20e3, 0.5), (10e3, 0.1)]
    wave = {}
    for sens in SENSORS:
        out[sens] = {}
        for f, d in setups:
            res = []
            for T, bf, i in corners:
                net, td, per, pw = tran_net(sens, f, d, T, bf, i)
                if (T, bf, i) == (25, 1.0, 1.0) and f == 20e3 and d == 0.5:
                    save(f"speed_tran_{sens}_20k.cir", net)
                r = ng.run(net)
                tf, tr = measure(r, td, per, pw)
                res.append((T, bf, i, tf, tr))
                if (T, bf, i) == (25, 1.0, 1.0) and f == 20e3 and d == 0.5:
                    wave[sens] = r
            a = np.array([x[3:] for x in res])
            key = f"{f/1e3:g} kHz, duty {int(d*100)} %"
            nom = res[0]
            dcd = (a[:, 1] - a[:, 0]) * f * 100     # output low time longer than input high time, % of period
            out[sens][key] = dict(
                delay_input_rise_to_gpio_low_us=dict(nominal=round(nom[3] * 1e6, 2), min=round(float(np.nanmin(a[:, 0])) * 1e6, 2), max=round(float(np.nanmax(a[:, 0])) * 1e6, 2)),
                delay_input_fall_to_gpio_high_us=dict(nominal=round(nom[4] * 1e6, 2), min=round(float(np.nanmin(a[:, 1])) * 1e6, 2), max=round(float(np.nanmax(a[:, 1])) * 1e6, 2)),
                duty_distortion_pct_of_period=dict(min=round(float(np.nanmin(dcd)), 2), max=round(float(np.nanmax(dcd)), 2)),
                all_edges_detected=bool(np.all(np.isfinite(a))))
            print(sens, key, out[sens][key])
    # track B: same values, more copper on RPM_B (R33, IRQ net, open bridges)
    for sens in ("pp5", "oc5"):
        net, td, per, pw = tran_net(sens, 20e3, 0.5, track="B")
        tf, tr = measure(ng.run(net), td, per, pw)
        out[sens]["track B, 20 kHz, duty 50 %, nominal"] = dict(delay_input_rise_to_gpio_low_us=round(tf * 1e6, 2),
                                                                 delay_input_fall_to_gpio_high_us=round(tr * 1e6, 2))
    R["speed_transient"] = out
    # figure: 20 kHz waveforms for 5 V push-pull and open collector
    plots = []
    for sens in ("pp5", "oc5", "htl24"):
        r = wave[sens]
        t = r["time"] * 1e6
        plots.append(dict(series=[dict(x=t, y=r["pulse"], label="PULSE_A (J3 side)", colour="#8a8a8a"),
                                  dict(x=t, y=r["base"] * 4, label="BASE_A × 4", colour="#6a4ce2"),
                                  dict(x=t, y=r["rpm"], label="RPM_A (GPIO)", colour="#257de0", width=2.2)],
                          ylabel=SENSORS[sens]["label"] + " (V)",
                          ylim=(-0.3, 5.6 if sens != "htl24" else 25),
                          hlines=[(VIH_K * VDD, "VIH"), (VIL_K * VDD, "VIL")] if sens != "htl24"
                          else [(VIH_K * VDD, ""), (VIL_K * VDD, "")]))
    svgplot.panels(FIG / "speed_transient_20k.svg", "Speed input A: 20 kHz, 50 % duty, 25 °C, nominal parts",
                   "Time (µs)", plots, panel_h=170,
                   subtitle="Source 50 Ω push-pull or 20 Ω open collector, 500 pF cable at J3; GPIO: 2 pF + 50 nA + 3 pF trace",
                   desc="Simulated. The GPIO is low while the input is high. With push-pull sensors it follows within 1 µs. With an open-collector sensor "
                        "the input rises slowly through 4.7 kΩ, so the GPIO falls about 2.4 µs late, while its rising edge stays fast.")


def speed_noise():
    """No hysteresis: slow open-collector edge (4k7 + D2 to 5 V, 500 pF cable) with a ground
    potential difference between sensor and node (sine), count GPIO transitions per input edge.
    The ESP32-S3 data sheet gives no input hysteresis, so a transition is a crossing of VDD/2."""
    out = {}
    wave = None
    for cab, fn in ((CABLE, 100e3), (CABLE, 1e6), (3e-9, 100e3), (3e-9, 1e6)):
        for amp in (0.0, 0.05, 0.1, 0.2, 0.4):
            net = f""".title speed input noise immunity, {amp} V at {fn:g} Hz
.include {MODELS}
{bjt()}
{stage(dict(enc=5.0), oc=True)}
Vn gs 0 SIN(0 {amp} {fn})
Vctl ctl 0 PULSE(3 0 5u 10n 10n 50u 100u)
S1 j3 gs ctl 0 SWM
.model SWM SW(RON=20 ROFF=1e9 VT=1.5 VH=0.1)
Ccable j3 gs {cab}
.tran 5n 100u 0 5n
.end"""
            if fn == 1e6 and amp == 0.2 and cab == CABLE:
                save("speed_noise.cir", net)
            r = ng.run(net)
            t, rpm = r["time"], r["rpm"]
            lvl = rpm > VDD / 2
            n_rise_edge = int(np.sum(np.diff(lvl[(t > 4e-6) & (t < 54e-6)].astype(int)) != 0))
            n_fall_edge = int(np.sum(np.diff(lvl[(t > 54e-6) & (t < 100e-6)].astype(int)) != 0))
            out[f"{cab*1e12:g} pF cable, {amp*1e3:g} mV at {fn/1e3:g} kHz"] = dict(gpio_transitions_on_input_rise=n_rise_edge,
                                                           gpio_transitions_on_input_fall=n_fall_edge)
            if fn == 100e3 and amp == 0.2 and cab == 3e-9:
                wave = r
    R["speed_noise"] = out
    print("noise", json.dumps(out, indent=1))
    t = wave["time"] * 1e6
    svgplot.panels(FIG / "speed_noise.svg", "Speed input A: no hysteresis, open-collector edge on 3 nF cable with 200 mV / 100 kHz ground noise",
                   "Time (µs)",
                   [dict(series=[dict(x=t, y=wave["pulse"], label="PULSE_A", colour="#8a8a8a"),
                                 dict(x=t, y=wave["rpm"], label="RPM_A (GPIO)", colour="#257de0", width=2)],
                         ylabel="Voltage (V)", hlines=[(VDD / 2, "VDD/2")])],
                   xlim=(0, 100), panel_h=220,
                   subtitle="4k7 + D2 to 5 V, 3 nF (about 30 m) cable, 25 °C, nominal parts; noise between sensor ground and node ground",
                   desc="Simulated. The slow input edge carries a visible 100 kHz ripple, but the GPIO changes only once per input edge.")


# ---------------------------------------------------------------- 3. abuse cases
def abuse():
    out = {}
    # 3a DC input from -30 V to +35 V through 10 ohm (stiff source plus cable) with sense sources.
    def dc_net(tvs=True, rs=10):
        return f""".title speed input DC abuse sweep
.include {MODELS}
{bjt()}
V3 v3 0 {VDD}
Vin src 0 0
Rs src j3 {rs}
{"Vtvs j3 tk 0" if tvs else ""}
{"XD5 tk 0 PESD24VS1UA" if tvs else ""}
R23 j3 pulse 1m
Vr17 pulse p2 0
R17 p2 mid 10k
R18 mid base 10k
R19 base 0 10k
C6 base 0 100p
Vb base bq 0
Q1 rpm bq 0 QX
R20 v3 rpm 10k
XU1 rpm ESPIN
.dc Vin -30 35 0.01
.end"""
    net = dc_net()
    save("speed_abuse_dc.cir", net)
    r = ng.run(net)
    v = r["v-sweep"]
    itvs, i17, ib, vj = -r["vtvs#branch"] * -1, r["vr17#branch"], r["vb#branch"], r["j3"]
    itvs = r["vtvs#branch"]
    pts = {}
    for vin in (5, 24, 26.4, 28.8, 30, 35, -5, -24, -30):
        k = np.argmin(abs(v - vin))
        pts[f"{vin:g} V"] = dict(I_TVS_mA=round(float(itvs[k]) * 1e3, 3), P_TVS_W=round(float(itvs[k] * vj[k]), 3),
                                 V_J3=round(float(vj[k]), 2), I_R17_mA=round(float(i17[k]) * 1e3, 3),
                                 P_R17_mW=round(float(i17[k] ** 2 * 10e3 * 1e3), 2),
                                 I_base_mA=round(float(ib[k]) * 1e3, 3), V_base=round(float(r["base"][k]), 3),
                                 RPM=round(float(r["rpm"][k]), 3))
    out["dc_sweep_10ohm_source"] = pts
    # current-limited source (typical short-circuit-protected sensor output): 30 V, 50 mA limit
    for vin, ilim in ((30, 0.05), (-24, 0.05)):
        rr = ng.run(f""".title clim
.include {MODELS}
{bjt()}
V3 v3 0 {VDD}
Vsrc src 0 {vin}
Bl src j3 I = {ilim}*tanh((v(src)-v(j3))/(10*{ilim}))
Vtvs j3 tk 0
XD5 tk 0 PESD24VS1UA
R17 j3 mid 10k
R18 mid base 10k
R19 base 0 10k
Q1 rpm base 0 QX
R20 v3 rpm 10k
.op
.end""")
        out[f"current_limited_{vin}V_{int(ilim*1e3)}mA"] = dict(I_TVS_mA=round(float(rr["vtvs#branch"][0]) * 1e3, 1),
                                                                 V_J3=round(float(rr["j3"][0]), 2),
                                                                 P_TVS_W=round(float(rr["vtvs#branch"][0] * rr["j3"][0]), 3))
    # reverse polarity without the TVS (D5 not fitted, or failed open): base reverse voltage
    r2 = ng.run(dc_net(tvs=False))
    k = np.argmin(abs(r2["v-sweep"] + 24))
    out["reverse_24V_without_TVS"] = dict(V_base=round(float(r2["base"][k]), 2), VEBO_rating=-6.0,
                                          note="GP model has no B-E breakdown; voltage shown is the divider value")
    fig_x = v
    svgplot.panels(FIG / "speed_abuse_dc.svg", "Speed input A: DC overvoltage and reverse polarity at J3 (10 Ω source)",
                   "Source voltage (V)",
                   [dict(series=[dict(x=fig_x, y=itvs * 1e3, label="I(D5) mA", colour="#d63031")],
                         ylabel="TVS current (mA)", ylim=(-3000, 600), hlines=[(0, "")], vlines=[(24, "24 V"), (26.5, "VBR min", 3)]),
                    dict(series=[dict(x=fig_x, y=i17 * 1e3, label="I(R17) mA", colour="#257de0"),
                                 dict(x=fig_x, y=ib * 1e3, label="I(base) mA", colour="#6a4ce2")],
                         ylabel="Stage current (mA)", vlines=[(24, "24 V")])],
                   xlim=(-30, 35), panel_h=190,
                   desc=f"Simulated. The TVS diode D5 carries no current at 24 V, starts at 26.5 V and takes {pts['30 V']['I_TVS_mA']:.0f} mA at 30 V. "
                        f"With reversed polarity it conducts {-pts['-24 V']['I_TVS_mA'] / 1e3:.1f} A at -24 V. The transistor stage behind it stays below 1.6 mA.")

    # 3b 8/20 us surge current into J3 (IEC 61000-4-5 waveform shape), 1 A and 3 A (IPPM).
    tau = 3.911e-6
    surge = {}
    waves = {}
    for ip in (1.0, 3.0):
        net = f""".title 8/20 us surge into J3 contact 3, {ip} A
.include {MODELS}
{bjt()}
V3 v3 0 {VDD}
Bsurge 0 j3 I = {ip}*pow(time/(3*{tau}),3)*exp(3-time/{tau})
Vtvs j3 tk 0
XD5 tk 0 PESD24VS1UA
R23 j3 pulse 1m
Vr17 pulse p2 0
R17 p2 mid 10k
R18 mid base 10k
R19 base 0 10k
C6 base 0 100p
Q1 rpm base 0 QX
R20 v3 rpm 10k
XU1 rpm ESPIN
.tran 20n 80u
.end"""
        if ip == 3.0:
            save("speed_surge_8_20.cir", net)
        r = ng.run(net)
        t = r["time"]
        e17 = float(np.trapezoid(r["vr17#branch"] ** 2 * 10e3, t))
        surge[f"{ip:g} A"] = dict(V_J3_peak=round(float(r["j3"].max()), 1), I_R17_peak_mA=round(float(r["vr17#branch"].max()) * 1e3, 2),
                                  V_base_peak=round(float(r["base"].max()), 3), E_R17_uJ=round(e17 * 1e6, 2),
                                  RPM_min=round(float(r["rpm"].min()), 3),
                                  datasheet_VCL_max=36 if ip == 1 else 70)
        waves[ip] = r
    out["surge_8_20us"] = surge
    r = waves[3.0]
    t = r["time"] * 1e6
    svgplot.panels(FIG / "speed_surge_8_20.svg", "Speed input A: 8/20 µs surge of 3 A (PESD24VS1UA IPPM) into J3",
                   "Time (µs)",
                   [dict(series=[dict(x=t, y=r["j3"], label="V(J3) clamp", colour="#d63031"),
                                 dict(x=waves[1.0]["time"] * 1e6, y=waves[1.0]["j3"], label="V(J3) at 1 A", colour="#f47230", dash="5 3")],
                         ylabel="Voltage (V)", ylim=(-2, 76), hlines=[(70, "VCL max 70 V at 3 A"), (36, "VCL max 36 V at 1 A")]),
                    dict(series=[dict(x=t, y=r["vr17#branch"] * 1e3, label="I(R17) mA", colour="#257de0"),
                                 dict(x=t, y=r["base"], label="V(BASE_A) V", colour="#6a4ce2")],
                         ylabel="mA / V")], panel_h=170,
                   desc=f"Simulated. The TVS model clamps J3 at {surge['1 A']['V_J3_peak']} V for 1 A and {surge['3 A']['V_J3_peak']} V for 3 A, the data sheet allows "
                        f"up to 36 V and 70 V. Behind it R17 carries at most {surge['3 A']['I_R17_peak_mA']} mA and the base stays near 0.7 V.")

    # 3c ESD, IEC 61000-4-2 contact 8 kV approximated by 150 pF / 330 ohm, 5 nH lead to the TVS.
    esd = {}
    for kv in (8,):
        net = f""".title ESD {kv} kV contact into J3 contact 3 (150 pF / 330 ohm)
.include {MODELS}
{bjt()}
V3 v3 0 {VDD}
Cesd hv 0 150p IC={kv*1000}
Sesd hv a ctl 0 SWE
.model SWE SW(RON=0.1 ROFF=1e12 VT=0.5 VH=0.1)
Vctl ctl 0 PULSE(0 1 1n 0.8n 0.8n 1 2)
Resd a b 330
Lesd b j3 5n
Cpad j3 0 1p
* TVS at the connector pin with 1 nH package/via inductance; 3 nH trace to R23/R17
Ltvs j3 tk0 1n
Vtvs tk0 tk 0
XD5 tk 0 PESD24VS1UA_TLP
Ltr j3 j3b 3n
Cpad2 j3b 0 1p
R23 j3b pulse 1m
Vr17 pulse p2 0
R17 p2 mid 10k
R18 mid base 10k
R19 base 0 10k
C6 base 0 100p
Q1 rpm base 0 QX
R20 v3 rpm 10k
XU1 rpm ESPIN
.tran 0.02n 300n UIC
.end"""
        save("speed_esd_8kV.cir", net)
        r = ng.run(net)
        esd[f"{kv} kV contact"] = dict(I_TVS_peak_A=round(float(r["vtvs#branch"].max()), 2), V_J3_peak=round(float(r["j3"].max()), 1),
                                       V_PULSE_peak=round(float(r["pulse"].max()), 1),
                                       V_TVS_die_peak=round(float(r["tk"].max()), 1),
                                       I_R17_peak_mA=round(float(r["vr17#branch"].max()) * 1e3, 2),
                                       V_base_peak=round(float(r["base"].max()), 3), RPM_min=round(float(r["rpm"].min()), 2))
        t = r["time"] * 1e9
        svgplot.panels(FIG / "speed_esd_8kV.svg", "Speed input A: 8 kV contact discharge (150 pF / 330 Ω) into J3",
                       "Time (ns)",
                       [dict(series=[dict(x=t, y=r["j3"], label="V(J3 pin)", colour="#d63031"),
                                     dict(x=t, y=r["tk"], label="V(TVS die)", colour="#f47230"),
                                     dict(x=t, y=r["pulse"], label="V(PULSE_A)", colour="#8a8a8a", dash="4 3")], ylabel="Voltage (V)"),
                        dict(series=[dict(x=t, y=r["vtvs#branch"], label="I(D5) A", colour="#f47230")], ylabel="TVS current (A)"),
                        dict(series=[dict(x=t, y=r["vr17#branch"] * 1e3, label="I(R17) mA", colour="#257de0"),
                                     dict(x=t, y=r["base"], label="V(BASE_A) V", colour="#6a4ce2")], ylabel="mA / V")],
                       panel_h=140, xlim=(0, 100), subtitle="150 pF / 330 Ω with 5 nH lead, TLP resistance; ringing on the 1 pF pad nodes is a lumped-model artefact",
                       desc="Simulated. The TVS takes nearly the whole discharge current, {I_TVS_peak_A:.0f} A at the peak. R17 passes at most {I_R17_peak_mA:.0f} mA for "
                            "nanoseconds and the transistor base stays below 0.8 V.".format(**esd[f"{kv} kV contact"]))
    out["esd"] = esd

    # 3d open input (J3 contact unconnected) at 85 C with worst-case leakage
    op = {}
    for T in (-40, 85):
        r = ng.run(f""".title open input
.include {MODELS}
{bjt()}
{stage()}
Rleak j3 0 1e12
* Q1 ICBO is not in the model (ISC=0); worst-case collector-base leakage injected into the base:
* ICEX 50 nA max at 25 C (MMBT3904LT1/D p. 2), doubled every 10 K -> 3.2 uA at 85 C (pessimistic)
Icbo rpm base {50e-9 * 2 ** ((T - 25) / 10):.4g}
.options temp={T}
.op
.end""")
        op[f"{T} C"] = dict(V_base=round(float(r["base"][0]), 4), RPM=round(float(r["rpm"][0]), 3))
    out["open_input"] = op

    # 3e back-powering: node unpowered (V3 rail held near 0 V by the unpowered XIAO, modelled
    # as 100 ohm), sensor still drives 24 V into J3.
    bp = {}
    for vin in (5.0, 24.0):
        r = ng.run(f""".title back power
.include {MODELS}
{bjt()}
Rrail v3 0 100
Vin j3 0 {vin}
XD5 j3 0 PESD24VS1UA
R23 j3 pulse 1m
R17 pulse mid 10k
R18 mid base 10k
R19 base 0 10k
Q1 rpm base 0 QX
Vr20 v3 r20a 0
R20 r20a rpm 10k
XU1 rpm ESPIN
.op
.end""")
        bp[f"{vin:g} V into J3, V3 unpowered"] = dict(V_RPM=round(float(r["rpm"][0]), 4),
                                                     I_into_V3_uA=round(float(-r["vr20#branch"][0]) * 1e6, 3),
                                                     V3=round(float(r["v3"][0]), 5))
    out["back_power"] = bp
    R["abuse"] = out
    print("abuse", json.dumps(out, indent=1))


# ---------------------------------------------------------------- 4. I2C
def i2c():
    out = {}
    waves = {}
    for rp in (4.7e3, 2.2e3):
        for cb in (25e-12, 50e-12, 100e-12, 200e-12, 400e-12):
            net = f""".title I2C SDA/SCL rise and fall, Rp={rp:g}, Cb={cb*1e12:g} pF
* R12/R13 4k7 to V3 (gen.py). Open-drain driver as a 25 ohm switch. Cb lumps pins, traces,
* J1/J2 stubs and the load card (assumption, see ../spice.md).
Vdd vdd 0 {VDD}
Rp vdd sda {rp}
Cb sda 0 {cb}
S1 sda 0 ctl 0 SWD
.model SWD SW(RON=25 ROFF=1e10 VT=0.5 VH=0.05)
Vctl ctl 0 PULSE(1 0 0.2u 2n 2n 6u 12u)
.tran 1n 7u
.end"""
            if rp == 4.7e3 and cb == 100e-12:
                save("i2c_rise.cir", net)
            r = ng.run(net)
            t, v = r["time"], r["sda"]
            t30r = cross(t, v, 0.3 * VDD, True, after=0.1e-6)
            t70r = cross(t, v, 0.7 * VDD, True, after=0.1e-6)
            t75r = cross(t, v, 0.75 * VDD, True, after=0.1e-6)
            t70f = cross(t, v, 0.7 * VDD, False, after=6.1e-6)
            t30f = cross(t, v, 0.3 * VDD, False, after=6.1e-6)
            tr = (t70r - t30r) * 1e9
            tf = (t30f - t70f) * 1e9
            key = f"Rp {rp/1e3:g}k, Cb {cb*1e12:g} pF"
            out[key] = dict(tr_30_70_ns=round(tr, 1), tf_70_30_ns=round(tf, 1),
                            t_release_to_ESP32_VIH_ns=round((t75r - 0.2e-6) * 1e9, 1),
                            standard_mode_pass=bool(tr <= 1000 and tf <= 300),
                            fast_mode_pass=bool(tr <= 300 and tf <= 300))
            if rp == 4.7e3:
                waves[cb] = r
    out["Cb_limit_for_fast_mode_with_4k7_pF"] = round(300e-9 / (0.8473 * 4.7e3) * 1e12, 1)
    out["Cb_limit_for_standard_mode_with_4k7_pF"] = round(1000e-9 / (0.8473 * 4.7e3) * 1e12, 1)
    # R3 back-power case: load card I2C device supplied from VMEAS (J2 pin 12) instead of VLOG,
    # VMEAS off and held by the TPS22919 QOD (24 ohm). Card ESD diode SDA -> its VDD.
    r = ng.run(f""".title I2C held low through an unpowered load card
Vdd v3 0 {VDD}
R12 v3 sda 4.7k
Dclamp sda vmeas DESD
.model DESD D(IS=1e-14 N=1.05 RS=5)
Rqod vmeas 0 24
C3 vmeas 0 1u
Rcard vmeas 0 10k
.op
.end""")
    out["unpowered_card_on_VMEAS"] = dict(V_SDA=round(float(r["sda"][0]), 3), V_VMEAS=round(float(r["vmeas"][0]), 4),
                                          ESP32_VIL_max=round(VIL_K * VDD, 3))
    R["i2c"] = out
    print("i2c", json.dumps(out, indent=1))
    series = []
    for i, cb in enumerate((25e-12, 50e-12, 100e-12, 200e-12, 400e-12)):
        r = waves[cb]
        series.append(dict(x=(r["time"] - 0.2e-6) * 1e9, y=r["sda"], label=f"{cb*1e12:g} pF", colour=svgplot.COLOURS[i]))
    svgplot.panels(FIG / "i2c_rise.svg", "I²C SDA/SCL release with R12/R13 = 4k7 to 3.3 V", "Time after release (ns)",
                   [dict(series=series, ylabel="Bus voltage (V)", ylim=(-0.1, 3.5),
                         hlines=[(0.7 * VDD, "70 %"), (0.3 * VDD, "30 %"), (0.75 * VDD, "ESP32 VIH 75 %")],
                         vlines=[(300, "Fm tr 300 ns"), (1000, "Sm tr 1000 ns")])],
                   xlim=(-100, 2400), subtitle="Rise time 30-70 % against the I²C limits for 100 kHz (1000 ns) and 400 kHz (300 ns)",
                   desc=f"Simulated. More bus capacitance slows the rise. With 4.7 kΩ the 300 ns limit of 400 kHz is met up to "
                        f"{out['Cb_limit_for_fast_mode_with_4k7_pF']:.0f} pF, the 1000 ns limit of 100 kHz up to {out['Cb_limit_for_standard_mode_with_4k7_pF']:.0f} pF.")


# ---------------------------------------------------------------- 5. supplies
def switch_block(name, vin, vout, en_time, sr, ron):
    """TPS22919 behaviour: controlled output ramp (slew rate from the data sheet), RON in
    series, input current equal to output current."""
    return f"""B{name} {name}x 0 V = min(v({vin}), {sr}*max(time-{en_time},0))
V{name}s {name}x {name}y 0
R{name}on {name}y {vout} {ron}
B{name}in {vin} 0 I = i(V{name}s)"""


def supply():
    out = {}
    # 5a U3 (VMEAS) and U4 (ENC_RAW) turn-on
    net = f""".title TPS22919 turn-on: U3 V3->VMEAS and U4 V5->ENC_RAW
* XIAO 3V3 and 5V outputs as ideal sources with 0.1 ohm (assumed); local capacitors from gen.py.
V3src v3s 0 {VDD}
R3src v3s v3 0.1
C7 v3 0 4.7u
C2 v3 0 1u
C1 v3 0 100n
{switch_block('u3', 'v3', 'swm', '100u', 2.7e3, 0.2)}
C3 swm 0 1u
R3 swm vmeas 1m
Ccard vmeas 0 10u
Rcard vmeas 0 165
V5src v5s 0 5.0
R5src v5s vbus 0.1
R5 vbus v5 1m
R31 v5 vine 1m
C4 vine 0 1u
{switch_block('u4', 'vine', 'swe', '100u', 3.2e3, 0.15)}
C5 swe 0 1u
R4 swe encraw 1m
Csens encraw 0 1u
Rsens encraw 0 167
.tran 1u 2.5m
.end"""
    save("supply_turnon.cir", net)
    r = ng.run(net)
    t = r["time"]
    i3 = r["vu3s#branch"]
    i4 = r["vu4s#branch"]
    def rise(v, final):
        return (cross(t, v, 0.9 * final, True) - cross(t, v, 0.1 * final, True)) * 1e6
    out["U3_VMEAS"] = dict(inrush_peak_mA=round(float(i3.max()) * 1e3, 1), V3_min=round(float(r["v3"].min()), 4),
                           V3_dip_mV=round((VDD - float(r["v3"].min()) - 0.1 * 0) * 1e3, 2),
                           rise_10_90_us=round(rise(r["vmeas"], float(r["vmeas"][-1])), 0),
                           VMEAS_final=round(float(r["vmeas"][-1]), 4),
                           assumptions="load card 10 uF + 20 mA; XIAO 3V3 0.1 ohm")
    out["U4_ENC_RAW"] = dict(inrush_peak_mA=round(float(i4.max()) * 1e3, 1), V5_min=round(float(r["v5"].min()), 4),
                             rise_10_90_us=round(rise(r["encraw"], float(r["encraw"][-1])), 0),
                             ENC_RAW_final=round(float(r["encraw"][-1]), 4),
                             assumptions="sensor 1 uF + 30 mA; VBUS 5.0 V with 0.1 ohm")
    svgplot.panels(FIG / "supply_turnon.svg", "Switched supplies: TPS22919 turn-on (U3 VMEAS, U4 ENC_RAW)", "Time (ms)",
                   [dict(series=[dict(x=t * 1e3, y=r["vmeas"], label="VMEAS", colour="#257de0"),
                                 dict(x=t * 1e3, y=r["encraw"], label="ENC_RAW", colour="#f47230"),
                                 dict(x=t * 1e3, y=r["v3"], label="V3", colour="#00b894", dash="4 3")],
                         ylabel="Voltage (V)"),
                    dict(series=[dict(x=t * 1e3, y=i3 * 1e3, label="I(U3)", colour="#257de0"),
                                 dict(x=t * 1e3, y=i4 * 1e3, label="I(U4)", colour="#f47230")],
                         ylabel="Switch current (mA)")], panel_h=170,
                   subtitle="Slew rate 2.7 mV/µs (3.6 V) and 3.2 mV/µs (5 V) from the TPS22919 data sheet; load assumptions in spice.md",
                   desc=f"Simulated. Both switched supplies rise as a ramp of 1 to 1.3 ms. The switch current peaks at {out['U3_VMEAS']['inrush_peak_mA']} mA for VMEAS and "
                        f"{out['U4_ENC_RAW']['inrush_peak_mA']} mA for ENC_RAW, and the 3.3 V rail V3 stays flat.")
    # QOD turn-off of VMEAS: 24 ohm internal discharge from QOD to GND
    r = ng.run(f""".title VMEAS turn-off with QOD
C3 vmeas 0 11u IC={VDD}
Rqod vmeas 0 24
Rcard vmeas 0 165
.tran 1u 2m UIC
.end""")
    tq = r["time"]
    out["U3_VMEAS_off_fall_90_10_us"] = round((cross(tq, r["vmeas"], 0.1 * VDD, False) - cross(tq, r["vmeas"], 0.9 * VDD, False)) * 1e6, 0)
    # 5b TPS22919 ON pin: R1/R2 2k7 against the TCA9536 port state
    en = {}
    for label, src in (("TCA9536 input, 100k pull-up -20 % (80k)", f"Vt p 0 {VDD}\nRpu p en 80k"),
                       ("TCA9536 input, worst-case pull-up current 100 uA", "Ipu 0 en 100u"),
                       ("TCA9536 output high, 2.6 V min at 8 mA (VOH spec)", "Vt p 0 2.6\nRo p en 50")):
        rr = ng.run(f""".title EN divider
{src}
R1 en 0 {2.7e3*1.01}
.op
.end""")
        en[label] = round(float(rr["en"][0]), 3)
    out["EN_pin_V"] = en
    out["EN_limits"] = dict(TPS22919_VIL_max=0.35, TPS22919_VIH_min=1.0)
    # 5c vibration board supply filter: V3 -R2 4R7- VS, C1/C2 100n, C3 1u, IIS3DWB load
    net = f""".title Vibration board VS filter (R2 4R7, C1 C2 100n, C3 1u)
Vin v3 0 DC {VDD} AC 1
R2 v3 vs 4.7
C1 vs c1a 100n
Rc1 c1a c1b 20m
Lc1 c1b 0 0.6n
C2 vs c2a 100n
Rc2 c2a c2b 20m
Lc2 c2b 0 0.6n
* C3 1 uF X5R derated to 0.7 uF at 3.3 V DC bias (assumption)
C3 vs c3a 0.7u
Rc3 c3a c3b 10m
Lc3 c3b 0 0.6n
Rload vs 0 {VDD/1.3e-3}
.ac dec 50 10 100meg
.end"""
    save("vibration_vs_filter.cir", net)
    r = ng.run(net)
    f = r["frequency"]
    vs = r["vs"]
    mag = np.abs(vs) if np.iscomplexobj(vs) else np.abs(vs)
    out_f = {}
    for fx in (1e3, 10e3, 100e3, 1e6, 10e6):
        k = np.argmin(abs(f - fx))
        out_f[f"{fx:g} Hz"] = round(20 * math.log10(float(mag[k])), 1)
    out["VS_filter_gain_dB"] = out_f
    out["VS_filter_corner_Hz"] = round(float(f[np.argmin(abs(20 * np.log10(mag) + 3))]), 0)
    out["VS_dc_drop_mV_at_1.3mA"] = round(4.7 * 1.3e-3 * 1e3, 2)
    out["VS_filter_peaking_dB"] = round(float(20 * np.log10(mag.max())), 2)
    svgplot.panels(FIG / "vibration_vs_filter.svg", "Vibration board: V3 to VS supply filter (R2 4R7, C1/C2 100 nF, C3 1 µF)",
                   "Frequency (Hz)",
                   [dict(series=[dict(x=f, y=20 * np.log10(mag), label="|VS/V3|", colour="#257de0")],
                         ylabel="Gain (dB)", hlines=[(-3, "-3 dB")])], xlog=True, panel_h=230,
                   desc=f"Simulated. The filter passes slow changes and attenuates above its corner at {out['VS_filter_corner_Hz'] / 1e3:.0f} kHz: "
                        f"{-out_f['1e+06 Hz']} dB at 1 MHz. Above 10 MHz the inductance of the capacitors limits the attenuation.")
    R["supply"] = out
    print("supply", json.dumps(out, indent=1))


if __name__ == "__main__":
    model_check()
    smp = speed_dc()
    speed_levels(smp)
    speed_transient()
    speed_noise()
    abuse()
    i2c()
    supply()
    (HERE / "results.json").write_text(json.dumps(R, indent=1), encoding="utf-8", newline="\n")
