# Protocol: artificial damage in real recordings, and a physical bearing model

Written on 2026-12-22 before any result was computed. Later changes go to the log at the end, never into the text above it.

## Part A: artificial damage in real healthy recordings

- **Hosts:** every healthy public record at the node's 10 kHz: CWRU 98 (1), Ottawa H (12, encoder with 1 pulse per revolution), UORED H (20, speed of the file), Paderborn K001 measurements 11 to 20 (40, measured speed, CC BY-NC). Measurements 1 to 10 of K001 serve only as the learned reference.
- **Damage:** the impact train of `signals.py` (ringing at 3 kHz, decay 0.7 ms, 0.5 % random slip per impact), placed at the host's true shaft angle. Outer race: constant strength. Inner race: load zone of 120 degrees, once per shaft turn. Rolling element: two impacts per spin (1 and 0.5), load zone of 120 degrees, once per cage turn.
- **Strength:** RMS of the damage in 2 to 4 kHz relative to the RMS of the host in the same band: -24, -20, -16, -12, -8, -4, 0 and +4 dB. The units of the data sets differ, so the ratio is the common scale.
- **Rules compared:** package R; R with the shaft-locked envelope removed (the rule for the firmware); and for Paderborn also the frozen two-step rule of `bearing-detection-improvements.md` section 2.4 (z >= 2.5, spread at least 2 dB, ten reference measurements).
- **Counted as found:** the damaged component is a suspect and was not one in the same host without damage. Hosts that already name the component are reported separately, as already false.
- **Nothing is tuned** on these results. The damage model and the rules are the ones that exist.

## Part B: physical model of the bearing

- **Model:** inner ring with shaft and outer ring with housing as two masses with two directions each, every ball as a Hertzian spring with damping, radial load, clearance, cage slip. A defect is a pit of the given width. The ball drops into it along the geometry of a sphere over two edges. No fitted impact.
- **Fixed before the comparison:** 6205 geometry, load 200 N, radial clearance 10 um, contact constant 8e9 N/m^1.5, contact damping 300 Ns/m, inner mass 3 kg, outer mass 3 kg, shaft support 2e6 N/m, housing support 5e7 N/m. Loads of 100 and 400 N and clearances of 5 and 20 um are run as a sensitivity range, not to choose the best.
- **Calibration on one file only:** CWRU 131 (outer race, 0.007 in, 6 o'clock). It sets the structural resonance between bearing and sensor (one frequency, one damping) and one gain.
- **Prediction:** model output plus the healthy file CWRU 98, for 235, 145, 106, 210, 223 and 3007, without further changes.
- **Reference to beat:** the present simple simulator, calibrated on 131 in the same way.
- **Criteria per file:** (1) RMS in 2 to 4 kHz within 6 dB of the real file; (2) score of the damaged component within 6 dB; (3) kurtosis in 2 to 4 kHz within a factor of 2; (4) correlation of the envelope order spectra, 0.2 to 12 orders, at least 0.7.
- **Verdict:** the model is kept for detection work if it meets at least 3 of 4 criteria on at least 4 of the 6 files and has a smaller mean level error than the simple simulator. Otherwise it is rejected for this use.
- **Part A again with the model:** the same strengths with impacts from the model on the hosts with constant speed, whatever the verdict, to see how much the limits depend on the impact shape.

## Log

- 2026-12-22, before the first complete run: the model runs of part B were started side by side instead of one after the other, because the first attempt hit a time limit. No result had been seen. The arguments and seeds are unchanged.
- 2026-12-22, after the result of part B (rejected): `checks.py` added. It is exploratory and changes no verdict: time step, rate of the impacts, fifteen other resonances, and the strength of the real faults on the scale of part A.
- 2026-12-22: the fit of file 131 stopped at the lower bound of the damping (0.005). The resonance check covers dampings up to 0.2.
- 2026-12-22: `model.cpp` got a compile switch for the time step and a corrected usage message. The output is identical byte for byte.
