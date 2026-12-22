# Results of real_data.py

Per-record scores of the order analysis on public bearing recordings, written by `real_data.py` and read by `real_data_report.py`. Derived values only (scores, line positions, outcomes); no raw signal. The write-up is [Bearing diagnosis on real damaged bearings](../../../../docs/research/real-bearing-data.md).

| Files | Source data | Licence of the source data |
| --- | --- | --- |
| `cwru_*.csv` | CWRU Bearing Data Center | none stated |
| `ottawa_*.csv` | Huang and Baddour, University of Ottawa, v2 | CC BY 4.0 |
| `uored_*.csv` | Sehri and Dumond, UORED-VAFCLS, v5 | CC BY 4.0 |
| `paderborn_*.csv` | KAt data set, Paderborn University | **CC BY-NC 4.0, non-commercial**; clarify with KAt before product use |

`*_records.csv` has one row per record, speed method, band and rule set; `*_summary.csv` counts outcomes; `*_grid.csv` is the band grid summary; `*_native.csv` the kurtogram at the original sample rate.

## explorer.csv

Written by [real_data_scores.py](../real_data_scores.py) for the overview figure and its interactive version on the website: 856 rows, one per recording and evaluation. The script stops when a verdict differs from the tables of the two studies.

| Column | Meaning |
| --- | --- |
| `evaluation` | `study`: package R as in the first test. `removed`: the same with the shaft-locked envelope removed. `mean` (Ottawa): mean speed instead of the pulses. `corrected` (UORED): shaft speed read from the signal instead of the file |
| `fault`, `expected` | condition of the bearing, and the part that should be named |
| `BPFO`, `BPFI`, `BSF`, `FTF` | score in dB |
| `owned` | parts whose line the rules give to the pattern of another part |
| `suspects` | parts named at 16 dB |
| `state` | `invalid` when the window was rejected, for example because the speed changed too much |

The Paderborn rows are derived from CC BY-NC 4.0 data, see above.
