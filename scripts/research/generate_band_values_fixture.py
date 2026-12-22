"""Regenerate the host fixture: python -m scripts.research.generate_band_values_fixture."""

from pathlib import Path

import numpy as np

from scripts.research import band_energy as be


def power_sums(case, axis, segments):
    """Build the same deterministic spectra as band_values_test.cpp."""
    power = np.zeros(be.BINS, np.float32)
    if case == "edges":
        for i, edge in enumerate((5, 82, 410, 984, 1844)):
            power[edge - 1:edge + 1] = ((axis + 1) * (4 * i + 1), (axis + 1) * (4 * i + 3))
    elif case == "sine":
        # A bin-centred sine under a periodic Hann window has power in three bins.
        for band, center in enumerate((41, 246, 696, 1229)):
            side = (segments * ((axis + 1) * (band + 1) * be.N / 256) ** 2)
            power[center - 1:center + 2] = (side, 4 * side, side)
    elif case == "noise":
        state = axis + 1
        for bin_index in range(be.BINS):
            state = (1664525 * state + 1013904223) & 0xFFFFFFFF
            power[bin_index] = (state >> 24) * (1 + axis * segments)
    return power


def main():
    bins = be.band_bins(be.MOUNTS["machine"])
    rows = []
    for case, segments in (("edges", 3), ("sine", 5), ("noise", 4), ("silence", 5)):
        for axis in range(3):
            values = be.bands_from_power(power_sums(case, axis, segments), segments, bins)
            rows.append(" ".join(f"{float(value):.9g}" for value in values))
    path = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "band_values.txt"
    path.write_text("\n".join(rows) + "\n", encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
