"""Regenerate the host fixture with python -m scripts.research.generate_envelope_fixture."""

from pathlib import Path

import numpy as np

from scripts.research import envelope


# Each fixture holds a signal recipe, two narrow reference RMS values and expected evidence.
# Recipes are more compact than storing the input samples as floats.
CASES = (
    ("single", 2400, 3200, 0, 2700, 0, 0, 105, .6, 0, 0, 1),
    ("weak_line", 2400, 3200, 0, 2700, 0, 0, 64, .5, 105, .02, 1),
    ("harmonic", 2400, 3200, 0, 2700, 0, 0, 105, .4, 210, .25, 2),
    ("ambiguous", 2400, 3200, 0, 2700, 0, 0, 210, .4, 315, .25, 3),
    ("alias", 2000, 3895, 100, 2500, 3395, 1, 0, 0, 0, 0, 0),
)


def render_fixture():
    time = np.arange(31_000) / envelope.RATE
    rows = []
    for case in CASES:
        name, low, high, offset, carrier, other, scale, first, depth, second, depth2, evidence = case

        def tone(hz):
            return np.sin(2 * np.pi * hz * time)

        values = offset + (1 + depth * tone(first) + depth2 * tone(second)) * tone(carrier)
        values += scale * tone(other)
        frequencies, power = envelope.reference_spectra(values, (low, high))
        rms = [np.sqrt(power[-1, (frequencies >= a) & (frequencies < b)].sum())
               for a, b in ((102, 108), (124, 132))]
        rows.append(" ".join(map(str, (name, *case[1:-1], *(f"{r:.8f}" for r in rms), evidence))))
    return "\n".join(rows) + "\n"


def main():
    path = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "envelope.txt"
    path.write_text(render_fixture(), encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
