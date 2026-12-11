# TODO

- [ ] Read the [sensor node latency and CAN Edge integration plan](docs/superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md) when scheduling the next work packages. Start with **A** (reconcile the two active firmware worktrees) and **B** (ingest the existing tap recording on the Pi). **C** can start offline. Record ownership, dependencies and verification results in the plan as work proceeds.
- [ ] Finish the acceptance of [baseline v2 stage A](docs/firmware/baseline-v2-design.md#9-stages-and-acceptance). The firmware (`main/monitor.cpp`), the v2 STATUS group, the data-port settings, `capture_xyz.py` and the v2 model in `events.py` are in main. Accepted on the bench with a still sensor: `trigger learn 30s` arms after 30 s, and 70 min with `trigger learn 10m` gave no event while `events.py check` matched the device in every window. Still open, with a person at the sensor:
  - Knock every 3 s: no event after learning.
  - Stop the vibration for 5 s: one drop event that ends.
- [ ] Check the XYZ Live view (`tools/xyz-live.html`) against the board with stage A firmware over Web Serial: it must draw the v2 band group, and it must accept an EVENT frame between the frames of a band group before the sender moves EVENT forward (package C, point 3 of the plan).
- [ ] Field basics follow-ups ([deployment profiles](docs/firmware/einsatzprofile.md#5-open-points)): evaluate the 24 h quiet test (runs 2026-12-11 18:00 to 2026-12-12 18:00, report in `docs/lokal/autonom-status.md`), verify the EN 61373 levels behind the rail presets, and set the rail thresholds from a first vehicle recording.
- [ ] Rethink the load-cycle model of the XYZ Live simulator (`tools/xyz-live.html`) before it goes into the firmware. Do not port it as it is:
  - The simulator freezes period and phase after arming and predicts from the time since session start. The period estimate resolves only about 0.4 % with 2 min of learning, so the predicted phase drifts by a sizeable part of a cycle within hours and would raise false phase-shift events. Sensor clock tolerance and real period jitter add to this. Track the phase continuously instead and freeze only offset, amplitude and residual width as the reference.
  - Freezing contradicts the continuous mode and adoption rules of the design (sections 3 and 5). Decide how both fit together.
  - The brute-force frequency scan over all stored learning windows does not scale to long learning times. Use a periodogram or FFT over a bounded RMS ring with an upper period limit.
  - Make the cycle model opt-in (for example `trigger cycle on`). Report a phase deviation as a slow timing notice, not as an event with raw data.
  - Set the fit thresholds and margins from a real recording with a load cycle, not from the synthetic 47 s sine. Consider one band per operating state or a cycle-start signal from the gateway instead ([design section 11](docs/firmware/baseline-v2-design.md#11-open-points)).
  - Prerequisite: stage A above. Plan how to reproduce a phase shift on hardware before using it for acceptance.

The [sensor node concept](docs/firmware/sensorknoten-konzept.md#12-open-points) tracks the broader firmware backlog.
