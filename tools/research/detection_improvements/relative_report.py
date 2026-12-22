"""Result tables of the relative alarming study (called by relative_study.py
--stage all). Every variant was frozen on the tune part before this ran.

Paderborn numbers are CC BY-NC 4.0 (non-commercial): clarify with KAt before
product use.
"""
from collections import defaultdict
import itertools

from common import analysis, fmt_summary, np, outcome, paired, summarise, wilson
import relative_alarm as ra
import relative_protocol as rp
from relative_study import ABSOLUTE, FIT, STUDY_FEATURES, evaluate, rates, reference, write

LABEL = {"Paderborn": "Paderborn (CC BY-NC)"}
ALL = ("Paderborn", "Ottawa", "UORED own", "UORED pop", "CWRU")


def variants(frozen):
    v = {"(i) absolute 16 dB package R": ABSOLUTE,
         "(ii) rise only [final step 1]": frozen["final"]["changed"],
         "(iii) rise and pattern [final step 2]": frozen["final"]["part"]}
    names = {"rise/score_db/db": "(ii) rise only, score_db dB",
             "rise/score_db/z": "(ii) rise only, score_db z",
             "rise/line_db/db": "(ii) rise only, line_db dB",
             "rise_and_pattern/score_db/db": "(iii) rise and pattern, score_db dB",
             "rise_and_pattern/line_db/db": "(iii) rise and pattern, line_db dB",
             "rise_no_owner/line_db/z": "(iii-b) rise and no pattern owner, line_db z",
             "rise_no_owner/score_db/db": "(iii-b) rise and no pattern owner, score_db dB",
             "rise_or_absolute/score_db/db": "(iv) pattern and (rise or high absolute)",
             "level_and_pattern": "(v) band level rise and pattern",
             "any_rise_and_pattern/score_db/db": "(vi) pattern and (rise or band level rise)"}
    for family, name in names.items():
        v[name] = frozen["main"][family]["spec"]
    return v


def spec_text(spec):
    return " ".join(f"{k}={v}" for k, v in spec.items())


def table(cycles, name, spec, part, protocols=ALL):
    out, rows_all = [], {}
    for proto in protocols:
        items = rp.items(cycles, proto, part)
        if not items:
            continue
        rows = evaluate(items, spec, LABEL.get(proto, proto))
        base = evaluate(items, ABSOLUTE, LABEL.get(proto, proto))
        change = paired(base, rows)
        rows_all[proto] = rows
        for s in summarise(rows):
            out.append(dict(variant=name, spec=spec_text(spec), part=part, **s,
                            better=change.get("better", 0), worse=change.get("worse", 0),
                            same=change.get("same", 0)))
    return out, rows_all


def main_tables(cycles, frozen):
    out = []
    for name, spec in variants(frozen).items():
        for part in ("tune", "test"):
            rows, per = table(cycles, name, spec, part)
            out += rows
            if name[:5] in ("(i) a", "(ii) ", "(iii)") and "final" in name or name.startswith("(i)"):
                print(fmt_summary([r for r in rows], f"\n{name}, {part} part"))
    write("relative_variants.csv", out)


def lodo(cycles, frozen):
    out = []
    for held, entry in frozen["lodo"].items():
        proto = held
        for family, b in entry["best"].items():
            rows, _ = table(cycles, family, b["spec"], "test", (proto,))
            for r in rows:
                out.append(dict(held_out=held, fitted_on="+".join(entry["fitted_on"]), **r))
    write("relative_lodo.csv", out)
    print("\nleave one data set out, family rise/line_db/z and rise_and_pattern/line_db/z:")
    for r in out:
        if r["variant"] in ("rise/line_db/z", "rise_and_pattern/line_db/z"):
            print(f"  {r['held_out']:10} {r['variant']:28} {r['fault_type']:8} n={r['n']:3} "
                  f"found {r['found']:3} alone {r['alone']:3} wrong {r['wrong']:3} "
                  f"missed {r['missed']:3} false {r['false']:3}  {r['spec']}")


