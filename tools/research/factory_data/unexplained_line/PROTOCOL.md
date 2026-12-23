# Protocol: notice "strong line that fits no part, check bearing data or speed"

Written on 2026-12-23, before the rule was run on any record. Changes after the first run are only in the [log](#log).

**Known beforehand, so this is not a blind test:** the [factory study](../../../../docs/research/factory-bearing-data.md) names the failing inputs, where some of their lines lie (Madrid 6.14 and 8.84, HUST 6206 at 4.71, motor 2/9 beside whole shaft orders) and that two of them are 26 to 49 dB strong. The rule and its limits were written down without looking at unexplained lines of any other record.

## Rule

Input: the envelope order spectrum of `analysis.analyse(whole_orders="remove")`, the same one the diagnosis uses. Nothing in the diagnosis changes. The notice never touches a finding.

1. Take every local maximum from order 0.9 up to the end of the spectrum. Its **contrast** is the level over the median of the lines around it, with the side ranges of `analysis.contrast()`.
2. A line is **explained** when it lies
   - within 2.5 % (at least 0.65 spectrum steps) of 1, 2 or 3 times BPFO, BPFI or FTF, or of 1 to 4 times BSF, or
   - within 2 spectrum steps of a sideband, 1 or 2 shaft orders or 1 or 2 cage orders beside the strongest line of such a range, when that line has at least 10 dB.
3. Whole shaft orders are **not** explained: the diagnosis has already removed the shaft-locked part, so a line that is left there points to a wrong speed.
4. **Notice** when the strongest line that is not explained has a contrast of at least **20 dB**. One line of the text depends on its place: within 0.5 % or 1.5 steps of a whole order "check the speed", else "check the bearing data".
5. **Vote** in a time series: 3 of the last 5 usable records.

Reported beside it, not used for the verdict: limits of 16 and 24 dB.

## Records

| Group | Records | Input |
| --- | --- | --- |
| W1 | Madrid race faults F1 to F3, first window, 6 records | wrong: stand-in orders of another maker |
| W2 | HUST 6206 ball fault, 3 records | wrong: ball order of the data paper, 4.2 % high |
| W3 | motor 2/9, new bearing of case 2, drive side, 124 records, band C | wrong: nominal speed, 0.2 % low |
| W4 | HUST single race faults, 30 records of 10 bearings, all four orders times 0.92, 0.94, 1.06, 1.08 | wrong on purpose |
| R1 | factory, 2 to 4 kHz: new bearings of cases 4 and 5, both bearings of case 11 | right, healthy |
| R2 | HUST healthy, 15 records of 5 bearings | right, healthy |
| R3 | Madrid healthy, 3 records, orders measured on F4 | right, healthy |
| R4 | motor 2/9 as W3 with the speed times 1.002 | corrected, healthy |
| I1 | HUST single race faults and Madrid F1 to F3 | right, damaged; information |
| I2 | UORED healthy, 20 records | healthy, but the speeds of the set are unreliable; information |

Only records that the diagnosis accepts (state ok, usable) count.

## Criterion

The notice is **worth building** only when all of these hold:

| # | Statement |
| ---: | --- |
| N1 | W1: at least 5 of 6 records with a notice |
| N2 | W2: at least 2 of 3 |
| N3 | W3: the voted notice is on in at least half of the records |
| N4 | W4: at least 80 % of the records at each of the four factors |
| N5 | R1, R2, R3, R4: at most 5 % of the records of each group with a notice (R2 and R3: none) |
| N6 | R1: no voted notice |

A failed criterion is reported as failed. No limit is tuned afterwards.

## Log

- 2026-12-23: protocol written.
- 2026-12-23, first and only run ([summary](summary.csv), [every record](records.csv)). The rule and its limits were not changed afterwards. **The criterion is not met: N2, N4 and N6 pass, N1, N3 and N5 fail.**

| # | Result at 20 dB | Verdict |
| ---: | --- | --- |
| N1 | Madrid, wrong orders: 3 of 6 | **failed** |
| N2 | HUST 6206 ball: 3 of 3 | passed |
| N3 | motor 2/9, speed 0.2 % low: 0 of 124 | **failed** |
| N4 | HUST, orders wrong on purpose: 28, 29, 29 and 27 of 30 | passed |
| N5 | factory 0 of 421, **HUST healthy 6 of 15**, Madrid healthy 0 of 3, motor with corrected speed 0 of 124 | **failed** |
| N6 | factory: no vote | passed |

- **Seen after the run:** the same 30 damaged HUST records get the notice in 23 cases with the **right** orders too. So N4 says little: the notice reacts to a damaged bearing more than to wrong data.
- **Seen after the run:** group R2 was not free of wrong input. The ball order of the 6206 is the wrong value of the data paper, and 2 of its 3 healthy records have their line at the measured ball order (4.71 and 4.72). Those two notices are right. Without the 6206 it is 4 of 12, still a failure.
- **No other limit helps.** 16 dB: Madrid 4 of 6, motor 5 of 124, HUST healthy 12 of 15. 24 dB: Madrid 2 of 6, motor 0, HUST healthy 1 of 15.

## Rebuild

```powershell
& "<main checkout>\.venv\Scripts\python.exe" -I tools\research\factory_data\unexplained_line\unexplained_line.py "<main checkout>\docs\lokal\datasets"   # about 30 s
```
