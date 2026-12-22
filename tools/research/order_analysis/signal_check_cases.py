"""Golden fixtures of the C++ signal check (main/signal_check.cpp) from the Python prototype.

    python signal_check_cases.py           writes tests/fixtures/signal
    python signal_check_cases.py --check   compares with the files, for reviews

Reference: usable_cycle() in ../detection_improvements/ext_checks.py, unchanged, on raw counts
at the sensor rate with the full scale of 32768 counts. All signals are simulated. The cases sit
on both sides of every limit.
"""
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"detection_improvements"))

import numpy as np          # noqa: E402
import ext_checks           # noqa: E402

RATE = 80000/3
FULL = 32768
BLOCK = round(.05*RATE)
TEXTS = ("signal: invalid samples", "signal: flat", "signal: clipped", "signal: dropout",
         "signal: far below the learned level", "signal: single knock")
HEAD = "name,problems,samples,clipped,longest_run,blocks,rms_counts,peak_ratio"


def expect(x, reference=0.):
    """The numbers of signal_check::Report for int16 counts."""
    x = np.asarray(x, np.int16)
    reasons = ext_checks.usable_cycle(x, RATE, full_scale=FULL, reference_rms=reference or None)
    bits = sum(1 << TEXTS.index(r) for r in reasons)
    clipped = int(np.sum(np.abs(x.astype(int)) >= ext_checks.LIMITS["clip_level"]*FULL))
    run = ext_checks.longest_flat(x, 0)
    if bits & 3:
        return bits, len(x), clipped, run, 0, 0., 0.
    y = x - x.mean()
    ratio, blocks = ext_checks.knock(y, RATE)
    return bits, len(x), clipped, run, blocks, float(np.sqrt(np.mean(y**2))), float(ratio)


def pack(cases):
    out = [b"SIG1", struct.pack("<I", len(cases))]
    for _, x, reference in cases:
        x = np.asarray(x, "<i2")
        out += [struct.pack("<Id", len(x), reference), x.tobytes()]
    return b"".join(out)


def counts(y):
    return np.clip(np.round(y), -FULL, FULL-1).astype(np.int16)


def cases():
    rng = np.random.default_rng(20261222)
    n = 12*BLOCK + 7                        # twelve blocks and a rest that no block takes
    still = lambda k=n: rng.normal(0, 80, k)            # noqa: E731
    moving = lambda y: y + (np.arange(len(y)) % 2)      # noqa: E731
    out = [("healthy", counts(still()), 0.), ("healthy with 1 g at 2 g range", counts(still()+16393), 0.),
           ("negative offset", counts(still()-16393), 0.)]

    def rails(name, k, value):
        y = still()
        y[rng.choice(n, k, replace=False)] = value
        out.append((name, counts(y), 0.))

    limit = int(ext_checks.LIMITS["clip_share"]*n)      # 8 samples are allowed
    rails("rail at the allowed share", limit, 32767)
    rails("rail one sample above", limit+1, 32767)
    rails("negative rail", limit+1, -32768)
    rails("just below 98 percent", limit+1, 32112)
    rails("just at 98 percent", limit+1, -32113)

    for held in (79, 80, 81, 800):
        y = moving(counts(still()).astype(int))
        y[5000:5000+held] = 7
        y[4999], y[5000+held] = 9, 9
        out.append((f"held for {held} samples", y.astype(np.int16), 0.))
    y = moving(counts(still()).astype(int))
    y[-80:] = 7
    y[-81] = 9
    out.append(("held at the end", y.astype(np.int16), 0.))
    out += [("flat", np.full(n, 16393, np.int16), 0.), ("flat at the rail", np.full(n, 32767, np.int16), 0.),
            ("99 samples", counts(still(99)), 0.), ("100 samples", counts(still(100)), 0.)]

    y = counts(still())
    rms = float(np.std(y.astype(float)))
    out += [("at 0.31 of the learned level", y, rms/.31), ("at 0.29 of the learned level", y, rms/.29)]

    def knocks(name, factor, blocks):
        # A flat base of alternating counts makes the median peak exact.
        y = np.where(np.arange(n) % 2, 100, -100)
        for b in blocks:
            y[b*BLOCK+50:b*BLOCK+52] = (round(100*factor), -round(100*factor))
        out.append((name, y.astype(np.int16), 0.))

    knocks("knock of 5.9 median peaks", 5.9, (4,))
    knocks("knock of 6.1 median peaks", 6.1, (4,))
    knocks("large knock in three blocks", 20, (2, 3, 4))
    knocks("large knock in four blocks", 20, (2, 3, 4, 5))
    knocks("impact in every second block", 20, range(0, 12, 2))
    y = np.where(np.arange(n) % 2, 100, -100)
    y[-3:] = 3000
    out.append(("knock in the rest after the last block", y.astype(np.int16), 0.))
    y = still(7*BLOCK)
    y[100] = 5000
    out.append(("knock in fewer than eight blocks", counts(y), 0.))
    y = still()
    y[3*BLOCK:3*BLOCK+40] = 32767
    y[8*BLOCK:8*BLOCK+90] = 0
    y[8*BLOCK-1] = y[8*BLOCK+90] = 5
    out.append(("clipped, held and a knock", counts(y), 10*FULL))
    return out


def build():
    c = cases()
    lines = [HEAD] + [f"{name.replace(',', ';')}," + ",".join(f"{v:.17g}" if isinstance(v, float) else str(v) for v in expect(x, ref))
                      for name, x, ref in c]
    return {"cases.bin": pack(c), "cases.csv": ("\n".join(lines)+"\n").encode()}


def main():
    folder = HERE.parents[2]/"tests"/"fixtures"/"signal"
    files = build()
    if "--check" in sys.argv:
        bad = [n for n, data in files.items() if not (folder/n).exists() or (folder/n).read_bytes() != data]
        print("differs: " + ", ".join(bad) if bad else "fixtures are current")
        sys.exit(bool(bad))
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder/name).write_bytes(data)
        print(f"{name}: {len(data)//1024+1} KiB")
    print(files["cases.csv"].decode())


if __name__ == "__main__":
    main()
