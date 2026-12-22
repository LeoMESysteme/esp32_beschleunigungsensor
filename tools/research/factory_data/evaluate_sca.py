"""Apply the frozen rules of PROTOCOL.md to the measured pulp mill records.

    python -I evaluate_sca.py results/records_sca_node.csv node
    python -I evaluate_sca.py results/records_sca_lower.csv lower

Reads and writes tables only: <name>_records.csv (verdict of every rule per
record), <name>_healthy.csv (false alarms per sequence), <name>_faults.csv
(detection and lead time), <name>_summary.json.
"""
from collections import defaultdict
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/"order_analysis"), str(HERE.parent/"detection_improvements")]
import numpy as np                      # noqa: E402
import ext_checks                       # noqa: E402
import relative_alarm as ra             # noqa: E402
from common import wilson               # noqa: E402

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
RACES = ("BPFO", "BPFI")
LABEL_PART = {1: "BPFI", 2: "BSF", 3: "BPFO"}
LEARN, NEED, OF, BAND, LEVEL = 10, 3, 5, .05, 2.0
RULES = ("package_r", "planned", "two_step", "level", "hint")


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(path.name, len(rows))


def scores(row, mode="remove"):
    return {k: dict(score_db=float(row[f"{mode}_db_{k}"]), line_db=float(row[f"{mode}_line_{k}"]),
                    suspect=row[f"{mode}_suspect_{k}"] == "1", owner=row[f"{mode}_owner_{k}"] or None)
            for k in KEYS}


class Learner:
    """Speed bands and their healthy level: the first LEARN valid records of
    each band. A record joins a band within +-5 % of its first speed and with
    the same sampling rate, because the level depends on the bandwidth."""

    def __init__(self):
        self.bands = []

    def band(self, row, open_new=True):
        rpm = float(row["rpm"])
        for b in self.bands:
            if abs(rpm/b["rpm"]-1) <= BAND and row["fs"] == b["fs"]:
                return b
        if open_new:
            self.bands.append(dict(rpm=rpm, fs=row["fs"], scores=[], rms=[], labels=[]))
            return self.bands[-1]

    def learn(self, row):
        b = self.band(row)
        if len(b["scores"]) < LEARN:
            b["scores"].append(scores(row))
            b["rms"].append(float(row["rms"]))
            b["labels"].append(int(row["label"]))
            return True
        return False


def reference(b):
    if b is None or len(b["scores"]) < LEARN:
        return None
    return dict(ra.learn_reference(b["scores"], features=("line_db",)), rms=float(np.mean(b["rms"])))


def vote(hits, valid):
    out, seen = [], []
    for h, v in zip(hits, valid):
        if v:
            seen.append(h)
            out.append(sum(seen[-OF:]) >= NEED)
        else:
            out.append(False)
    return out


def run_sequence(rows, foreign=None):
    """Verdicts per record in time order. foreign: a Learner filled from
    another file; then this sequence learns nothing itself."""
    own = Learner()
    out = []
    for r in rows:
        row = dict(case=r["case"], machine=r["machine"], file=r["file"], side=r["side"],
                   bearing=r["bearing"], damaged=r["damaged"], time=r["time"], label=r["label"],
                   rpm=r.get("rpm", ""), fs=r["fs"], valid=0, learning=0, reference="", why="")
        verdict = {rule: [] for rule in RULES}
        if r["state"] != "ok":
            row["why"] = r["reason"]
        else:
            verdict["package_r"] = [k for k in KEYS if r[f"keep_suspect_{k}"] == "1"]
            row["ok"] = 1
            b = foreign.band(r, False) if foreign else own.band(r)
            ref = reference(b)
            reasons = r["usable"]
            if ref and float(r["rms"]) < ext_checks.LIMITS["low_ratio"]*ref["rms"]:
                reasons = "signal: far below the learned level"
            if reasons:
                row["why"] = reasons
            else:
                row["valid"] = 1
                s = scores(r)
                named = [k for k in KEYS if s[k]["suspect"]]
                verdict["planned"] = [k for k in named if k in RACES]
                verdict["hint"] = [k for k in named if k not in RACES]
                if ref is None:
                    verdict["two_step"] = verdict["planned"]
                    row["learning"] = 1
                    if not foreign:
                        own.learn(r)
                else:
                    v = ra.verdict(s, ref, **ra.DEFAULTS)
                    verdict["two_step"] = [k for k in v["suspects"] if k in RACES]
                    verdict["level"] = ["level"] if float(r["rms"]) >= LEVEL*ref["rms"] else []
                    row["reference"] = "later bearing" if foreign else "own"
                    row["changed"] = int(v["changed"])
                    row["rms_ratio"] = round(float(r["rms"])/ref["rms"], 3)
                    for k in KEYS:
                        row[f"z_{k}"] = v["rise"][k]
                for k in KEYS:
                    row[f"db_{k}"] = s[k]["score_db"]
        for rule in RULES:
            row[rule] = " ".join(verdict[rule])
        out.append(row)
    for rule in RULES:      # votes, for any part and per part
        valid = [bool(x.get("ok") if rule == "package_r" else x["valid"]) for x in out]
        names = ("level",) if rule == "level" else KEYS
        per = {k: vote([k in x[rule].split() for x in out], valid) for k in names}
        any_ = vote([bool(x[rule]) for x in out], valid)
        for i, x in enumerate(out):
            x[f"{rule}_vote"] = int(any_[i])
            x[f"{rule}_vote_parts"] = " ".join(k for k in names if per[k][i])
    fields = {}
    for x in out:
        fields.update(dict.fromkeys(x, ""))
    return [{**fields, **x} for x in out]


