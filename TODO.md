# TODO

- [ ] Read the [sensor node latency and CAN Edge integration plan](docs/superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md) when scheduling the next work packages. Start with **A** (reconcile the two active firmware worktrees) and **B** (ingest the existing tap recording on the Pi). **C** can start offline. Record ownership, dependencies and verification results in the plan as work proceeds.
- [ ] Implement stage A of the [baseline v2 design](docs/firmware/baseline-v2-design.md#9-stages-and-acceptance) in the firmware (`main/monitor.cpp`): window-value statistics with `lo`/`hi` quantiles, fixed and continuous modes, adjustable learning time and horizon, and the v2 STATUS group the live view reads. A slow load cycle must lie inside this band, as section 1 of the design requires. Prerequisite: the simulator work and the design note on `claude/detection-demo` are committed and merged. Accept with the stage A checks of the design.
- [ ] Rethink the load-cycle model of the XYZ Live simulator (`tools/xyz-live.html`) before it goes into the firmware. Do not port it as it is:
  - The simulator freezes period and phase after arming and predicts from the time since session start. The period estimate resolves only about 0.4 % with 2 min of learning, so the predicted phase drifts by a sizeable part of a cycle within hours and would raise false phase-shift events. Sensor clock tolerance and real period jitter add to this. Track the phase continuously instead and freeze only offset, amplitude and residual width as the reference.
  - Freezing contradicts the continuous mode and adoption rules of the design (sections 3 and 5). Decide how both fit together.
  - The brute-force frequency scan over all stored learning windows does not scale to long learning times. Use a periodogram or FFT over a bounded RMS ring with an upper period limit.
  - Make the cycle model opt-in (for example `trigger cycle on`). Report a phase deviation as a slow timing notice, not as an event with raw data.
  - Set the fit thresholds and margins from a real recording with a load cycle, not from the synthetic 47 s sine. Consider one band per operating state or a cycle-start signal from the gateway instead ([design section 11](docs/firmware/baseline-v2-design.md#11-open-points)).
  - Prerequisite: stage A above. Plan how to reproduce a phase shift on hardware before using it for acceptance.

The [sensor node concept](docs/firmware/sensorknoten-konzept.md#12-open-points) tracks the broader firmware backlog.
