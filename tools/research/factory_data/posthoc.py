"""Looks added after the results were known (protocol log). Tables only.

    python -I posthoc.py

agitator.csv     machine 2/9 as one history: month by month, both bearings
agitator.json    the lasting outer race alarm of the drive side bearing
rejected.csv     records rejected as unusable per bearing sequence and reason
part_b_test.json part B on the test machines only (criterion P7)
part_b_band_a.json  the same with band A, if records_sca_test_A.csv exists
speed_check.csv  with --data: machine 2/9 with its nominal speed raised by 0.2 %
"""
from collections import Counter, OrderedDict, defaultdict
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
from evaluate_sca import HERE, main, read, summarise, vote, when, wilson, write      # noqa: E402

OUT = HERE/"results"
ORDER = (("9", "test"), ("9", "train"), ("2", "test"), ("2", "train"))


def agitator(rows, raw):
    months, history = [], {}
    for side in ("DS", "FS"):
        seq = [r for c, f in ORDER for r in rows if (r["case"], r["file"], r["side"]) == (c, f, side)]
        per = OrderedDict()
        for r in seq:
            per.setdefault((r["time"][:7], f"{r['case']} {r['file']}"), []).append(r)
        for (month, file), v in per.items():
            q = [raw[r["case"], r["file"], r["side"], r["time"]] for r in v]
            med = lambda key, src: float(np.median([float(x[key]) for x in src]))     # noqa: E731
            months.append(dict(side=side, bearing=v[0]["bearing"], month=month, file=file, records=len(v),
                               labels=" ".join(sorted({r["label"] for r in v})),
                               outer=sum("BPFO" in r["planned"].split() for r in v),
                               inner=sum("BPFI" in r["planned"].split() for r in v),
                               ball_hint=sum("BSF" in r["hint"].split() for r in v),
                               median_db_outer=round(med("db_BPFO", v), 1), median_db_inner=round(med("db_BPFI", v), 1),
                               median_rms=round(med("rms", q), 3), median_rms_band=round(med("rms_band", q), 3)))
        # second bearing life: from the change in July 2020 to the change in March 2022
        life = [r for r in seq if (r["case"], r["file"]) in (("9", "train"), ("2", "test"))]
        on = vote(["BPFO" in r["planned"].split() for r in life], [True]*len(life))
        level0 = float(np.mean([float(raw[r["case"], r["file"], side, r["time"]]["rms"]) for r in life[:10]]))
        loud = vote([float(raw[r["case"], r["file"], side, r["time"]]["rms"]) >= 2*level0 for r in life], [True]*len(life))
        first = next((i for i, v in enumerate(on) if v and np.mean(on[i:]) >= .5), None)
        lev = next((i for i, v in enumerate(loud) if v and np.mean(loud[i:]) >= .5), None)
        label = next((r for r in life if int(r["label"]) > 0), None)
        end = when(life[-1]["time"])
        history[side] = dict(records=len(life), start=life[0]["time"][:19], end=life[-1]["time"][:19],
                             first_fault_label=label and label["time"][:19],
                             lasting_outer_alarm=first is not None and life[first]["time"][:19] or None,
                             days_before_label=first is not None and label and round((when(label["time"])-when(life[first]["time"])).days) or None,
                             days_before_end=first is not None and (end-when(life[first]["time"])).days or None,
                             records_before=first, alarmed_before=sum("BPFO" in r["planned"].split() for r in life[:first or 0]),
                             lasting_level_alarm=lev is not None and life[lev]["time"][:19] or None,
                             level_days_before_end=lev is not None and (end-when(life[lev]["time"])).days or None)
    write(OUT/"agitator.csv", months)
    (OUT/"agitator.json").write_text(json.dumps(history, indent=1)+"\n", newline="\n")
    return history


def rejected():
    out = []
    for name in ("node", "lower"):
        groups = defaultdict(list)
        for r in read(OUT/f"{name}_records.csv"):
            if r["run"] == "primary" and r["ok"] == "1":
                groups[r["case"], r["file"], r["side"]].append(r)
        for (case, file, side), v in groups.items():
            c = Counter(x for r in v for x in r["why"].split("; ") if x)
            k = sum(r["valid"] != "1" for r in v)
            out.append(dict(part="A" if name == "node" else "B", case=case, file=file, side=side, records=len(v),
                            rejected=k, pct=round(100*k/len(v), 1), reasons="; ".join(f"{a}: {b}" for a, b in c.items())))
    write(OUT/"rejected.csv", out)
    return out


def part_b_test(source="lower", name="lower", target="part_b_test"):
    test = {"1", "3", "6", "8/11", "10"}
    _, faults, quiet = main(OUT/f"records_sca_{source}.csv", name)
    out = {k.replace(" | all", ""): v for k, v in summarise(quiet, test).items() if k.endswith("| all")}
    for rule in ("package_r", "planned", "two_step", "level"):
        f = [r for r in faults if r["rule"] == rule and r["run"] == "primary" and r["machine"] in test]
        k = sum(int(r["found"]) for r in f)
        out[f"found | {rule}"] = dict(found=k, of=len(f), ci=[round(v, 1) for v in wilson(k, len(f))],
                                      cases={r["case"]: f"{r['named']}/{r['labelled']}" for r in f})
    (OUT/f"{target}.json").write_text(json.dumps(out, indent=1)+"\n", newline="\n")
    return out


def speed_check(data):
    """The motor of cases 2 and 9 has no speed signal, only 1162 rpm."""
    import chain
    from run_records import lower_band
    out = []
    for case, part in (("9", "train"), ("2", "train")):
        for s in chain.load_sca(data, int(case), part):
            if s["side"] != "DS":
                continue
            for factor in (1., 1.002):
                count = Counter()
                for x, rpm, label, fs in zip(s["x"], s["rpm"], s["label"], s["fs"]):
                    if label < 0:
                        continue
                    m = chain.measure(x, fs, rpm*factor, s["orders"], lower_band(5120, "C"))
                    if m["state"] == "ok" and not m["usable"]:
                        count["records"] += 1
                        for k in ("BPFO", "BPFI", "BSF"):
                            count[k] += m[f"remove_suspect_{k}"]
                out.append(dict(case=case, file=part, side="DS", speed_factor=factor, records=count["records"], outer=count["BPFO"],
                                inner=count["BPFI"], ball_hint=count["BSF"]))
    write(OUT/"speed_check.csv", out)
    return out


if __name__ == "__main__":
    rows = [r for r in read(OUT/"lower_records.csv") if r["run"] == "primary" and r["machine"] == "2/9" and r["valid"] == "1"]
    raw = {(r["case"], r["file"], r["side"], r["time"]): r for r in read(OUT/"records_sca_lower.csv") if r["state"] == "ok"}
    print(json.dumps(agitator(rows, raw), indent=1))
    for r in rejected():
        if r["rejected"]:
            print(*r.values())
    for k, v in part_b_test().items():
        print(k, v)
    if (OUT/"records_sca_test_A.csv").exists():
        for k, v in part_b_test("test_A", "band_a", "part_b_band_a").items():
            if "planned" in k:
                print("band A", k, v)
        for leftover in ("records", "healthy", "faults"):
            (OUT/f"band_a_{leftover}.csv").unlink()
        (OUT/"band_a_summary.json").unlink()
    if "--data" in sys.argv:
        for r in speed_check(sys.argv[sys.argv.index("--data")+1]):
            print(r)