def when(text):
    return datetime.strptime(text.strip()[:19], "%Y-%m-%dT%H:%M:%S")


def healthy(seq, rule, use, learned_only=False):
    """False records and episodes of a rule over the records in use."""
    ok = "ok" if rule == "package_r" else "valid"
    rows = [x for x in seq if use(x)]
    val = [x for x in rows if str(x[ok]) == "1" and not (learned_only and x["learning"])]
    dates = {x["time"][:10] for x in val}
    days = len(dates)
    n = sum(bool(x[rule]) for x in val)
    v = [x[f"{rule}_vote"] for x in val]
    episodes = sum(1 for i, a in enumerate(v) if a and (i == 0 or not v[i-1]))
    single = [bool(x[rule]) for x in val]
    starts = sum(1 for i, a in enumerate(single) if a and (i == 0 or not single[i-1]))
    months = days/30.44
    return dict(dates=dates, records=len(rows), valid=len(val), months=round(months, 2), false_records=n,
                false_pct=round(100*n/len(val), 1) if val else "", voted_records=sum(v),
                episodes=episodes, episodes_per_month=round(episodes/months, 2) if months else "",
                single_episodes_per_month=round(starts/months, 2) if months else "",
                parts=" ".join(f"{k}:{sum(k in x[rule].split() for x in val)}" for k in (*KEYS, "level")
                               if any(k in x[rule].split() for x in val)))


def fault(seq, rule, part):
    """Detection and lead times of one damaged bearing."""
    ok = "ok" if rule == "package_r" else "valid"
    rows = [x for x in seq if str(x[ok]) == "1"]
    name = "level" if rule == "level" else part
    labelled = [x for x in rows if int(x["label"]) > 0]
    single = sum(name in x[rule].split() for x in labelled)
    voted = [name in x[f"{rule}_vote_parts"].split() for x in rows]
    in_label = [v for v, x in zip(voted, rows) if int(x["label"]) > 0]
    lasting = next((i for i, v in enumerate(voted) if v and np.mean(voted[i:]) >= .5), None)
    first = next((i for i, v in enumerate(voted) if v), None)
    onset = when(labelled[0]["time"]) if labelled else None
    end = when(seq[-1]["time"])

    def days(a, b):
        return round((b-a).total_seconds()/86400, 1)
    out = dict(labelled=len(labelled), named=single, named_pct=round(100*single/len(labelled), 1),
               voted=sum(in_label), found=int(sum(in_label) >= len(in_label)/2),
               other_part=sum(bool(set(x[rule].split()) - {name}) for x in labelled),
               lasting="" if lasting is None else rows[lasting]["time"][:19],
               lead_to_label_d="" if lasting is None else days(when(rows[lasting]["time"]), onset),
               lead_to_change_d="" if lasting is None else days(when(rows[lasting]["time"]), end),
               label_to_change_d=days(onset, end),
               first_vote_to_label_d="" if first is None else days(when(rows[first]["time"]), onset),
               start_to_label_d=days(when(seq[0]["time"]), onset),
               learning_span=f"{sum(int(x['learning'] or 0) for x in seq)} records")
    before = [x for x in rows if int(x["label"]) == 0]
    out.update(before=len(before), before_named=sum(name in x[rule].split() for x in before),
               before_any=sum(bool(x[rule]) for x in before))
    return out


