# Results of real_data.py

Per-record scores of the order analysis on public bearing recordings, written by `real_data.py` and read by `real_data_report.py`. Derived values only (scores, line positions, outcomes); no raw signal. The write-up is [Bearing diagnosis on real damaged bearings](../../../../docs/research/real-bearing-data.md).

| Files | Source data | Licence of the source data |
| --- | --- | --- |
| `cwru_*.csv` | CWRU Bearing Data Center | none stated |
| `ottawa_*.csv` | Huang and Baddour, University of Ottawa, v2 | CC BY 4.0 |
| `uored_*.csv` | Sehri and Dumond, UORED-VAFCLS, v5 | CC BY 4.0 |
| `paderborn_*.csv` | KAt data set, Paderborn University | **CC BY-NC 4.0, non-commercial**; clarify with KAt before product use |

`*_records.csv` has one row per record, speed method, band and rule set; `*_summary.csv` counts outcomes; `*_grid.csv` is the band grid summary; `*_native.csv` the kurtogram at the original sample rate.
