"""Build the band cache of the features study and prove that analyse_v2()
with its defaults equals analysis.analyse() on every cached record.

    python -I features_build.py --cache <record cache> --out <folder outside Git> [--workers 3]
    python -I features_build.py --cache <record cache> --prove

Per record and pre-processing (none, cpw = cepstrum pre-whitening, tsa = raw
synchronous average removed, tsacpw = both) one <id>__<pre>.npz with the
envelope order spectrum in 22 bands (the 21 bands of real_data.GRID and
0.5-4.9 kHz), with and without the per-revolution average of the envelope,
and the label-free statistics of each band. Derived data only; keep the
folder outside the repository.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
import common                                               # noqa: E402
from common import analysis, np, rd                         # noqa: E402
import features_chain as fc                                 # noqa: E402

BANDS = sorted(set(rd.GRID) | {fc.FULL_BAND})
PRE = dict(none=dict(whiten=False, raw_tsa=False), cpw=dict(whiten=True, raw_tsa=False),
           tsa=dict(whiten=False, raw_tsa=True), tsacpw=dict(whiten=True, raw_tsa=True))
STATS = ("kurtosis", "negentropy_time", "negentropy_spectrum")


def name(band):
    return f"{band[0]}_{band[1]}"


def one(args):
    meta_path, out = args
    meta = json.loads(Path(meta_path).read_text())
    with np.load(Path(meta_path).with_suffix(".npz")) as z:
        x, pulses = z["x"].astype(float), z["pulses"]
    for pre, options in PRE.items():
        target = Path(out)/f"{meta['id']}__{pre}.npz"
        if target.exists():
            continue
        try:
            spectra, rev, upper = fc.envelope_spectra(x, pulses, 1, meta["geometry"], BANDS, **options)
        except ValueError as exc:
            np.savez(target, invalid=np.array(str(exc)))
            continue
        arrays = dict(rev=np.array(rev), upper=np.array(upper),
                      stats=np.array([[spectra[b][k] for k in STATS] for b in BANDS]))
        for b in BANDS:
            arrays["env_"+name(b)] = spectra[b]["env"]
            arrays["sync_"+name(b)] = spectra[b]["env_sync"]
        np.savez(target, **arrays)
    return meta["id"]


def load(out, record_id, pre):
    """{band: dict(env, env_sync, kurtosis, ...)}, rev; None for an invalid window."""
    with np.load(Path(out)/f"{record_id}__{pre}.npz") as z:
        if "invalid" in z.files:
            return None, None
        stats = z["stats"]
        table = {b: dict(env=z["env_"+name(b)], env_sync=z["sync_"+name(b)],
                         **dict(zip(STATS, stats[i]))) for i, b in enumerate(BANDS)}
        return table, int(z["rev"])


def prove(cache):
    """Defaults of analyse_v2 against analysis.analyse on every cached record."""
    same = differ = outcome_same = 0
    for meta, a in common.load_cached(cache):
        x = a["x"].astype(float)
        r1 = analysis.analyse(x, a["pulses"], 1, geometry=meta["geometry"])
        r2 = fc.analyse_v2(x, a["pulses"], 1, geometry=meta["geometry"])
        ok = json.dumps(r1, sort_keys=True) == json.dumps(r2, sort_keys=True)
        same += ok
        differ += not ok
        suspects = [k for k in common.KEYS if r2["components"][k]["suspect"]]
        outcome_same += common.outcome(suspects, meta["expected"],
                                       r2["quality"]["state"]) == meta["outcome"]
    print(f"analyse_v2 defaults: {same} records identical to analysis.analyse (whole result as "
          f"JSON), {differ} differ; outcome equal to the cached baseline in {outcome_same}")
    return differ == 0


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--out")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--prove", action="store_true")
    a = p.parse_args()
    if a.prove:
        sys.exit(0 if prove(a.cache) else 1)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    jobs = [(str(q), a.out) for q in sorted(Path(a.cache).glob("*.json"))]
    with ProcessPoolExecutor(min(a.workers, 3)) as pool:
        for i, done in enumerate(pool.map(one, jobs, chunksize=4)):
            if i % 40 == 0:
                print(i, done, flush=True)


if __name__ == "__main__":
    main()
