"""Paired trials. Use the same nuisance realization across fault locations.

Run from this folder. Every table of docs/firmware/order-analysis-design.md
comes from one of the CSV files written here:

    python study.py --background <stage3-quiet60-20261204.xyz>
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import time
import numpy as np
from analysis import analyse, indicators, orders, GEOMETRY
from inputs import load
from signals import impacts, simulate
import tacholess

HERE = Path(__file__).parent
WINDOW = 10.6496    # default cycle window: 106,496 samples at 10 kHz
BASE = dict(seconds=5, rpm=1500, ramp_rpm=900, ppr=12, amplitude=.08,
            slip=.016, jitter_us=20, missing=.003, shaft_g=.02, clock=0)
TALLY = ("trials valid hit_outer hit_inner hit_ball hit_cage wrong_extra healthy_false "
         "healthy_valid mean_step mean_hz_bin degraded healthy_max_db db_outer db_inner "
         "db_ball db_cage speed_error_pct top_reason").split()


def encoder(x, p, ppr, rpm):
    return analyse(x, p, ppr)


def spectrum_constant(x, p, ppr, rpm):
    return analyse(x, tacholess.constant(x, (.68*rpm, 1.35*rpm)), 1)


def spectrum_tracked(x, p, ppr, rpm):
    return analyse(x, tacholess.tracked(x, (.68*rpm, 1.35*rpm)), 1)


def offset(seed):
    """Random position of the first pulse, so no window starts on a pulse."""
    return float(np.random.default_rng([seed, 2]).random())


def tally(background, repeats, method=encoder, **change):
    """Run four faults and a healthy signal per seed. Return the TALLY columns."""
    c = {**BASE, **change}
    hits, scores = [0]*4, [[] for _ in range(4)]
    steps, hz, healthy_db, speed_error = [], [], [], []
    reasons = Counter()
    extra = false = healthy = valid = degraded = 0
    for seed in range(100, 100+repeats):
        for i, order in enumerate([*orders(GEOMETRY).values(), None]):
            try:
                x, p = simulate(order, c["seconds"], c["rpm"]-c["ramp_rpm"]/2,
                                c["rpm"]+c["ramp_rpm"]/2, c["ppr"], seed,
                                slip=c["slip"]*(-1)**seed, jitter_us=c["jitter_us"],
                                missing=c["missing"], background=background,
                                amplitude=c["amplitude"], shaft_g=c["shaft_g"],
                                pulse_offset=offset(seed))
                # A sensor clock that runs fast by this fraction stretches the
                # pulse times as seen on the sample time base.
                p = p*(1+c["clock"])
                r = method(x, p[p <= c["seconds"]], c["ppr"], c["rpm"])
            except ValueError as exc:   # edges crossed or no usable shaft line
                reasons[str(exc)] += 1
                continue
            if not r["spectrum"]:
                reasons[r["quality"]["reason"]] += 1
                continue
            flags = [k["suspect"] for k in r["components"].values()]
            db = [k["score_db"] for k in r["components"].values()]
            degraded += r["quality"]["state"] == "degraded"
            speed_error.append(abs(r["speed_rpm"]/c["rpm"]-1)*100)
            if order is None:
                false += any(flags)
                healthy += 1
                healthy_db.append(max(db))
            else:
                valid += 1
                hits[i] += flags[i]
                scores[i].append(db[i])
                extra += any(flags[:i]+flags[i+1:])
                steps.append(r["spectrum"]["step"])
                hz.append(steps[-1]*r["speed_rpm"]/60)

    def mean(values, digits):
        return round(float(np.mean(values)), digits) if values else ""

    return [4*repeats, valid, *hits, extra, false, healthy, mean(steps, 5), mean(hz, 4),
            degraded, round(max(healthy_db), 1) if healthy_db else "",
            *(round(float(np.median(s)), 1) if s else "" for s in scores),
            mean(speed_error, 3), reasons.most_common(1)[0][0] if reasons else ""]


def table(name, head, rows):
    with open(HERE/name, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(head)
        for row in rows:
            w.writerow(row)


def trials(background, repeats):
    """Detection and false alarms against duration, speed ramp and impact size."""
    head = "seconds ramp_rpm amplitude_g".split() + TALLY
    table("trials.csv", head, (
        [seconds, ramp, amplitude, *tally(background, repeats, seconds=seconds,
                                          ramp_rpm=ramp, amplitude=amplitude)]
        for seconds in (1, 2, 5, WINDOW) for ramp in (0, 900)
        for amplitude in (.01, .02, .04, .08)))


def tach(background, repeats):
    """One pulse fault at a time around BASE."""
    sweeps = dict(jitter_us=(0, 20, 50, 70, 100, 200), missing=(0, .003, .01, .03, .1),
                  slip=(0, .01, .016, .02, .03, .05), clock=(0, .001, .003, .01, .02))
    table("tach.csv", ["factor", "value"] + TALLY, (
        [factor, value, *tally(background, repeats, **{factor: value})]
        for factor, values in sweeps.items() for value in values))


def jitter(background, repeats):
    """Edge timing noise as a share of the pulse interval, for few and many
    intervals in the window. Every interval is checked, so more intervals
    reject a window sooner."""
    rows = []
    for seconds, rpm, pulses in ((WINDOW, 1500, 1), (5, 1500, 12), (WINDOW, 3000, 12)):
        interval = 60e6/(rpm*pulses)
        for percent in (1, 1.5, 2, 3):
            rows.append([seconds, rpm, pulses, round(seconds*rpm/60*pulses), percent,
                         round(interval*percent/100, 1),
                         *tally(background, repeats, seconds=seconds, rpm=rpm, ppr=pulses,
                                ramp_rpm=.3*rpm, jitter_us=interval*percent/100)])
    table("jitter.csv", "seconds rpm ppr intervals jitter_percent jitter_us".split() + TALLY, rows)


def sampling(background, repeats):
    """Constant speed with the abrupt and the band-limited impact model.

    The abrupt model beats against the sample clock at a constant impact rate
    and adds lines that the analysis reports as further components.
    """
    rows = []
    for rpm in (1500, 2000, 2400, 3000):
        for band_limited in (False, True):
            valid = extra = 0
            hits = [0]*3
            for seed in range(100, 100+repeats):
                for i, order in enumerate(list(orders(GEOMETRY).values())[:3]):
                    x, p = simulate(order, 5, rpm, rpm, 1, seed, slip=.016*(-1)**seed,
                                    jitter_us=20, missing=.003, background=background,
                                    amplitude=.08, pulse_offset=offset(seed),
                                    band_limited=band_limited)
                    r = analyse(x, p[p <= 5], 1)
                    if r["spectrum"]:
                        flags = [k["suspect"] for k in r["components"].values()]
                        valid += 1
                        hits[i] += flags[i]
                        extra += any(flags[:i]+flags[i+1:])
            rows.append([rpm, "band_limited" if band_limited else "abrupt", 3*repeats, valid,
                         *hits, extra])
    table("sampling.csv", "rpm impact_model windows valid hit_outer hit_inner hit_ball "
          "wrong_extra".split(), rows)


def min_speed():
    """Valid windows against revolutions in the window, for 20 positions of
    the first pulse. Clean pulses, no fault: only the pulse check is tested."""
    rows = []
    for seconds in (5, WINDOW):
        for revolutions in (16.02, 16.5, 16.98, 17.02, 18.02):
            rpm = revolutions/seconds*60
            for pulses in (1, 12):
                valid = sum(bool(analyse(*simulate(None, seconds, rpm, rpm, pulses, 1,
                                                   pulse_offset=k/20), pulses)["spectrum"])
                            for k in range(20))
                rows.append([seconds, revolutions, round(rpm, 1), pulses, 20, valid])
    table("min_speed.csv", "seconds revolutions rpm ppr windows valid".split(), rows)


def ppr(background, repeats):
    """Pulses per turn against speed. The ramp is 30 % of the mean speed."""
    head = "seconds rpm ramp_rpm ppr".split() + TALLY
    table("ppr.csv", head, (
        [seconds, rpm, ramp*rpm, pulses, *tally(background, repeats, seconds=seconds, rpm=rpm,
                                                ramp_rpm=ramp*rpm, ppr=pulses)]
        for seconds in (5, WINDOW) for rpm in (96, 120, 300, 600, 1500, 3000)
        for ramp in (0, .3) for pulses in (1, 2, 4, 12, 60)))


def fast_ramp(background, repeats):
    """Few pulses per turn while the speed changes by up to 11 % within one turn."""
    head = "seconds rpm ramp_rpm ppr".split() + TALLY
    table("fast_ramp.csv", head, (
        [2, 600, ramp, pulses, *tally(background, repeats, seconds=2, rpm=600, ramp_rpm=ramp,
                                      ppr=pulses)]
        for ramp in (0, 240, 480) for pulses in (1, 2, 4, 12)))


def alternatives(background, repeats):
    """Encoder against two estimates of the shaft angle from the signal itself."""
    head = "method shaft_g seconds ramp_rpm".split() + TALLY
    methods = dict(encoder=encoder, spectrum_constant=spectrum_constant,
                   spectrum_tracked=spectrum_tracked)
    table("tacholess.csv", head, (
        [name, shaft, seconds, ramp, *tally(background, repeats, method, shaft_g=shaft,
                                            seconds=seconds, ramp_rpm=ramp)]
        for name, method in methods.items()
        for shaft in ((.02,) if method is encoder else (.02, .005, .002))
        for seconds in (5, WINDOW) for ramp in (0, 30, 150, 900)))


def healthy(background, repeats):
    """False alarms and the score margin without a fault, on fresh seeds."""
    rows = []
    for seconds in (1, 5, WINDOW):
        best = []
        for seed in range(1000, 1000+25*repeats):
            x, p = simulate(None, seconds, 1050, 1950, 12, seed, jitter_us=20, missing=.003,
                            background=background, pulse_offset=offset(seed))
            r = analyse(x, p, 12)
            if r["spectrum"]:
                best.append(max(c["score_db"] for c in r["components"].values()))
        best = np.array(best)
        rows.append([seconds, 25*repeats, len(best), *(int((best >= db).sum()) for db in (12, 14, 16)),
                     *np.round(np.quantile(best, [.5, .99, 1]), 1)])
    table("healthy.csv", "seconds runs valid over_12_db over_14_db over_16_db median_db "
          "p99_db max_db".split(), rows)


def signatures(background, repeats, groups=(("tuning", 100), ("tuning_2", 300), ("held_out", 500))):
    """Fault signatures and pairs of faults that the other tables do not have.

    The rules of analysis.explain were set on seeds from 100 ("tuning"). Two
    thresholds of the sideband rule were changed after a first look at seeds
    from 300 ("tuning_2"). Seeds from 500 were run once, after the rules were
    final ("held_out"). The seed changes noise and pulse errors. The slip
    keeps its size and takes its sign from the parity of the seed.
    """
    o = orders(GEOMETRY)
    ball, cage = o["BSF"], o["FTF"]
    single = {   # name: (expected suspects, [impacts keywords per fault])
        "inner with load zone 120 deg": ("BPFI", [dict(order=o["BPFI"], zone=(1, 120))]),
        "inner with load zone 180 deg": ("BPFI", [dict(order=o["BPFI"], zone=(1, 180))]),
        "inner with smooth shaft modulation": ("BPFI", [dict(order=o["BPFI"], zone=(1, 360))]),
        "ball with two equal hits per spin": ("BSF", [dict(order=2*ball)]),
        "ball with hits 1 : 0.5": ("BSF", [dict(order=2*ball, hits=(1, .5))]),
        "ball with hits 1 : 0.5 and smooth cage modulation": (
            "BSF", [dict(order=2*ball, hits=(1, .5), zone=(cage, 360))]),
        "ball with hits 1 : 0.5 and load zone 180 deg": (
            "BSF", [dict(order=2*ball, hits=(1, .5), zone=(cage, 180))]),
        "ball with hits 1 : 0.5 and load zone 120 deg": (
            "BSF", [dict(order=2*ball, hits=(1, .5), zone=(cage, 120))]),
        "ball with one hit per spin and load zone 120 deg": ("BSF", [dict(order=ball, zone=(cage, 120))]),
        "cage": ("FTF", [dict(order=cage, gain=2)]),
    }
    pairs = {
        "outer + inner": ("BPFO BPFI", [dict(order=o["BPFO"]), dict(order=o["BPFI"])]),
        "outer + ball": ("BPFO BSF", [dict(order=o["BPFO"]), dict(order=2*ball, hits=(1, .5))]),
        "inner + ball": ("BPFI BSF", [dict(order=o["BPFI"]), dict(order=2*ball, hits=(1, .5))]),
        "outer + cage at twice the size": ("BPFO FTF", [dict(order=o["BPFO"]), dict(order=cage, gain=2)]),
        "inner + cage at twice the size": ("BPFI FTF", [dict(order=o["BPFI"]), dict(order=cage, gain=2)]),
        "ball + cage at twice the size": (
            "BSF FTF", [dict(order=2*ball, hits=(1, .5)), dict(order=cage, gain=2)]),
    }
    slips = {f"{name} with random slip {sigma:g} {'walk' if walk else 'independent'}": (
                 key, [dict(order=order, slip_sigma=sigma, slip_walk=walk)])
             for name, key, order in (("outer", "BPFO", o["BPFO"]), ("ball with two equal hits", "BSF", 2*ball))
             for sigma in (.005, .01, .02) for walk in (True, False)}
    plan = [(single, (.04, .08)), (pairs, (.02, .04)), (slips, (.02, .04))]
    rows = []
    for group, first in groups:
        for cases, amplitudes in plan:
            for name, (expected, faults) in cases.items():
                for amplitude in amplitudes:
                    counts, exact, wrong, valid = Counter(), 0, 0, 0
                    db = {key: [] for key in o}
                    for seed in range(first, first+repeats):
                        x, p = simulate(None, WINDOW, 1050, 1950, 12, seed, jitter_us=20,
                                        missing=.003, background=background,
                                        pulse_offset=offset(seed))
                        for i, fault in enumerate(faults):
                            fault = dict(fault)
                            x = x + impacts(fault.pop("order"), WINDOW, 1050, 1950,
                                            amplitude=amplitude*fault.pop("gain", 1),
                                            slip=(.016, .01)[i]*(-1)**seed, seed=seed+500*i, **fault)
                        r = analyse(x, p, 12)
                        if not r["spectrum"]:
                            continue
                        valid += 1
                        found = [key for key, c in r["components"].items() if c["suspect"]]
                        counts.update(found)
                        exact += found == [key for key in o if key in expected.split()]
                        wrong += any(key not in expected.split() for key in found)
                        for key, c in r["components"].items():
                            db[key].append(c["score_db"])
                    rows.append([group, name, amplitude, expected, repeats, valid,
                                 *(counts[key] for key in o), exact, wrong,
                                 *(round(float(np.median(db[key])), 1) if valid else "" for key in o)])
    table("signatures.csv", "seeds case amplitude_g expected windows valid suspect_outer "
          "suspect_inner suspect_ball suspect_cage exact wrong db_outer db_inner db_ball "
          "db_cage".split(), rows)


GEOMETRIES = {
    "default": GEOMETRY,
    "6205-like": dict(balls=9, ball_mm=7.94, pitch_mm=39, angle_deg=0),
    "13 balls at 25 deg": dict(balls=13, ball_mm=7.5, pitch_mm=38.5, angle_deg=25),
    "inner = outer + 1": dict(balls=8, ball_mm=5, pitch_mm=40, angle_deg=0),
    "inner = outer + 2": dict(balls=10, ball_mm=8, pitch_mm=40, angle_deg=0),
}
# Package R: geometries kept out of the rule selection. The first two were
# used in the first confirmation run (seeds 3000), which failed on 6309-like
# and led to the shaft comb as a rule of its own. The third came with the
# second run (seeds 4000), which led to the fixed shaft spacing. The fourth
# was used only in the final run (seeds 5000).
UNSEEN = {
    "6309-like": dict(balls=8, ball_mm=17.46, pitch_mm=72.5, angle_deg=0),
    "13 balls at 40 deg": dict(balls=13, ball_mm=9.525, pitch_mm=46, angle_deg=40),
    "12 balls at 15 deg": dict(balls=12, ball_mm=7.938, pitch_mm=34, angle_deg=15),
    "6203-like": dict(balls=8, ball_mm=6.747, pitch_mm=28.5, angle_deg=0),
}
SLIP_LIMIT = .025   # the order tolerance of the rules


def drawn_slip(seed, i):
    """Slip of fault i in seed, uniform within the order tolerance."""
    return float(np.random.default_rng([seed, 3, i]).uniform(-SLIP_LIMIT, SLIP_LIMIT))


def geometries(background, repeats, first=700, random_slip=False, shapes=None,
               name="geometries.csv"):
    """Cases from the second review: other bearing geometries, an outer race
    fault modulated at the shaft order, a strong fault beside a weak one, and
    shaft impacts without a bearing fault.

    Seeds from 700 with the fixed slip of the other tables made the review
    (geometries.csv). Package R chose its rules on these and on seeds from
    2000 with random slip (geometries_selection.csv). Two confirmation runs
    on seeds from 3000 and 4000 failed on unseen geometries and led to the
    two changes of the shaft comb (geometries_confirm_first.csv and
    geometries_confirm_second.csv, written by the rules of their time). The
    final run on seeds from 5000 with random slip and a further unseen
    geometry was made once (geometries_confirm.csv)."""
    shapes = shapes or GEOMETRIES

    def fault(key, amplitude, i=0, times=1, **keywords):
        """key names a component, or gives impacts per revolution without slip."""
        def make(o, seed):
            named = isinstance(key, str)
            k = dict(keywords)
            for name in ("zone", "modulation"):
                if name in k and k[name][0] == "cage":
                    k[name] = (o["FTF"], k[name][1])
            slip = 0
            if named:
                slip = drawn_slip(seed, i) if random_slip else (.016, .01)[i]*(-1)**seed
            return impacts(times*o[key] if named else key, WINDOW, 1050, 1950,
                           amplitude=amplitude, slip=slip, seed=seed+500*i, **k)
        return make

    ball = dict(times=2, hits=(1, .5))
    plan = []   # group, geometry, case, expected, [faults], shaft harmonics
    for g in [g for g in shapes if g != "default"]:
        for a in (.02, .04):
            plan += [("geometry", g, f"outer {a} g", "BPFO", [fault("BPFO", a)], ()),
                     ("geometry", g, f"inner {a} g", "BPFI", [fault("BPFI", a)], ()),
                     ("geometry", g, f"ball {a} g", "BSF", [fault("BSF", a, **ball)], ())]
        for a in (.04, .08):
            plan += [("geometry", g, f"inner in a zone of 120 deg {a} g", "BPFI",
                      [fault("BPFI", a, zone=(1, 120))], ()),
                     ("geometry", g, f"inner in a zone of 180 deg {a} g", "BPFI",
                      [fault("BPFI", a, zone=(1, 180))], ()),
                     ("geometry", g, f"ball with smooth cage modulation {a} g", "BSF",
                      [fault("BSF", a, zone=("cage", 360), **ball)], ()),
                     ("geometry", g, f"ball in a zone of 120 deg {a} g", "BSF",
                      [fault("BSF", a, zone=("cage", 120), **ball)], ())]
        plan += [("geometry", g, f"cage {a} g", "FTF", [fault("FTF", a)], ()) for a in (.08, .16)]
    for g in shapes:
        for a in (.04, .08):
            plan += [("outer at shaft order", g, f"outer modulated {depth} with unbalance {a} g",
                      "BPFO", [fault("BPFO", a, modulation=(1, depth))], ((1, .05),))
                     for depth in (.3, .6, 1.0)]
            plan.append(("outer at shaft order", g, f"outer in a rotating zone of 180 deg {a} g",
                         "BPFO", [fault("BPFO", a, zone=(1, 180))], ()))
    for g in [g for g in shapes if g not in ("inner = outer + 1", "inner = outer + 2")]:
        for a1, a2 in ((.08, .02), (.02, .08), (.04, .02), (.02, .04), (.08, .04)):
            plan += [("two faults", g, f"outer {a1} g and ball {a2} g", "BPFO BSF",
                      [fault("BPFO", a1), fault("BSF", a2, 1, **ball)], ()),
                     ("two faults", g, f"outer {a1} g and ball with smooth cage modulation {a2} g",
                      "BPFO BSF",
                      [fault("BPFO", a1), fault("BSF", a2, 1, zone=("cage", 360), **ball)], ())]
    for g in shapes:
        plan.append(("healthy", g, "shaft orders 1 to 6 at 0.05 g", "", [],
                     tuple((h, .05) for h in range(1, 7))))
        for a in (.04, .08):
            plan += [("healthy", g, f"{n} impact{'s' * (n > 1)} per revolution {a} g", "",
                      [fault(float(n), a)], ()) for n in (1, 2)]

    t = np.arange(round(WINDOW*10_000))/10_000
    angle = 2*np.pi*(1050/60*t + (1950-1050)/(60*WINDOW)*t**2/2)
    clean = {}
    for seed in range(first, first+repeats):
        clean[seed] = simulate(None, WINDOW, 1050, 1950, 12, seed, jitter_us=20, missing=.003,
                               background=background, pulse_offset=offset(seed))
    rows = []
    for group, g, case, expected, faults, shaft in plan:
        o = orders(shapes[g])
        counts, valid, exact, wrong, missed = Counter(), 0, 0, 0, 0
        for seed, (x, p) in clean.items():
            for harmonic, amplitude in shaft:
                x = x + amplitude*np.sin(harmonic*angle + harmonic)
            for make in faults:
                x = x + make(o, seed)
            r = analyse(x, p, 12, geometry=shapes[g])
            if not r["spectrum"]:
                continue
            valid += 1
            found = [key for key, c in r["components"].items() if c["suspect"]]
            counts.update(found)
            exact += found == [key for key in o if key in expected.split()]
            wrong += any(key not in expected.split() for key in found)
            missed += any(key not in found for key in expected.split())
        rows.append([group, g, case, expected, repeats, valid, *(counts[key] for key in o),
                     exact, wrong, missed])
    table(name, "group geometry case expected windows valid suspect_outer "
          "suspect_inner suspect_ball suspect_cage exact wrong missed".split(), rows)


def width(amplitude, peak):
    """Half-power width in bins around a peak, with linear interpolation."""
    level, edges = amplitude[peak]/np.sqrt(2), []
    for step in (-1, 1):
        i = peak
        while 0 < i+step < len(amplitude)-1 and amplitude[i+step] >= level:
            i += step
        edges.append(i + step*(amplitude[i]-level)/(amplitude[i]-amplitude[i+step]))
    return edges[1]-edges[0]


def resolution():
    """Width of a clean outer race line with and without angle resampling."""
    rows = []
    order = orders(GEOMETRY)["BPFO"]
    for seconds in (1, 2, 5, WINDOW):
        for ramp in (0, 30, 150, 900):
            x, p = simulate(order, seconds, 1500-ramp/2, 1500+ramp/2, 12, 7, amplitude=.3)
            row = [seconds, ramp]
            for pulses, per_turn in ((p, 12), (np.arange(0, seconds, .04), 1)):
                r = analyse(x, pulses, per_turn)
                e, step = np.array(r["spectrum"]["envelope_g"]), r["spectrum"]["step"]
                near = np.flatnonzero(abs(np.arange(len(e))*step-order) < .9)
                peak = near[np.argmax(e[near])]
                wide = width(e, peak)*step
                row += [round(step, 5), round(wide, 5), round(wide*25, 3), round(float(e[peak]), 5)]
            rows.append(row)
    table("resolution.csv", "seconds ramp_rpm step_order width_order width_hz peak_g "
          "fixed_step_order fixed_width_order fixed_width_hz fixed_peak_g".split(), rows)


def example_files():
    """Yield (name, JSON text) of the committed examples."""
    for i, (name, order) in enumerate([("healthy", None), *orders(GEOMETRY).items(),
                                       ("invalid", None), ("degraded", 3.6), ("load_zone", 3.6)]):
        x, p = simulate(order, 2, 1200, 1800, 12, 42, amplitude=.12)
        p = dict(invalid=[], degraded=np.delete(p, 200)).get(name, p)
        r = analyse(x, p, 12, cycle_number=i+1,
                    load_zone_deg=[300, 60] if name == "load_zone" else None)
        if r["spectrum"]:
            for key in ["raw_g", "envelope_g"]:
                r["spectrum"][key] = [round(a, 9) for a in r["spectrum"][key]]
            # Score the rounded spectrum again, so a reader that recomputes
            # the indicators from the file gets the values in the file.
            again = indicators(r["spectrum"]["envelope_g"], round(1/r["spectrum"]["step"]),
                               {key: c["order"] for key, c in r["components"].items()},
                               r["quality"]["repaired"])
            for key, c in r["components"].items():
                c.update(again[key])
        yield name, json.dumps(r, allow_nan=False, separators=(",", ":"))+"\n"


RULE_CASES = {   # name: (geometry, impacts keywords), one case per rule of package R
    "outer race at the shaft order": (
        dict(balls=8, ball_mm=5, pitch_mm=40, angle_deg=0), dict(key="BPFO", modulation=(1, 1.))),
    "inner race in a load zone, races one order apart": (
        dict(balls=8, ball_mm=5, pitch_mm=40, angle_deg=0), dict(key="BPFI", zone=(1, 180))),
    "rolling element harmonics with cage sidebands": (
        dict(balls=13, ball_mm=7.5, pitch_mm=38.5, angle_deg=25),
        dict(key="BSF", times=2, hits=(1, .5), zone=("FTF", 360))),
    "impacts once per revolution": (dict(balls=10, ball_mm=8, pitch_mm=40, angle_deg=0),
                                    dict(order=1.)),
    "impacts twice per revolution": (dict(balls=10, ball_mm=8, pitch_mm=40, angle_deg=0),
                                     dict(order=2.)),
}


def rule_cases():
    """Envelope spectra and scores of RULE_CASES for the JavaScript mirror
    (tests/test_diagnosis_data.mjs). Spectra are rounded to nine decimals and
    scored again, as in the examples."""
    cases = []
    for name, (geometry, fault) in RULE_CASES.items():
        o, fault = orders(geometry), dict(fault)
        key, times = fault.pop("key", None), fault.pop("times", 1)
        if "zone" in fault and fault["zone"][0] == "FTF":
            fault["zone"] = (o["FTF"], fault["zone"][1])
        x, p = simulate(None, 6, 1100, 1900, 12, 3)
        x = x + impacts(times*o[key] if key else fault.pop("order"), 6, 1100, 1900, amplitude=.3,
                        slip=.012 if key else 0, seed=3, **fault)
        r = analyse(x, p, 12, geometry=geometry)
        envelope = [round(a, 9) for a in r["spectrum"]["envelope_g"]]
        owners = {}
        scores = indicators(envelope, round(1/r["spectrum"]["step"]), o, 0, owners)
        cases.append(dict(name=name, geometry=geometry, step=r["spectrum"]["step"],
                          envelope_g=envelope, components=scores, owners=owners))
    (HERE/"rule_cases.json").write_text(json.dumps(cases, allow_nan=False, separators=(",", ":"))
                                        + "\n", encoding="utf-8", newline="\n")


def examples():
    for name, text in example_files():
        (HERE/"examples"/(name+".json")).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--background", type=Path, help="Full-rate XYZ recording used as noise")
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--only", choices="trials healthy signatures geometries selection confirm rule_cases tach jitter sampling min_speed ppr fast_ramp tacholess resolution examples".split())
    parser.add_argument("--dataset", type=Path, help="Local XYZ or CSV file for a separate evaluation")
    parser.add_argument("--axis", type=int, default=0)
    parser.add_argument("--pulses", type=Path, help="One timestamp in seconds per line")
    parser.add_argument("--ppr", type=int)
    parser.add_argument("--geometry", type=Path)
    args = parser.parse_args()
    if args.dataset:
        x = load(args.dataset, axis=args.axis)
        if args.pulses and args.ppr and args.geometry:
            r = analyse(x, np.loadtxt(args.pulses), args.ppr, json.loads(args.geometry.read_text()))
        else:
            r = dict(samples=len(x), ac_rms_g=float(np.std(x)), reason="Need synchronous pulses, PPR and geometry")
        print(json.dumps(r, allow_nan=False))
    else:
        noise = load(args.background) if args.background else None
        (HERE/"examples").mkdir(exist_ok=True)
        steps = dict(examples=examples, rule_cases=rule_cases, resolution=resolution,
                     trials=lambda: trials(noise, args.repeats),
                     healthy=lambda: healthy(noise, args.repeats),
                     signatures=lambda: signatures(noise, args.repeats),
                     geometries=lambda: geometries(noise, args.repeats),
                     selection=lambda: geometries(noise, args.repeats, 2000, True,
                                                  name="geometries_selection.csv"),
                     confirm=lambda: geometries(noise, args.repeats, 5000, True,
                                                {**GEOMETRIES, **UNSEEN},
                                                "geometries_confirm.csv"),
                     tach=lambda: tach(noise, args.repeats),
                     jitter=lambda: jitter(noise, args.repeats),
                     sampling=lambda: sampling(noise, args.repeats),
                     min_speed=min_speed,
                     ppr=lambda: ppr(noise, max(1, args.repeats//2)),
                     fast_ramp=lambda: fast_ramp(noise, args.repeats),
                     tacholess=lambda: alternatives(noise, args.repeats))
        for name, step in steps.items():
            if args.only in (None, name):
                started = time.time()
                step()
                print(f"{name}: {time.time()-started:.0f} s")
