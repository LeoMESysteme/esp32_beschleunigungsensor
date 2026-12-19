"""Write tests/fixtures/impact_rule.txt for tests/impact_rule_test.cpp from the impact threshold study.

    python tests/impact_rule_fixture.py [--study <dir>] [--recordings <dir>]

<dir> defaults to tools/research/impact_threshold of this checkout (merged from main) and the
recordings to docs/lokal/aufnahmen. Window values are rounded to float32 and q is the float32
value of the setting, so that the C++ test starts from the same numbers as rules.py.
See docs/firmware/impact-rule-firmware.md, section 5.

Format, one record per line group:
    fit <feature> <floor> <q> <k> <z> <count>
    <count values>
    <on> <off> <body_on> <body_off> <split> <members>
    case <name> <channels> <learn> <fixed> <windows>
    <windows lines of channel values>
    rule <label> <q> <k> <z> <run> <starts>      (one per rule, for the case above)
    <window> <channel> <sustained>               (one line per event start)
"""
import argparse
import dataclasses
import importlib
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
F32 = np.float32


def f32(values):
    return np.asarray(values, dtype=F32).astype(float)


def number(value):
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return f"{F32(value):.9g}"


def rule_for(rules, base, q):
    return dataclasses.replace(base, q=float(F32(q)))


def fits(rules, datasets, out):
    rule_b = rule_for(rules, rules.RULES["cluster_z4_run_v2"], 0.99)
    rule_c = dataclasses.replace(rule_b, z=3.0)
    cases = [
        (dict(seed=11, seconds=600, period=3, spread=0.5, noise="gaussian"), rule_b),
        (dict(seed=12, seconds=1200, period=8, spread=0.65, noise="gaussian"), rule_b),
        (dict(seed=13, seconds=900, period=5, spread=0.33, noise="gaussian"), rule_c),
        (dict(seed=14, seconds=1800, period=3.1, spread=0.5, jitter=0.15, noise="gaussian"), rule_b),
        (dict(seed=15, seconds=600, period=None, noise="gaussian"), rule_b),  # no cluster
        (dict(seed=16, seconds=600, period=60, spread=0.5, noise="gaussian"), rule_b),  # too rare
    ]
    count = 0
    for options, rule in cases:
        rows = f32(datasets.synthetic(**options))
        for feature in range(3):
            values = rows[:, feature]
            floor = rules.FLOORS[feature]
            line = rules.fit_channel(values, floor, rule, feature)
            out.append(f"fit {feature} {number(floor)} {number(rule.q)} {number(rule.k)} "
                       f"{number(rule.z)} {len(values)}")
            out.append(" ".join(number(v) for v in values))
            members = int(line[5]) if math.isfinite(line[4]) else 0  # 0: no active cluster
            out.append(" ".join(number(v) for v in line[:5]) + f" {members}")
            count += 1
    return count


def replays(rules, datasets, recordings, out):
    base = rules.RULES
    variants = {
        "stage_a": rule_for(rules, base["stage_a"], 0.99),
        "z4_run": rule_for(rules, base["cluster_z4_run_v2"], 0.99),
        "z3_run": dataclasses.replace(rule_for(rules, base["cluster_z4_run_v2"], 0.99), z=3.0),
        "q999_k10": rule_for(rules, base["q999_k10"], 0.999),
    }
    armed = 1500
    cases = [
        ("regular3", dict(seed=900, period=3, spread=0.5), 600, False),
        ("jitter53", dict(seed=901, period=5.3, spread=0.65, jitter=0.15), 600, False),
        ("step3", dict(seed=902, period=3, spread=0.5, load_step=True), 600, False),
        ("fixed8", dict(seed=903, period=8, spread=0.33), 120, True),
    ]
    data = []
    for name, options, learn, fixed in cases:
        rows = datasets.synthetic(seconds=learn + 1 + armed, noise="gaussian", **options)
        data.append((name, f32(rows), learn, fixed))
    knock = Path(recordings) / "abnahme-a-klopfen-20261216-135050.xyz"
    if knock.exists():
        rows = datasets.recorded(knock, per_axis=True)
        data.append(("knock", f32(rows.reshape(len(rows), 9)), 120, False))
    else:
        print(f"skipped the knock recording: {knock} not found", file=sys.stderr)
    count = 0
    for name, rows, learn, fixed in data:
        out.append(f"case {name} {rows.shape[1]} {learn} {int(fixed)} {len(rows)}")
        out.extend(" ".join(number(v) for v in row) for row in rows)
        for label, rule in variants.items():
            result = rules.replay(rows, rule, learn, fixed)
            out.append(f"rule {label} {number(rule.q)} {number(rule.k)} {number(rule.z)} "
                       f"{int(rule.run)} {len(result['starts'])}")
            out.extend(f"{w} {c} {int(s)}" for w, c, s in result["starts"])
            count += 1
            print(f"{name}/{label}: armed at {result['armed_at']}, "
                  f"{len(result['starts'])} events "
                  f"({sum(s for *_, s in result['starts'])} sustained)", file=sys.stderr)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--study", default=ROOT / "tools/research/impact_threshold")
    parser.add_argument("--recordings", default=ROOT / "docs/lokal/aufnahmen")
    parser.add_argument("--out", default=ROOT / "tests/fixtures/impact_rule.txt")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(args.study).resolve()))
    rules = importlib.import_module("rules")
    datasets = importlib.import_module("datasets")
    out = [f"# generated by tests/impact_rule_fixture.py from {Path(args.study).name}/rules.py"]
    fitted = fits(rules, datasets, out)
    replayed = replays(rules, datasets, args.recordings, out)
    Path(args.out).write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"{fitted} fits, {replayed} replays -> {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