def learning_cycles(cycles, frozen):
    """Paderborn test part with 1, 2, 3, 5 or 10 learning cycles of K001."""
    rng = np.random.default_rng(1)
    out = []
    specs = {"(ii) rise only [final step 1]": frozen["final"]["changed"],
             "(iii) rise and pattern [final step 2]": frozen["final"]["part"],
             "(ii) rise only, score_db dB": frozen["main"]["rise/score_db/db"]["spec"],
             "(ii) rise only, line_db dB": frozen["main"]["rise/line_db/db"]["spec"]}
    for n in (1, 2, 3, 5, 10):
        if n == 1:
            subsets = [(m,) for m in range(1, 11)]
        elif n == 10:
            subsets = [tuple(range(1, 11))]
        else:
            subsets = [tuple(sorted(rng.choice(np.arange(1, 11), n, replace=False).tolist()))
                       for _ in range(20)]
        for name, spec in specs.items():
            per = defaultdict(list)
            for subset in subsets:
                rows = evaluate(list(rp.paderborn(cycles, "test", learn=subset)), spec)
                for s in summarise(rows):
                    k = s["false"] if s["fault_type"] == "healthy" else s["found"]
                    per[s["fault_type"]].append((k, s["valid"], s["alone"]))
            for ft, v in per.items():
                k = np.array([x[0] for x in v])
                valid = v[0][1]
                out.append(dict(dataset=LABEL["Paderborn"], part="test", variant=name,
                                learning_cycles=n, draws=len(subsets), fault_type=ft, n=valid,
                                what="false" if ft == "healthy" else "found",
                                mean=round(float(k.mean()), 2), min=int(k.min()), max=int(k.max()),
                                mean_rate_pct=round(100*float(k.mean())/valid, 1),
                                worst_rate_pct=round(100*float((k.max() if ft == "healthy"
                                                                else k.min()))/valid, 1),
                                mean_alone=round(float(np.mean([x[2] for x in v])), 2)))
    write("relative_learning_cycles.csv", out)
    print("\nlearning cycles, Paderborn (CC BY-NC) test part:")
    for r in out:
        if "final" in r["variant"]:
            print(f"  n={r['learning_cycles']:2} {r['variant'][:30]:30} {r['fault_type']:8} "
                  f"{r['what']} mean {r['mean']}/{r['n']} range {r['min']}-{r['max']}")


def operating_state(cycles, frozen):
    """Paderborn test part: reference learned in another operating state."""
    conditions = sorted({c["condition"] for c in cycles if c["dataset"] == "Paderborn"})
    out = []
    for name, spec in (("(ii) rise only [final step 1]", frozen["final"]["changed"]),
                       ("(iii) rise and pattern [final step 2]", frozen["final"]["part"]),
                       ("(ii) rise only, score_db dB", frozen["main"]["rise/score_db/db"]["spec"]),
                       ("(iii) rise and pattern, score_db dB",
                        frozen["main"]["rise_and_pattern/score_db/db"]["spec"])):
        for ref_cond in conditions:
            for cyc_cond in conditions:
                items = [(c, r) for c, r in rp.paderborn(cycles, "test",
                                                         reference_condition={cyc_cond: ref_cond})
                         if c["condition"] == cyc_cond]
                for s in summarise(evaluate(items, spec, LABEL["Paderborn"])):
                    out.append(dict(variant=name, reference_condition=ref_cond,
                                    cycle_condition=cyc_cond, same=ref_cond == cyc_cond, **s))
    write("relative_operating_state.csv", out)
    print("\noperating state, Paderborn (CC BY-NC) test, final step 1 (false of 10 healthy / "
          "found of 20 damaged), rows = reference condition:")
    for name in ("(ii) rise only [final step 1]", "(iii) rise and pattern [final step 2]",
                 "(ii) rise only, score_db dB"):
        print(" ", name, "columns:", conditions)
        for rc in conditions:
            cells = []
            for cc in conditions:
                sel = [r for r in out if r["variant"] == name and r["reference_condition"] == rc
                       and r["cycle_condition"] == cc]
                false = sum(r["false"] for r in sel if r["fault_type"] == "healthy")
                found = sum(r["found"] for r in sel if r["fault_type"] != "healthy")
                cells.append(f"{false:2}/{found:2}")
            print(f"    {rc}: " + "  ".join(cells))


def _block_rows(blocks, label):
    """blocks: (first cycle, suspects) -> rows for summarise."""
    return [dict(id=c["id"], dataset=label, fault_type=c["fault_type"],
                 outcome=outcome(s, c["expected"])) for c, s in blocks]


