"""Case 5: is the line of the pump's ball fault the ball or the shaft?

    python -I pump_ball.py <docs/lokal/datasets>

Added after the first run (protocol log). The spin order is 1.99 in the file,
so its lines (1.99, 3.98) lie next to the shaft orders 2 and 4. For every
labelled record the line positions are measured finely (zero padded spectrum,
Hann window, parabola through the peak): in the envelope of 2 to 4 kHz near
2, 4, 6 and 8 orders, and the shaft lines 1x and 2x in the raw signal, which
correct the speed of the file. Writes results/pump_ball.csv.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
from scipy import signal                # noqa: E402
import chain                            # noqa: E402
from run_records import write           # noqa: E402


def fine(x, fs, centre, reach):
    """(frequency, amplitude over the median around it in dB) of the largest peak."""
    n = 32*len(x)
    a = np.abs(np.fft.rfft((x-x.mean())*np.hanning(len(x)), n))
    f = np.fft.rfftfreq(n, 1/fs)
    near = np.flatnonzero(abs(f-centre) <= reach)
    i = near[np.argmax(a[near])]
    l, c, r = np.log(a[i-1:i+2])
    side = (abs(f-centre) > 3*fs/len(x)) & (abs(f-centre) < 1.5*reach+30)
    return f[i] + .5*(l-r)/(l-2*c+r)*(f[1]-f[0]), 20*np.log10(a[i]/np.median(a[side]))


def main(data):
    s = next(s for s in chain.load_sca(data, 5, "test"))
    rows = []
    for i, x in enumerate(s["x"]):
        fs, rpm = s["fs"][i], s["rpm"][i]
        shaft = rpm/60
        sos = signal.butter(4, (2000, 4000), btype="bandpass", fs=fs, output="sos")
        env = np.abs(signal.hilbert(signal.sosfiltfilt(sos, x)))
        row = dict(time=s["time"][i][:19], label=int(s["label"][i]), rpm=round(rpm, 2),
                   step_orders=round(fs/len(x)/shaft, 4))
        for k in (1, 2, 6, 7):      # 6 and 7: look at more shaft lines of the raw signal
            f, db = fine(x, fs, k*shaft, .03*k*shaft if k < 3 else .03*3*shaft)
            row[f"raw{k}_order"], row[f"raw{k}_db"] = round(f/shaft, 4), round(db, 1)
        for k in (1, 2, 3, 4, 6, 8):
            f, db = fine(env, fs, k*shaft, .06*shaft)
            row[f"env{k}_order"], row[f"env{k}_db"] = round(f/shaft, 4), round(db, 1)
        rows.append(row)
    write(chain.HERE/"results"/"pump_ball.csv", rows)
    for r in rows:
        if r["label"] > 0:
            print(r["time"][5:16], r["rpm"], *(f"raw{k} {r[f'raw{k}_order']:.4f}({r[f'raw{k}_db']:.0f})" for k in (1, 2)),
                  *(f"env{k} {r[f'env{k}_order']:.4f}({r[f'env{k}_db']:.0f})" for k in (1, 2, 3, 4, 6, 8)))


if __name__ == "__main__":
    main(sys.argv[1])
