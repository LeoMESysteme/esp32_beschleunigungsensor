"""Topic A: detection against window length on the cached real records.

    python -I window_length.py --cache <cache>

The unchanged chain (analysis.analyse, package R, 2-4 kHz) runs on windows
of 2, 4, 5, 6, 8 s and the full record. "first" uses the first window of
each record (independent records); "all" uses every non-overlapping
sub-window (more samples, NOT independent: same bearing, same run).
Accumulation: the power average of the envelope order spectra of two
half-records against one half and against the whole record, and for
Paderborn of 2 and 4 consecutive measurements.

Writes results/window_length_records.csv, window_length_summary.csv,
window_accumulate_records.csv, window_accumulate_summary.csv,
window_energy.csv.
"""
import argparse
from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import (accumulate, analysis, common, cut_revs, cut_time, energy_table, np, row,
                         run, sub_windows, summary_rows, write_csv, FS, KEYS)  # noqa: E402

LENGTHS = (2, 4, 5, 6, 8, None)


def name(seconds):
    return "full" if seconds is None else f"{seconds:g} s"


def lengths(cache):
    rows = []
    for meta, a in common.load_cached(cache):
        x, p = a["x"], a["pulses"]
        total = len(x)/FS
        for seconds in LENGTHS:
            if seconds is not None and seconds > total + .2:
                continue        # the record is shorter: only "full" stands for it
            for k, (start, length) in enumerate(sub_windows(total, seconds)):
                xs, ps = cut_time(x, p, start, length)
                try:
                    state, suspects, r = run(xs, ps, meta["geometry"])
                except ValueError:
                    state, suspects, r = "invalid", [], None
                exp = meta["expected"].split()
                score = (max(r["components"][e]["score_db"] for e in exp)
                         if exp and state == "ok" else "")
                top = (max(r["components"][c]["score_db"] for c in KEYS) if state == "ok" else "")
                rows.append(row(meta, common.outcome(suspects, meta["expected"], state), suspects,
                                window=name(seconds), index=k, seconds=round(length, 3),
                                revolutions=(round(1/r["spectrum"]["step"])
                                             if state == "ok" else ""),
                                expected_db=score, top_db=top))
    return rows


def paired_rows(rows):
    """First windows against the full record, per split and window."""
    full = {r["id"]: r for r in rows if r["window"] == "full"}
    out = []
    for split in ("tune", "test"):
        for w in sorted({r["window"] for r in rows} - {"full"}):
            for dataset in common.DATASETS:
                new = [r for r in rows if r["window"] == w and r["index"] == 0
                       and r["split"] == split and r["dataset"] == dataset]
                if not new:
                    continue
                base = [full[r["id"]] for r in new]
                out.append(dict(split=split, window=w, dataset=dataset, n=len(new),
                                **{k: common.paired(base, new).get(k, 0)
                                   for k in ("better", "same", "worse")}))
    return out


def spectrum_of(x, p, geometry):
    state, _, r = run(x, p, geometry)
    return np.asarray(r["spectrum"]["envelope_g"]) if state == "ok" else None


def scored(env, rev, meta):
    s = analysis.indicators(env, rev, analysis.orders(meta["geometry"]))
    return [k for k in KEYS if s[k]["suspect"]], s


def halves(cache):
    """One half, two halves accumulated, whole record, all with the same
    revolutions per half (N) so the order axes match."""
    rows = []
    for meta, a in common.load_cached(cache):
        x, p = a["x"].astype(float), a["pulses"]
        p = p[(p >= 0) & (p <= (len(x)-4)/FS)]
        n = (len(p)-1)//2
        if n < 16:
            continue
        try:
            first = spectrum_of(*cut_revs(x, p, 0, n), meta["geometry"])
            second = spectrum_of(*cut_revs(x, p, n, n), meta["geometry"])
            whole = spectrum_of(*cut_revs(x, p, 0, 2*n), meta["geometry"])
        except ValueError:
            first = second = whole = None
        for variant, env, rev in (("one half", first, n),
                                  ("two halves accumulated",
                                   None if first is None or second is None
                                   else accumulate([first, second]), n),
                                  ("whole, coherent", whole, 2*n)):
            if env is None:
                rows.append(row(meta, "invalid", variant=variant, revolutions=rev))
                continue
            suspects, s = scored(env, rev, meta)
            exp = meta["expected"].split()
            rows.append(row(meta, common.outcome(suspects, meta["expected"]), suspects,
                            variant=variant, revolutions=rev,
                            expected_db=max(s[e]["score_db"] for e in exp) if exp else "",
                            top_db=max(s[k]["score_db"] for k in KEYS)))
    return rows