def main(path, name):
    rows = read(path)
    groups = defaultdict(list)
    for r in rows:
        if r["case"] == "11" and r["file"] == "train":
            continue            # byte-identical to case 8 train
        groups[(int(r["case"]), r["file"], r["side"])].append(r)
    learned = {}
    for (case, file, side), seq in groups.items():
        if file == "train":
            learner = Learner()
            for r in seq:
                if r["state"] == "ok" and not r["usable"]:
                    learner.learn(r)
            learned[case, side] = learner
    records, quiet, faults = [], [], []
    for (case, file, side), seq in sorted(groups.items()):
        valid = [r for r in seq if r["state"] == "ok" and not r["usable"]]
        own = file == "train" or (len(valid) >= LEARN and all(r["label"] == "0" for r in valid[:LEARN]))
        runs = [("primary", None if own else learned.get((case, side)))]
        if file == "test" and own and (case, side) in learned:
            runs.append(("later bearing", learned[case, side]))
        for run, foreign in runs:
            out = run_sequence(seq, foreign)
            damaged = seq[0]["damaged"] == "1"
            head = dict(case=case, machine=seq[0]["machine"], file=file, side=side,
                        bearing=seq[0]["bearing"], run=run)
            records += [dict(run=run, **x) for x in out]
            kind = ("main" if file == "train" or case == 11 else "before fault" if damaged else "neighbour")
            for rule in RULES:
                for only in (False, True):
                    h = healthy(out, rule, lambda x: x["label"] == "0", only)
                    if h["valid"]:
                        quiet.append(dict(head, set=kind, rule=rule,
                                          records_used="after learning" if only else "all", **h))
            if damaged:
                part = LABEL_PART[max(int(r["label"]) for r in seq)]
                for rule in RULES:
                    faults.append(dict(head, part=part, rule=rule, **fault(out, rule, part)))
    fields = {}
    for r in records:
        fields.update(dict.fromkeys(r, ""))
    out = HERE/"results"
    write(out/f"{name}_records.csv", [{**fields, **r} for r in records])
    write(out/f"{name}_healthy.csv", [{k: v for k, v in q.items() if k != "dates"} for q in quiet])
    write(out/f"{name}_faults.csv", faults)
    everything = summarise(quiet)
    (out/f"{name}_summary.json").write_text(json.dumps(everything, indent=1) + "\n", newline="\n")
    return everything, faults, quiet


def summarise(quiet, machines=None):
    """Machines are the unit. A month of a machine is 30.44 days on which at
    least one of its bearings gave a valid record of the set."""
    summary = {}
    for used in ("all", "after learning"):
        for kind in ("main", "neighbour", "before fault"):
            for rule in RULES:
                sel = [q for q in quiet if q["set"] == kind and q["rule"] == rule and q["run"] == "primary"
                       and q["records_used"] == used and (machines is None or q["machine"] in machines)]
                per = defaultdict(lambda: [0, 0, 0, set()])
                for q in sel:       # machines are the unit
                    m = per[q["machine"]]
                    m[0] += q["false_records"]; m[1] += q["valid"]; m[2] += q["episodes"]; m[3] |= q["dates"]
                if not per:
                    continue
                for m in per.values():
                    m[3] = len(m[3])/30.44
                k, n = sum(m[0] for m in per.values()), sum(m[1] for m in per.values())
                hit = sum(m[2] > 0 for m in per.values())
                summary[f"{kind} | {rule} | {used}"] = dict(
                    machines=len(per), bearings=len(sel), false_records=k, valid=n,
                    record_pct=round(100*k/n, 2), record_ci=[round(v, 1) for v in wilson(k, n)],
                    machine_mean_pct=round(float(np.mean([100*m[0]/m[1] for m in per.values()])), 2),
                    episodes=sum(m[2] for m in per.values()), machine_months=round(sum(m[3] for m in per.values()), 1),
                    bearing_months=round(sum(q["months"] for q in sel), 1),
                    episodes_per_machine_month=round(float(np.mean([m[2]/m[3] for m in per.values()])), 2),
                    machines_with_episode=hit, machines_ci=[round(v, 1) for v in wilson(hit, len(per))],
                    per_machine={a: dict(false=m[0], valid=m[1], episodes=m[2], months=round(m[3], 2),
                                         episodes_per_month=round(m[2]/m[3], 2)) for a, m in per.items()})
    return summary


if __name__ == "__main__":
    s, f, _ = main(sys.argv[1], sys.argv[2])
    for k, v in s.items():
        if "| all" in k or "two_step" in k or "planned" in k:
            print(k, {a: b for a, b in v.items() if a not in ("record_ci",)})
    for r in f:
        print({k: v for k, v in r.items() if k not in ("side", "file", "bearing", "learning_span")})
