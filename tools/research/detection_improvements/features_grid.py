"""Score every cached band spectrum of the features study with the package R
rules and keep the compact result.

    python -I features_grid.py --cache <record cache> --bands <band cache> --out <grid.pkl>

Per record and (pre-processing, band, envelope average removed or not): the
suspects, the four scores, the largest single-line contrast at the bearing
orders and the label-free band statistics. features_eval.py works on this
table alone.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import pickle
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common                                               # noqa: E402
from common import analysis, np                             # noqa: E402
import features_chain as fc                                 # noqa: E402
import features_build as fb                                 # noqa: E402


def one(args):
    meta_path, bands = args
    meta = json.loads(Path(meta_path).read_text())
    nominal = analysis.orders(meta["geometry"])
    out = {}
    for pre in fb.PRE:
        table, rev = fb.load(bands, meta["id"], pre)
        if table is None:
            out[pre] = None
            continue
        for band, entry in table.items():
            for sync, key in ((0, "env"), (1, "env_sync")):
                env = np.asarray(entry[key], float)
                scored = analysis.indicators(env, rev, nominal)
                out[(pre, band, sync)] = dict(
                    suspects=common.suspects_of(scored),
                    scores={k: scored[k]["score_db"] for k in common.KEYS},
                    peak=round(fc.bearing_peak_db(env, rev, nominal), 2),
                    **{s: float(entry[s]) for s in fb.STATS})
    return meta["id"], out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--bands", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    jobs = [(str(q), a.bands) for q in sorted(Path(a.cache).glob("*.json"))]
    with ProcessPoolExecutor(min(a.workers, 3)) as pool:
        grid = dict(pool.map(one, jobs, chunksize=4))
    with open(a.out, "wb") as f:
        pickle.dump(grid, f)
    print(len(grid), "records")


if __name__ == "__main__":
    main()