def paderborn_cycles(cache):
    """Accumulate 1, 2 and 4 consecutive Paderborn measurements of one
    bearing and condition inside one split (real separate records)."""
    groups = defaultdict(list)
    for meta, a in common.load_cached(cache, dataset="Paderborn"):
        groups[(meta["split"], meta["bearing"], meta["condition"])].append((meta, a))
    rows = []
    for (split, bearing, condition), items in sorted(groups.items()):
        items.sort(key=lambda it: int(it[0]["measurement"]))
        n = min((len(a["pulses"])-1) for _, a in items) - 1
        spectra = []
        for meta, a in items:
            x, p = a["x"].astype(float), a["pulses"]
            spectra.append(spectrum_of(*cut_revs(x, p, 0, n), meta["geometry"]))
        for count in (1, 2, 4):
            for i in range(0, len(items) - count + 1, count):
                part = spectra[i:i+count]
                meta = items[i][0]
                if any(s is None for s in part):
                    rows.append(row(meta, "invalid", variant=f"{count} cycles"))
                    continue
                suspects, s = scored(accumulate(part), n, meta)
                exp = meta["expected"].split()
                rows.append(row(meta, common.outcome(suspects, meta["expected"]), suspects,
                                variant=f"{count} cycles", revolutions=n,
                                expected_db=max(s[e]["score_db"] for e in exp) if exp else "",
                                top_db=max(s[k]["score_db"] for k in KEYS)))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()

    rows = lengths(a.cache)
    write_csv("window_length_records.csv", rows)
    first = [dict(r, variant=f"{r['window']}, first window") for r in rows if r["index"] == 0]
    every = [dict(r, variant=f"{r['window']}, all sub-windows (not independent)") for r in rows]
    write_csv("window_length_summary.csv", summary_rows(first + every, "variant"))
    write_csv("window_length_paired.csv", paired_rows(rows))
    for split in ("tune", "test"):
        for w in [name(s) for s in LENGTHS]:
            sel = [r for r in rows if r["split"] == split and r["window"] == w]
            if sel:
                print(common.fmt_summary(common.summarise([r for r in sel if r["index"] == 0]),
                                         f"\n{split}, {w}, first window"))
                if any(r["index"] for r in sel):
                    print(common.fmt_summary(common.summarise(sel),
                                             f"{split}, {w}, all sub-windows (not independent)"))
    for r in paired_rows(rows):
        print(r)

    acc = halves(a.cache)
    write_csv("window_accumulate_records.csv", acc)
    pad = [dict(r, variant="Paderborn " + r["variant"]) for r in paderborn_cycles(a.cache)]
    write_csv("window_accumulate_paderborn_records.csv", pad)
    write_csv("window_accumulate_summary.csv", summary_rows(acc + pad, "variant"))
    for split in ("tune", "test"):
        for v in ("one half", "two halves accumulated", "whole, coherent",
                  "Paderborn 1 cycles", "Paderborn 2 cycles", "Paderborn 4 cycles"):
            sel = [r for r in acc + pad if r["split"] == split and r["variant"] == v]
            if sel:
                print(common.fmt_summary(common.summarise(sel), f"\n{split}, {v}"))
        base = [r for r in acc if r["split"] == split and r["variant"] == "one half"]
        for v in ("two halves accumulated", "whole, coherent"):
            new = [r for r in acc if r["split"] == split and r["variant"] == v]
            print(split, v, "against one half:", common.paired(base, new))

    cases = {f"{s:g} s": dict(measure_s=s) for s in (2, 4, 5, 6, 8, 10.6496, 21.2992)}
    table = energy_table(cases)
    write_csv("window_energy.csv", table)
    for r in table:
        print(r)


if __name__ == "__main__":
    main()
