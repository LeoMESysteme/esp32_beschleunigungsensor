"""python -I test_chain.py [<docs/lokal/datasets>]   The wrapper changes nothing but the orders."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
import chain                            # noqa: E402
from chain import analysis, rd          # noqa: E402


def synthetic(rpm=1500, seconds=10.65, order=3.6, seed=1):
    rng = np.random.default_rng(seed)
    n = round(seconds*analysis.FS)
    x = .011*rng.standard_normal(n)
    t = np.arange(400)/analysis.FS
    ring = np.exp(-t/.001)*np.sin(2*np.pi*3000*t)
    for at in np.arange(.01, seconds-.05, 60/rpm/order):
        i = round(at*analysis.FS)
        x[i:i+400] += .08*ring
    return x


def test_same_as_original():
    x = synthetic()
    for mode in ("keep", "remove"):
        a = analysis.analyse(x, rd.uniform(len(x), 1500), 1, whole_orders=mode)
        b = chain.analyse(x, 1500, analysis.orders(analysis.GEOMETRY), whole_orders=mode)
        assert a["components"] == b["components"]
        assert a["components"]["BPFO"]["suspect"]
    assert analysis.orders(analysis.GEOMETRY)["BPFO"] == 3.6       # restored


def test_shaft_ratio():
    assert chain.shaft_ratio(dict(BPFO=4.88, BPFI=7.11, BSF=1.99, FTF=.4))[0] == 1
    r, n = chain.shaft_ratio(dict(BPFO=27.59534, BPFI=41.2605934, BSF=12.8, FTF=2.11864424))
    assert n == 13 and abs(r-5.2966) < 1e-3
    r, n = chain.shaft_ratio(dict(BPFO=8.331685, BPFI=13.5219145, BSF=5.4, FTF=1.038046))
    assert n == 8 and abs(r-2.7317) < 1e-3


def test_known_file(data):
    rec = rd.load_cwru(Path(data)/"cwru"/"131.mat")
    x = rd.to_node_rate(rec["x"], rec["fs"])
    row = rd.evaluate(rec, x, rd.uniform(len(x), rec["rpm"]), rd.FIXED, "nominal", "fixed")
    new = chain.measure(rec["x"], rec["fs"], rec["rpm"], analysis.orders(rec["geometry"]))
    assert all(row[f"db_{k}"] == new[f"keep_db_{k}"] for k in chain.KEYS)


if __name__ == "__main__":
    test_same_as_original()
    test_shaft_ratio()
    if len(sys.argv) > 1:
        test_known_file(sys.argv[1])
    print("ok")
