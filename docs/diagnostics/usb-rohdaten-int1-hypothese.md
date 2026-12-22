# INT1 hypothesis and A/B test for the raw data fault

[Project overview](../../README.md) · [SPI and FIFO diagnosis](spi-fifo-debugging.md) · [Data path: why INT1 is off](../firmware/datenpfad-und-verarbeitung.md#why-int1-is-off)

This page holds the hypothesis that solved the FIFO tag fault. It was written on 2026-12-09 after run 138, before the test. You learn how a simple calculation from the FIFO level pointed to the INT1 output, how the test was designed, and how it ended.

**Status: confirmed on 2026-12-09.** The first test ran as runs 161-171 the same evening: with the INT1 output on, 4 of 4 runs failed, with the output off, 7 of 7 were clean. The firmware has kept the output off since then. The second test was not needed for the fix and has not been run. [Results](spi-fifo-debugging.md#165-int1-on-against-int1-off-runs-161-171)

<a id="warum-der-fifo-schwellwert-verdächtig-ist"></a>
## Why the FIFO watermark was suspicious

The firmware set the watermark to 64 entries. At 5 MHz, reading one entry of seven bytes takes about 11.2 µs. The sensor adds a new entry every 37.5 µs. So the level falls by about 0.70 entries for every entry read. From the level before a burst follows the entry at which it first drops to 63. [AN5444, section 6](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=22)

| Run | Level before the burst | Computed: below the watermark after | Measured: first sign of the fault |
| --- | ---: | ---: | --- |
| 1 | 79 | 23 entries | Data break in entry 24 |
| 2 | 93 | 43 entries | Only `0xFF` from entry 45 on |
| 5 | 93 | 43 entries | Data break in entry 43 |
| 20 | 88 | 36 entries | Wrong tag in entry 37 |

The match is not exact, for two reasons. The level was read before the burst, and more samples can arrive until the first data byte. A data byte can also be damaged before the next tag reveals it.

Later faults mostly sat at entry 4. The same calculation then expects a level of 65 to 67 at the start. When the levels were recorded in runs 161-169, they were 64 and 65. [Runs 1-5](spi-fifo-debugging.md#92-captures) · [Run 20](spi-fifo-debugging.md#102-runs-6-20)

<a id="was-die-bisherigen-tests-eingrenzen"></a>
## What the earlier tests had narrowed down

- **INT1 was still switched on inside the sensor.** In the runs with the wire removed, the firmware still wrote `INT1_CTRL = 0x08`. The output could switch at the watermark even though no edge reached the ESP. A developer in the ST community reports stable recording with the same sensor after turning the output off and reading on a timer. That report was not verified here. [ST community](https://community.st.com/mems-sensors-48/errata-sheet-for-iis3dwb-3139) · [Datasheet, `INT1_CTRL`](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=31)
- **USB load reproduced the fault over both ports.** Without open ports, five runs of 30 s were clean. In the monitoring profile, about 152 kB/s of shell replies were enough for three faults at entry 4. Faults also occurred with the USB gate, although no USB transfer was active when a burst started. [Self-test](spi-fifo-debugging.md#142-self-test-without-host-traffic-runs-96-100) · [Shell load](spi-fifo-debugging.md#145-usb-load-on-the-shell-port-runs-110-113) · [USB gate](spi-fifo-debugging.md#153-results-with-the-gate-firmware)
- **The wrong data were already in the SPI burst.** In run 20 several configuration registers appeared in the middle of the FIFO data, in the right order, among them the sensor ID `0x7B`. Other runs showed a data stream shifted by one bit. Whether both have the same cause is open. [Register map in run 20](spi-fifo-debugging.md#106-run-20-the-register-map-inside-the-fifo-burst) · [Bit shift in run 40](spi-fifo-debugging.md#123-series-a-series-resistors-runs-31-40)

<a id="erster-versuch--nur-den-ausgang-im-sensor-umschalten"></a>
## First test: switch only the output in the sensor

**Done, runs 161-171.** The plan was a diagnostic build with two settings: **A** `INT1_CTRL = 0x08` (watermark on INT1) and **B** `INT1_CTRL = 0x00` (output off). The setting is written after every sensor reset, read back, and included in the register check. Setup, USB load, SPI mode 0 at 5 MHz, the watermark and the block size of 64 entries stay the same. A and B run alternately under full USB load.

The plan also asked to read the FIFO on the same timer in both settings. The real test differed here: with INT1 on, the capture task still woke on the interrupt, with INT1 off on its 4 ms wait. So the runs alone do not separate the output from the changed read time. The earlier runs do: with the wire open, no interrupt reached the ESP, the task read on the same 4 ms wait, and the fault still occurred ([runs 31-94](spi-fifo-debugging.md#12-board-results-2026-12-09-runs-31-95)).

| Result | Conclusion planned before the test | Outcome |
| --- | --- | --- |
| A fails repeatedly, B stays clean | Keep INT1 off, read on a timer, accept with a one-hour recording | **This happened.** The one-hour recording is run 173 |
| A and B fail | Move the internal watermark at the same read rate and compare the place of the fault | – |
| A and B stay clean | The test does not separate the effect of the output yet. Cross-check with interrupt-driven reads | – |

<a id="zweiter-versuch--prüfen-ob-die-fehlerstelle-mitwandert"></a>
## Second test: does the fault move?

**Not run.** With INT1 on, the same read rate and 64 entries per block, only the watermark in the sensor changes from 64 to 56. With the same level at the start, the fault should sit about eleven entries later (8 / 0.70). Record the level at the start of every faulty burst for the comparison.

If the fault moves as computed, that confirms the link to the watermark a second time. If it stays, look at the faulty burst at the sensor pins with a short ground spring, above all SCK, CS and VDDIO, together with the INT1 edge. The D3 trigger marks the fault late: the faulty burst is the one before the burst that is running at the trigger. [Trigger and scope setup](spi-fifo-debugging.md#42-scope-trigger-on-pad-d3)

A related observation exists: at 2.5 MHz the fault moved to entries 7 to 9, at 10 MHz it stayed at entry 4, close to the calculation ([runs 155-160](spi-fifo-debugging.md#164-spi-clock-runs-155-160)).
