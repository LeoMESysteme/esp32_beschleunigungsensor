"""Check the recorded research replay and the independent firmware reference."""

import os
from pathlib import Path
import unittest

try:
    import numpy as np
    from scripts import window_stats
    from scripts.research import band_energy, detection, replay
except ModuleNotFoundError as error:
    if error.name not in {"numpy", "scipy"}:
        raise
    np = None

QUIET = Path(os.environ.get("D4_QUIET_RECORDING",
                            "docs/lokal/aufnahmen/stage3-quiet60-20261204.xyz"))


@unittest.skipIf(np is None, "Install NumPy and SciPy for the D4 reference")
class EnvelopeTest(unittest.TestCase):
    def test_steady_carriers_produce_no_envelope_line(self):
        from scripts.research.envelope import reference_spectra

        time = np.arange(31_000) / 10_000
        default = (2400, 3200)
        wide = (100, 4500)
        sweeps = ((default, (2450, 3010, *range(2400, 3201, 7), 3200)),
                  (wide, (100, 115, 175, 4500)))
        failures = []
        for carrier_band, tones in sweeps:
            for tone_hz in tones:
                freqs, power = reference_spectra(np.sin(2 * np.pi * tone_hz * time), carrier_band)
                in_search = (freqs >= 10) & (freqs <= 350)
                rms = np.sqrt(power[:, in_search].sum(axis=1)).max()
                if rms >= 0.003:
                    failures.append((tone_hz, round(float(rms), 6)))
        self.assertEqual(len(failures), 0, f"Carriers exceeding the RMS floor: {failures[:6]}")

    def test_reference_finds_modulation_and_suppresses_the_folded_line(self):
        from scripts.research.envelope import reference_spectra

        time = np.arange(21_000) / 10_000
        carrier = np.sin(2 * np.pi * 2700 * time)
        modulated = carrier * (1 + 0.6 * np.sin(2 * np.pi * 105 * time))
        _, power = reference_spectra(modulated, (2400, 3200))
        legacy = detection.envelope_scores(modulated, (2400, 3200), ((102, 108),))
        _, alias = reference_spectra(np.sin(2 * np.pi * 2500 * time)
                                     + np.sin(2 * np.pi * 3395 * time), (2000, 3895))
        frequencies = np.fft.rfftfreq(1024, 1 / 1000)
        band = (frequencies >= 102) & (frequencies < 108)
        self.assertAlmostEqual(frequencies[power[0].argmax()], 105, delta=0.5)
        rms = power[:, band].sum(axis=1)**0.5
        self.assertGreater(rms.min(), 0.40)
        # Ideal real rectification scales amplitude by 2/pi after low-pass filtering.
        np.testing.assert_allclose(rms * (2 / np.pi), legacy[:, 0], rtol=0.01)
        self.assertLess(np.sqrt(alias[:, band].sum(axis=1)).max(), 0.00095)

    def test_host_fixture_is_current(self):
        from scripts.research.generate_envelope_fixture import render_fixture

        fixture = Path(__file__).resolve().parent / "fixtures" / "envelope.txt"
        self.assertEqual(fixture.read_bytes(), render_fixture().encode("ascii"))

    def test_startup_and_gap_discard_incomplete_windows(self):
        from scripts.research.envelope import reference_spectra

        with_gap = [reference_spectra(np.full(count, offset), (2400, 3200))[1]
                    for count, offset in ((10_999, 300.0), (20_999, -300.0))]
        self.assertEqual(len(with_gap[0]), 0)
        np.testing.assert_array_equal(with_gap[1], np.zeros((1, 513)))

    @unittest.skipUnless(QUIET.is_file(), "Set D4_QUIET_RECORDING to the 60 s reference capture")
    def test_recorded_modulation_ramp_and_d3_standard_band(self):
        from scripts.research.envelope import modulation_ramp, reference_spectra, SETTLE, RATE

        counts, *_ = replay.recording(QUIET)
        taps = window_stats.header_taps()
        results = replay.narrowband_trials(counts, taps)
        expected = {
            "0": ([], [], []), "0.002": ([], [], []),
            "0.005": ([], [25], []), "0.012": ([23], [16], [25]),
        }
        names = ("carrier_band", "carrier_line", "rectified_105hz")
        for amplitude, expected_times in expected.items():
            with self.subTest(amplitude=amplitude):
                trial = results[amplitude]
                self.assertEqual(tuple(trial[name]["latency_s"] for name in names), expected_times)
                self.assertEqual(trial["hilbert_105hz"]["latency_s"], expected_times[-1])
                for name in ("stage_a_window", "stage_a_100ms_peak"):
                    self.assertEqual(trial[name]["latency_s"], [])
                    self.assertEqual(trial[name]["false_episodes"], 0)

                values = modulation_ramp(counts[:, 0], taps, float(amplitude))
                freqs, power = reference_spectra(values, (2400, 3200))
                iq_score = np.sqrt(power[:, (freqs >= 102) & (freqs < 108)].sum(axis=1))[:, None]
                times = detection.decision_times(iq_score, iq_score[1:31], np.zeros(1),
                                                  np.arange(len(iq_score)) >= 31)
                latencies = times + SETTLE / RATE - 32
                expected_iq = [25.1] if amplitude == "0.012" else []
                np.testing.assert_allclose(latencies, expected_iq, atol=1e-8)

                d3 = np.array(band_energy.carrier_band(values, (2400, 4500)))[:, None]
                for relative_floor in (0, 0.25):
                    evidence, _, _ = band_energy.run_shadow(d3, np.zeros(len(d3), dtype=bool),
                                                              learn_s=30, rel_floor=relative_floor)
                    self.assertFalse(evidence.any(), f"D3 standard band with {relative_floor=}")
        self.assertTrue(all(result["false_episodes"] == 0 for result in results["0"].values()))

    def test_modulation_moves_with_a_change_of_rate(self):
        from scripts.research.envelope import reference_spectra

        time = np.arange(41_000) / 10_000
        # The rate changes at a window boundary after two complete windows.
        phase = np.where(time < 2.1, 105 * time, 105 * 2.1 + 75 * (time - 2.1))
        values = (1 + 0.6 * np.sin(2 * np.pi * phase)) * np.sin(2 * np.pi * 2700 * time)
        frequencies, power = reference_spectra(values, (2400, 3200))
        np.testing.assert_allclose(frequencies[power.argmax(axis=1)], [105, 105, 75, 75], atol=0.5)

    def test_single_impact_fits_at_most_one_window_above_the_score_floor(self):
        from scripts.research.envelope import reference_spectra

        time = np.arange(41_000) / 10_000 - 1.75
        ring = 30 * np.exp(-np.maximum(time, 0) / 0.004) * np.sin(2 * np.pi * 2700 * time)
        _, power = reference_spectra(np.where(time >= 0, ring, 0), (2400, 3200))
        np.testing.assert_array_equal((power.sum(axis=1) > 0.001**2).nonzero()[0], [1])