def multi_cycle(cycles, frozen):
    """Accumulate k consecutive cycles of one operating state before the
    verdict. Paderborn test part: sliding blocks of k of the measurements
    11-20; reference K001 1-10. Thresholds below the frozen one show what the
    accumulation buys."""
    out = []
    pad = [c for c in cycles if c["dataset"] == "Paderborn"]
    groups = defaultdict(list)
    for c in pad:
        groups[(c["bearing"], c["condition"])].append(c)
    for g in groups.values():
        g.sort(key=lambda c: int(c["measurement"]))
    final = frozen["final"]["part"]
    rules = [("absolute 16 dB", ABSOLUTE)]
    for z in (1.0, 1.5, 2.0, 2.5):
        rules.append((f"rise only z={z}", dict(frozen["final"]["changed"], threshold=z)))
        rules.append((f"rise and pattern z={z}", dict(final, threshold=z)))
    for k in (1, 2, 3, 5):
        need = k//2 + 1
        for rule_name, spec in rules:
            got = defaultdict(list)
            for (bearing, cond), g in groups.items():
                learn = [c for c in groups[("K001", cond)] if int(c["measurement"]) <= 10]
                test = [c for c in g if int(c["measurement"]) >= 11]
                ref = reference(learn)
                nominal = analysis.orders(dict(balls=8, ball_mm=6.75, pitch_mm=28.55, angle_deg=0))
                # reference of block-averaged spectra, learned from blocks of the learning cycles
                ref_blocks = [ra.components(*ra.mean_spectrum([c["envelope"] for c in learn[i:i+k]],
                                                              [c["rev"] for c in learn[i:i+k]]),
                                            nominal)
                              for i in range(len(learn)-k+1)]
                ref_mean = ra.learn_reference(ref_blocks, STUDY_FEATURES)
                for i in range(len(test)-k+1):
                    block = test[i:i+k]
                    each = [ra.verdict(c["comp"], ref, level_db=c["band_db"], **spec)["suspects"]
                            for c in block]
                    got["vote"].append((block[0], ra.votes(each, need)))
                    got["mean of scores"].append((block[0], ra.verdict(
                        ra.mean_scores([c["comp"] for c in block]), ref, **spec)["suspects"]))
                    comp = ra.components(*ra.mean_spectrum([c["envelope"] for c in block],
                                                           [c["rev"] for c in block]), nominal)
                    got["mean spectrum"].append((block[0], ra.verdict(comp, ref_mean, **spec)["suspects"]))
            for method, blocks in got.items():
                for s in summarise(_block_rows(blocks, LABEL["Paderborn"])):
                    out.append(dict(part="test", k=k, need=need if method == "vote" else "",
                                    method=method, rule=rule_name, **s))
    # Ottawa: the three trials of a profile, tune and test mixed (descriptive).
    ott = [c for c in cycles if c["dataset"] == "Ottawa"]
    groups = defaultdict(list)
    for c in ott:
        groups[(c["bearing"], c["condition"])].append(c)
    for rule_name, spec in rules:
        got = defaultdict(list)
        for (bearing, cond), g in groups.items():
            g.sort(key=lambda c: int(c["measurement"]))
            valid = [c for c in g if c["comp"] is not None]
            if not valid:
                continue
            each, comps = [], []
            for c in valid:
                refc = [r for r in groups[("H", cond)] if r["measurement"] != c["measurement"]]
                ref = reference(refc)
                each.append(ra.verdict(c["comp"], ref, level_db=c["band_db"], **spec)["suspects"])
                comps.append(c["comp"])
                got["single cycle"].append((c, each[-1]))
            got["vote"].append((valid[0], ra.votes(each, len(valid)//2 + 1)))
            if len(valid) > 1 and bearing != "H":
                ref = reference(groups[("H", cond)])
                got["mean of scores"].append((valid[0], ra.verdict(
                    ra.mean_scores(comps), ref, **spec)["suspects"]))
        for method, blocks in got.items():
            for s in summarise(_block_rows(blocks, "Ottawa")):
                out.append(dict(part="trials 1-3 (tune and test mixed)",
                                k=1 if method == "single cycle" else 3,
                                need=2 if method == "vote" else "", method=method, rule=rule_name, **s))
    write("relative_multicycle.csv", out)
    print("\nmulti-cycle, Paderborn (CC BY-NC) test: false of healthy blocks / found of damaged blocks")
    for rule_name, _ in rules:
        line = []
        for k in (1, 2, 3, 5):
            for method in ("vote", "mean of scores", "mean spectrum"):
                sel = [r for r in out if r["dataset"] == LABEL["Paderborn"] and r["k"] == k
                       and r["method"] == method and r["rule"] == rule_name]
                fa = sum(r["false"] for r in sel if r["fault_type"] == "healthy")
                nh = sum(r["valid"] for r in sel if r["fault_type"] == "healthy")
                fo = sum(r["found"] for r in sel if r["fault_type"] != "healthy")
                nd = sum(r["valid"] for r in sel if r["fault_type"] != "healthy")
                line.append(f"k{k} {method[:6]} {fa}/{nh} {fo}/{nd}")
        print(f"  {rule_name:24} " + " | ".join(line))
    print("multi-cycle, Ottawa (trials mixed): false / found per method")
    for rule_name, _ in rules:
        line = []
        for method in ("single cycle", "vote", "mean of scores"):
            sel = [r for r in out if r["dataset"] == "Ottawa" and r["method"] == method
                   and r["rule"] == rule_name]
            fa = sum(r["false"] for r in sel if r["fault_type"] == "healthy")
            nh = sum(r["valid"] for r in sel if r["fault_type"] == "healthy")
            fo = sum(r["found"] for r in sel if r["fault_type"] != "healthy")
            nd = sum(r["valid"] for r in sel if r["fault_type"] != "healthy")
            line.append(f"{method} {fa}/{nh} {fo}/{nd}")
        print(f"  {rule_name:24} " + " | ".join(line))


def trend(cycles, frozen):
    """Stage C over cycles: a one-sided CUSUM of the largest line rise in dB
    on sequences of Paderborn cycles. Allowance and limit were set on the
    tune sequences (K001 6-10 against reference 1-5: no alarm) and are
    reported on the test sequences 11-20 against reference 1-10."""
    out = []
    pad = [c for c in cycles if c["dataset"] == "Paderborn"]
    for part, learn, seq in (("tune", range(1, 6), range(6, 11)), ("test", range(1, 11), range(11, 21))):
        for (allowance, limit) in ((2., 6.), (3., 6.), (3., 8.), (4., 8.)):
            for bearing in ("K001", "KA04", "KI18"):
                first = []
                for cond in sorted({c["condition"] for c in pad}):
                    ref = reference([c for c in pad if c["bearing"] == "K001" and c["condition"] == cond
                                     and int(c["measurement"]) in learn])
                    cyc = sorted((c for c in pad if c["bearing"] == bearing and c["condition"] == cond
                                  and int(c["measurement"]) in seq), key=lambda c: int(c["measurement"]))
                    values = [max(ra.rise(c["comp"], ref, "line_db", "db").values()) for c in cyc]
                    first.append(ra.cusum(values, allowance, limit))
                out.append(dict(dataset=LABEL["Paderborn"], part=part, bearing=bearing,
                                allowance_db=allowance, limit_db=limit, sequences=len(first),
                                alarms=sum(f is not None for f in first),
                                first_alarm_cycle=" ".join("-" if f is None else str(f+1) for f in first)))
    write("relative_trend.csv", out)
    print("\nCUSUM of the largest line rise (Paderborn, CC BY-NC):")
    for r in out:
        print(f"  {r['part']} {r['bearing']} allowance {r['allowance_db']} limit {r['limit_db']}: "
              f"alarms {r['alarms']}/{r['sequences']} at cycle {r['first_alarm_cycle']}")


def calibration(cycles, frozen):
    """Map the largest rise of a cycle to an empirical probability of damage
    on the tune part; check it on the test part."""
    out = []

    def table_of(part, protocols, feature, mode):
        x, y, d, conf = [], [], [], []
        for proto in protocols:
            for c, refc in rp.items(cycles, proto, part):
                ref = reference(refc)
                if c["comp"] is None or ref is None:
                    continue
                r = ra.rise(c["comp"], ref, feature, mode, 2.0)
                x.append(max(r.values()))
                y.append(c["fault_type"] != "healthy")
                d.append(LABEL.get(proto, proto))
                conf.append(max(c["comp"][k]["confidence"] for k in ra.KEYS))
        return np.array(x), np.array(y, float), np.array(d), np.array(conf)

    for source, feature, mode in (("line_db z", "line_db", "z"), ("score_db dB", "score_db", "db")):
        x, y, _, _ = table_of("tune", FIT, feature, mode)
        a, b = ra.fit_probability(x, y)
        xt, yt, dt, conf = table_of("test", ("Paderborn", "Ottawa", "UORED own", "CWRU"), feature, mode)
        p = np.array([ra.probability(v, a, b) for v in xt])
        sets = [("tune (in sample)", np.array([ra.probability(v, a, b) for v in x]), y,
                 np.full(len(y), "all"))]
        sets += [("test", p, yt, dt), ("test", p, yt, np.full(len(yt), "all"))]
        if source == "line_db z":
            sets += [("test", conf, yt, np.full(len(yt), "all"))]
        for i, (part, prob, truth, names) in enumerate(sets):
            what = "package R confidence (heuristic)" if i == 3 else f"logistic of {source}"
            for name in sorted(set(names)):
                m = names == name
                brier = float(np.mean((prob[m]-truth[m])**2))
                base = float(truth[m].mean())
                for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.0001)):
                    sel = m & (prob >= lo) & (prob < hi)
                    n = int(sel.sum())
                    ci = wilson(int(truth[sel].sum()), n) if n else (float("nan"),)*2
                    out.append(dict(source=what, a=round(a, 3), b=round(b, 3), part=part, dataset=name,
                                    bin=f"{lo:.1f}-{min(hi, 1):.1f}", n=n,
                                    mean_probability=round(float(prob[sel].mean()), 3) if n else "",
                                    observed_damaged=round(float(truth[sel].mean()), 3) if n else "",
                                    ci_low_pct=round(ci[0], 1), ci_high_pct=round(ci[1], 1),
                                    brier=round(brier, 4), share_damaged=round(base, 3),
                                    brier_of_base_rate=round(base*(1-base), 4)))
    write("relative_calibration.csv", out)
    print("\ncalibration (bins of predicted probability: n, mean p, observed):")
    for r in out:
        if r["dataset"] == "all":
            print(f"  {r['source'][:30]:30} {r['part'][:4]} {r['bin']} n={r['n']:3} p={r['mean_probability']} "
                  f"obs={r['observed_damaged']} brier={r['brier']} (base {r['brier_of_base_rate']}) a={r['a']} b={r['b']}")


def rotation(cycles, frozen):
    """Supplement, added after the test tables had been seen (nothing was
    tuned on it): every healthy sub-window of UORED and CWRU is scored
    against the other three sub-windows of its record. The main protocol
    holds out only the fourth sub-window, which leaves one healthy CWRU
    cycle. The four cycles of a record are not independent."""
    out = []
    specs = (("(i) absolute 16 dB package R", ABSOLUTE),
             ("(ii) rise only [final step 1]", frozen["final"]["changed"]),
             ("(iii) rise and pattern [final step 2]", frozen["final"]["part"]))
    for dataset in ("UORED", "CWRU"):
        c = [x for x in cycles if x["dataset"] == dataset and x["sub"] is not None
             and x["fault_type"] == "healthy"]
        for part in ("tune", "test"):
            items = [(x, [r for r in c if r["id"] == x["id"] and r["sub"] != x["sub"]])
                     for x in c if x["split"] == part]
            if not items:
                continue
            for name, spec in specs:
                for s in summarise(evaluate(items, spec, dataset + " rotation")):
                    out.append(dict(variant=name, part=part, **s))
    write("relative_rotation.csv", out)
    print("\nhealthy sub-windows against the other three of their record (false / n):")
    for r in out:
        print(f"  {r['dataset']:15} {r['part']} {r['variant'][:38]:38} {r['false']}/{r['valid']} "
              f"[{r['ci_low']}, {r['ci_high']}]")


def ottawa_profiles(cycles, frozen):
    """Ottawa trial 3 against the healthy trials 1-2 of another speed profile."""
    ott = [c for c in cycles if c["dataset"] == "Ottawa"]
    profiles = sorted({c["condition"] for c in ott})
    out = []
    for name, spec in (("(ii) rise only [final step 1]", frozen["final"]["changed"]),
                       ("(iii) rise and pattern [final step 2]", frozen["final"]["part"])):
        for rp_ in profiles:
            ref = [r for r in ott if r["bearing"] == "H" and r["condition"] == rp_
                   and int(r["measurement"]) < 3]
            for cp in profiles:
                items = [(c, ref) for c in ott if c["condition"] == cp and c["split"] == "test"]
                for s in summarise(evaluate(items, spec, "Ottawa")):
                    out.append(dict(variant=name, reference_condition=rp_, cycle_condition=cp,
                                    same=rp_ == cp, **s))
    write("relative_operating_state_ottawa.csv", out)
    print("\nOttawa trial 3, reference from another profile: false of healthy / found of damaged")
    for name in ("(ii) rise only [final step 1]", "(iii) rise and pattern [final step 2]"):
        for same in (True, False):
            sel = [r for r in out if r["variant"] == name and r["same"] == same]
            fa = sum(r["false"] for r in sel if r["fault_type"] == "healthy")
            nh = sum(r["valid"] for r in sel if r["fault_type"] == "healthy")
            fo = sum(r["found"] for r in sel if r["fault_type"] != "healthy")
            nd = sum(r["valid"] for r in sel if r["fault_type"] != "healthy")
            print(f"  {name[:38]:38} same profile {same}: false {fa}/{nh} found {fo}/{nd}")


def run(cycles, frozen):
    main_tables(cycles, frozen)
    lodo(cycles, frozen)
    learning_cycles(cycles, frozen)
    operating_state(cycles, frozen)
    multi_cycle(cycles, frozen)
    trend(cycles, frozen)
    calibration(cycles, frozen)
    rotation(cycles, frozen)
    ottawa_profiles(cycles, frozen)
