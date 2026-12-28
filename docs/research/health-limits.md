# The planned health limits for peak and kurtosis

[Project overview](../../README.md) · [Fixed reference per state](level-reference.md) · [Baseline v2, reference and health](../firmware/baseline-v2-design.md#6-reference-and-health) · [What the three values mean](../firmware/ereigniserkennung.md#1-the-nine-channels)

**Result, 2026-12-28: the kurtosis limit is not supported, the peak limit is about as good as that of the RMS.** Kurtosis at 1.5 raised no notice on new bearings, but it stayed silent on 9 of 19 damaged bearings of two test rigs and on 9 of 10 in a pulp mill, and it showed none that RMS and peak together miss. Peak at 2.0 failed one of four criteria, the same one as the RMS. The firmware is unchanged; health levels are not built in yet.

The [design](../firmware/baseline-v2-design.md#6-reference-and-health) compares each value with a fixed reference and plans a warning and an alarm: RMS and peak at 2.0 and 4.0, kurtosis at 1.5 and 2.5. The RMS was [tested before](level-reference.md). This study asks the same of the other two.

![Two scatter charts of 69 bearing recordings. Left: the highest lasting ratio of the peak lies close to that of the RMS from 1 to 39, with two rig bearings clearly above. Right: the ratio of the kurtosis stays between 1 and about 2 while the RMS rises up to 24 times; only two rig bearings reach 6 and 9.](figures/health-limits.svg)

*Figure 1. Highest ratio to the reference that lasted for three checks, one dot per bearing. Recorded data: [SCA pulp mill](https://data.mendeley.com/datasets/tdn96mkkpt/1) (CC BY 4.0), and the run-to-failure rigs XJTU-SY and IMS.*

## Method

The [protocol](../../tools/research/health_limits/PROTOCOL.md) with its criteria was committed before the first run. The script ran again to add a column for the figure; all other results stayed the same.

- **Values as in the firmware,** over 1 s. In the mill a record counts with the median of its seconds. A record of the rigs is about 1 s long.
- **Reference:** median of the first 10 records. **Center:** median of the last 10. **Notice:** center above the limit three times in a row. On the rigs the highest axis counts.
- **Bearings:** in the mill 17 new ones, 15 other ones labelled healthy and 10 damaged; on the rigs 27, of which 19 have a documented fault.

## Results

| Criterion | Peak at 2.0 | Kurtosis at 1.5 | RMS at 2.0, for comparison |
| --- | --- | --- | --- |
| 1. Mill: at most 1 of 17 new bearings, and at most 2 of 9 machines with a healthy label | **2 and 3, failed** | 0 and 2, passed | 1 and **3, failed** |
| 2. Mill: shows damage that the RMS misses, at no higher price | 2 more damaged, 1 more new: passed | 1 more damaged, none healthy: passed | |
| 3. Rigs: early notice on at most 2 of 27 | 1, passed | 0, passed | 1 |
| 4. Rigs: finds at least 90 % of 19 | 18, passed | **10, failed** | 18 |

By the protocol a limit is *supported* when criteria 1, 3 and 4 hold: neither is, and the RMS would not be either. It is *useful beside the RMS* when criterion 2 holds: both are, each compared with the RMS alone. Kurtosis loses that use once the peak is there.

All limits in the mill, as new / other healthy / damaged bearings with a notice:

| Limit | RMS | Peak | Kurtosis |
| --- | --- | --- | --- |
| 1.3 | 2 / 5 / 8 | 3 / 5 / 9 | 0 / 2 / 1 |
| 1.5 | 2 / 5 / 8 | 2 / 4 / 7 | 0 / 2 / 1 |
| 2.0 | 1 / 4 / 4 | 2 / 3 / 5 | 0 / 1 / 0 |
| 2.5 | 0 / 2 / 3 | 0 / 2 / 3 | 0 / 0 / 0 |
| 4.0 | 0 / 2 / 1 | 0 / 2 / 0 | 0 / 0 / 0 |

At 1.5 the RMS shows 8 damaged bearings here and 7 in the [study before](level-reference.md#which-limit-separates-healthy-from-damaged), because a record now counts with the median of its seconds and not as a whole.

### Peak: about as good as the RMS

- **On the rigs both show the same 18 of 19 damaged bearings.** Peak came 53 and 11 % of the life earlier on two bearings of the IMS rig. On the other 16 the difference is at most 3 %, in both directions.
- **In the mill peak and RMS together show 6 of 10 damaged bearings,** the RMS alone 4. The price is one more new bearing, on machine 9. That notice may be right: the [bearing diagnosis](factory-bearing-data.md#two-years-of-one-motor) names the outer race of this bearing from May 2021 on.
- **The gain is small in amount.** The two bearings that only the peak shows (cases 5 and 6) had an RMS of 1.9 times the reference. An RMS limit of 1.9 alone would show them too, 7 damaged bearings in all, with the same healthy ones as RMS and peak together. This was looked at after the run, so it is no proposal for 1.9.
- **The peak can fall back.** On cases 5 and 6 it was below the limit again at the end, the RMS never was on a bearing it had shown.

### Kurtosis: quiet, but it adds nothing

- **It shows no bearing that RMS and peak together miss.** Where it warned on the rigs, one of the other two had warned before or at the same time, with one exception of 0.1 % of the life. Compared with the RMS alone it came 14 and 11 % of the life earlier on the same two IMS bearings.
- **Silent on 9 of 19 damaged rig bearings,** although their RMS rose up to 15 times. All nine belong to the XJTU-SY rig; the four damaged IMS bearings were shown. Overlapping impacts that look like noise again may be the reason, but the cause was not examined.
- **It falls back.** On 5 of the 11 damaged bearings with a notice it was below the limit again at the end. A level that follows it would return to "ok" on a damaged bearing.
- **A damaged start stays hidden.** Case 1 of the mill is damaged from its first record and has a kurtosis of about 6, against 2.6 to 3.3 on most others. Its ratio stays at 1.0. A fixed limit on the kurtosis itself would show it, but four rig bearings also start at 3.8 to 5.6, two of them without a documented fault.
- **No notice on new bearings** or in the first third of the life of a rig bearing. The two mill bearings labelled healthy with a notice had RMS ratios of 6 and 24 as well.
- **Tones did not mislead it here.** A signal of tones has a kurtosis near 1.5 and could reach the limit just by becoming noisier. All bearings with a notice started between 2.5 and 3.7.

### The two quiet cases stay quiet

Cases 1 and 4 of the mill never got louder than 1.2 times the reference. Peak and kurtosis do not show them at the planned limits either. The [bearing diagnosis](factory-bearing-data.md) named both, case 1 in a lower envelope band than the node uses.

## What follows

**Nothing was built in and no default was changed.** For stage C this needs a decision:

- **Recommended:** let RMS and peak set the health level at 2.0, and send the kurtosis ratio along for display only. In these recordings a kurtosis level would have added no bearing, and it can return to "ok" on a damaged one.
- **Simpler alternative:** the RMS alone. It is easier to explain and does not fall back, but showed 4 instead of 6 of the 10 damaged mill bearings.
- **The RMS limit is no better supported than the peak limit.** Both fail criterion 1. See the [study of the RMS](level-reference.md#which-limit-separates-healthy-from-damaged).
- The [learned bands](../firmware/baseline-v2-design.md) and events are not affected. They use peak and kurtosis for sudden changes, which this study did not look at.

## Limits

- **Not exactly the health ratio of the design.** There the center comes from the learned band, which leaves out outliers, and the level has a hysteresis of 10 %. Here it is a plain median of 10 records.
- **Four of the ten damaged mill bearings were damaged from the first record,** so their reference is not a healthy one. Of the six with a healthy start the RMS shows 3 and the peak 5.
- **All recordings were used in earlier studies.** With 10 and 19 damaged bearings one bearing changes a share by 10 or 5 points.
- **The rigs run at high overload** and fail within hours to weeks. Real damage grows more slowly.
- **Not the node's sensor.** The mill sampled at 512 Hz to 12.8 kHz. Peak and kurtosis depend on the bandwidth, and a second of the slowest machines holds only 1.5 turns.
- **Notices on bearings labelled healthy are no proven false alarms.** Some sit beside a damaged bearing.

## Rebuild

```powershell
.venv\Scripts\python.exe -I tools\research\health_limits\limits.py docs\lokal\datasets
```

It takes about 20 s. `afterwards.py` answers the later questions and `figure.py` draws the figure, both from the tables in `tools/research/health_limits/results/`, which also hold every single record of the mill. The data stays outside the repository. Tests: `tests/test_health_limits.py`.
