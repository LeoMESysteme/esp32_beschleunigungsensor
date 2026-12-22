# Independent review of the detection improvement study

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Signal features](features_findings.md) · [Relative alarm](relative_findings.md) · [Rules](rules_findings.md) · [Speed](speed_findings.md) · [Window, band, axes](window_findings.md) · [Extensions](ext_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | Do the numbers of the six work packages hold, and what are they evidence for? |
| Data | The cached public recordings and simulated windows of the study, scored again independently |
| Result | Every number that was run again matches. All 18 Paderborn false calls are one 100 Hz line on one bearing, so four proposals claim the same gain |
| Outcome | The verdicts were taken over into the [summary](../../../../docs/research/bearing-detection-improvements.md). They overrule the recommendations in the other records, above all "adopt" for the relative alarm |
| Rebuild | Not possible from the repository: the review scripts were not kept. The tables it checked are rebuilt by the scripts of the other records |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). The *notch* skips lines at whole multiples of the shaft speed ([rules](rules_findings.md)); *envelope mean removal* removes them before the spectrum ([signal features](features_findings.md)). *K001*, *KA04* and *KI18* are the healthy, outer ring and inner ring bearing of Paderborn.

Reviewer pass, 2026-12-21. Read-only: no existing file was changed. Re-runs used the record cache and the simulated caches with `python -I`; the scratch scripts are outside Git (`scratchpad/review/a_relative.py`, `b_envmean.py`, `c_controls.py`, `d_sim.py`, `e_ottawa.py`, `f_uored.py`). Paderborn numbers are **Paderborn (CC BY-NC; clarify with KAt before product use)**.

## In short

- **Every number I re-ran matches the findings files.** The arithmetic is right. The problems are in what the numbers are evidence for.
- **The headline gain is one artefact.** All 18 Paderborn healthy false calls on the test part are one line at 100 Hz (twice the mains) on one bearing (K001), which is order 4.000 only because 1500 rpm is mains-synchronous. The notch, the envelope mean removal, the mains mask and the relative verdict each remove that same line. It is one result, not four.
- **The Paderborn test half is not held out for the notch.** `docs/research/real-bearing-data.md` (commit `1be6d54`, 13:23) already printed the notch result on measurements 11–20 (K001 18 → 0, KI18 alone 30 → 34, KA04 39) before the split was committed (`a25b8c0`, 13:38).
- **The relative verdict's "25 of 53 → 0 of 53, 0 worse" does not hold as evidence.** 18 are the 100 Hz line, 7 are UORED sub-windows scored against the same 10 s record. A negative control shows that this protocol silences damaged bearings just as well (19 of 19). The verdict also silences all Ottawa outer race records, which the metric hides.
- **What survives independently on real data:** 4 test records (13 with the tune part) of one bearing, KI18, where the notch or the envelope mean removal takes away an extra outer race suspect at order 3.000. Plus the simulated whole-order cases.
- **Nothing here supports "clearly more accurate on held-out public data" as a general statement.** It supports: "on the Paderborn rig, a mains line and a shaft line that sat in bearing windows are removed, at a small simulated cost".

## Issues, ranked

| # | Severity | Issue | Evidence |
| ---: | --- | --- | --- |
| 1 | **invalidates** (the UORED and CWRU part of the relative claim) | Reference and scored healthy cycle are sub-windows of the same 10 s record. The test measures stationarity within a record, not healthiness | Negative control (`c_controls.py`): take the first three sub-windows of a **damaged** record as its "healthy reference" and score the fourth. The rise test removes every suspect in 9 of 9 UORED test records and 10 of 10 tune records that had one, and in 6 of 7 CWRU files. The healthy cycles rose by −1.8 to +1.5 dB against a threshold of 5.8 dB (n = 3) |
| 2 | **invalidates** (the "held-out" label for the notch, and for the mains mask as a "held-out confirmation") | The test-half result was published before the split was registered | `real-bearing-data.md` line 192: "K001 had 22 false calls in measurements 1–10 and 18 in 11–20; with the notch 0 and 0. KI18 right only: 31 and 30 with package R, 40 and 34 with the notch". Same split, same numbers as `rules_findings.md` |
| 3 | **weakens** (three proposals) | One artefact counted as the main win of four proposals | Re-run: all 18 test and 22 tune false calls are the rolling element suspect at exactly 4.0000, only at 1500 rpm. At 900 rpm K001 has the 100 Hz line (order 6.67) at 20.5 to 21.0 dB in 20 of 20 records and 3.8 to 4.8 dB at order 4. KA04 and KI18 have no 100 Hz line (0 to 7 dB) |
| 4 | **weakens** (relative verdict) | "Found unchanged, 0 worse" hides lost alarms. `common.paired` ranks `wrong` and `missed` equally, so wrong → missed counts as "same" | Any suspect on a damaged cycle: Ottawa test 14 of 16 → 10 of 16, tune 23 of 29 → 18 of 29. All valid outer race records go silent (test 4 of 4, tune 5 of 6). Pooled test: 153 of 188 → 149 of 188 |
| 5 | **weakens** (all Paderborn and Ottawa claims) | Tune and test are repeat measurements of the same bearings | Paderborn: 1 healthy, 1 outer, 1 inner bearing in both parts. Ottawa: 1 bearing per class. The split protects against fitting measurement noise, not against fitting a bearing or a rig |
| 6 | **weakens** (envelope mean removal) | The analyst's reduced simulation left out the geometry with the clearest regression | Full set: "13 balls at 25°" wrong 1 → 7 and 0 → 7 of 702. "Two faults" group wrong 9 → 18 over both sets. Gross 21 new wrong and 26 new missed windows of 11,340, hidden in the net totals |
| 7 | **weakens** (every "0 false in simulation") | The simulated set cannot test the false-call fixes | Baseline healthy false is 0 of 810 in both sets. No mains or fixed-Hz line, one bench background recording for reference and scored windows. The relative verdict and the mains mask have nothing to remove |
| 8 | **weakens** (Ottawa outer race at 3.40) | Not held out in a useful sense, and the window coincides with another line | Same physical bearing in all trials. Search range and idea came from all 12 records. Inner race records have a line at 3.41 to 3.44 (inner race order − 2) that is three times stronger (median 1385 µg against 450 µg) |
| 9 | **weakens** (UORED as evidence for anything) | File speeds are wrong | My own comb check: 31 of 60 records more than 3 % off. Test bearing 19 is 35 % off, 14 and 15 are 3 to 4 % off. The speed analyst's finding that the UORED inner race "found" is a speed artefact stands |
| 10 | **weakens** (notch) | The simulated `fresh` set was used to choose the notch form | `scratchpad/r_s1.py` (13:46) scores every notch candidate on `confirm` and `fresh`. `rules_findings.md` compares snap 0.5, 1 and 2 on both. `fresh` is not fresh for the rules package |
| 11 | minor | `notch_keep_comb` was added after a look at Paderborn spectra with a free split argument | `scratchpad/r_t8.py` (13:53, `split=sys.argv[2]`), option first appears 13:55. No effect in 2–4 kHz (identical counts with and without) |
| 12 | minor | Rejection: level rule is self-referenced on 21 healthy records; knock limit set with test statistics on screen (acknowledged) | `ext_reject.references()`: a UORED healthy record and CWRU file 98 are their own reference |
| 13 | minor | The low-confidence policy for ball and cage is counted as "31 better, 3 worse" | It can only delete ball and cage suspects. The count is a property of the rule, not a measurement |
| 14 | minor | The freeze of the relative threshold cannot be proven from file times (all 14:02) | But `scratchpad/relative_frozen_before.json` (14:01) equals `relative_frozen.json` except a note line, both logs are identical, and the exploration script reads the tune part only. I accept the freeze |

## 1. Leakage

**Clean, as far as the evidence goes:**

- Split commit `a25b8c0` (13:38:42) holds only `common.py` and `build_cache.py`. All analyst files are untracked and dated 13:43 or later.
- Relative verdict: no reference contains a scored cycle (`relative_protocol.py`, re-implemented independently in `a_relative.py` with identical counts). In the combined stack the reference comes from the same chain as the scored cycle (`relative_combined.evaluate`, `ref_chain`).
- The exploration scripts of the relative, rules and speed analysts in the scratchpad filter on `split == "tune"`, with the exceptions below.

**Post-hoc looks the analysts did not list:**

- **The prior study saw everything.** Every idea tested here came from `real-bearing-data.md`, which scored all 368 records: the line at 4.000, the notch, "alarm on a rise of about 6 dB" (from all 20 UORED bearings, in-sample), Ottawa outer race 0 of 12. The frozen relative threshold (5.2 to 7.1 dB) lands on that earlier in-sample value. The split holds out parameter values, not designs.
- **The brief gave every analyst the test baseline per data set and fault type.** Each proposal was aimed at failures known to be in the test part.
- **Notch on measurements 11–20:** issue 2.
- **Simulated `fresh` set:** issue 10.
- **Ottawa:** `speed_ottawa_slip.py` computes and prints the carrier of all 60 records, test trials included, in the run that scores them. The parameter 3.400 is the tune median, but the search range 3.2 to 3.7 and the decision to redefine the outer race order were made with all records in view.

**The three questions asked:**

- *Reference learned from scored cycles or another chain?* No.
- *UORED and CWRU sub-windows of one record used as reference and as test?* Yes, by design, and that voids the result (issue 1).
- *Is "0 worse" structural?* On healthy cycles, yes: the verdict can only delete suspects, so a healthy cycle can only improve. On damaged cycles a loss is possible, and it happens on Ottawa, but the paired metric does not count it (issue 4).

## 2. Coincidence: what survives once the 100 Hz line is counted once

Test part, records that improved against package R:

| Proposal | Claimed | The 100 Hz line on K001 | Structural or noise | Independent remainder |
| --- | ---: | ---: | --- | --- |
| Whole-order notch | 22 | 18 | – | **4**: KI18 extra outer race suspect at 3.0000 removed (3 in N15_M07_F10, 1 in N15_M01_F10) |
| Envelope mean removed | 23 | 18 | 1 (one inner ring record missed → found) | **4**: the same KI18 records |
| Mains mask | 19 | 18 | 1 (UORED healthy 8 → 7) | **0** |
| Relative verdict | 26 | 18 | 7 (UORED sub-windows, issue 1) | **1** (one UORED outer race sub-window extra → alone), against 4 lost Ottawa alarms |
| Combined stack F | 33 | 18 | 7 + 1 | 4 + 3 single records |

- **KI18 at order 3 is real independent evidence, of a modest kind.** The line is a shaft harmonic of the load-zone modulation of the inner race fault (median contrast 15 to 16 dB at order 3 at 1500 rpm, 6 dB at 900 rpm). The mains mask does not touch it. It is 4 test and 9 tune records of one bearing, and the gain is "right part alone" instead of "right part with another", not a detection or a false alarm.
- **The 100 Hz line straddles the threshold.** K001 rolling element scores at 1500 rpm: minimum 12.0, median 16.6, maximum 19.8 dB, 40 of 60 at or above 16 dB. "45 % false calls" is one line about 1 dB above the limit.
- **The notch fixed it by coincidence.** On a machine that does not run at a mains-synchronous speed the notch does nothing for this line. The mains mask is the causally right fix. The identification as a mains line is convincing (900 rpm check above); the claim that the test half confirms it "held out" is not.

## 3. Multiple comparisons and small n

About 80 variants were read on the same test part (relative 13 frozen plus rotations, features 21, rules about 15, speed about 10, window and extensions the rest).

| Claim | Paired changes | Sign test, two-sided | Survives Bonferroni (× 80)? | Effective n |
| --- | --- | ---: | --- | --- |
| Paderborn healthy 18 → 0 of 40 | 18 better, 0 worse | 8 × 10⁻⁶ | formally yes | **1 bearing, 1 line**; by condition 3 of 3, p = 0.25 |
| KI18 alone 30 → 34 (notch), 30 → 35 (envelope) | 4 or 5, 0 | 0.125, 0.063 | no | 1 bearing |
| Paderborn inner found 34 → 35 | 1, 0 | 1.0 | no | noise |
| UORED healthy 7 → 0 of 8 (relative) | 7, 0 | 0.016 | no | void (issue 1) |
| UORED healthy 8 → 7 or 6 (mains masks, cepstrum) | 1 or 2, 0 | 1.0, 0.5 | no | noise |
| Ottawa outer 0 → 4 of 4 at 3.400 | 4, 0 | 0.125 | no | 1 bearing |
| Ottawa outer alarms 4 → 0 (relative) | 0, 4 | 0.125 | no | 1 bearing |
| CWRU alone 0 → 5 of 7 (cepstrum) | 5, 0 | 0.063 | no | 1 rig, known from the literature |
| Band per installation, Paderborn inner 34 → 39 | 5 found, 4 alone | 0.004 | no (0.3) | 1 bearing; leave-one-out picks another criterion |
| Rejection 0 of 172 clean | – | – | – | upper bound 2.2 % only if records were independent |

- **Within noise:** every difference on Ottawa (4 healthy, 4 per fault type), CWRU (1 healthy) and UORED, and every single-record difference on Paderborn.
- **The Wilson interval "0 of 40 [0, 8.8 %]" is too narrow.** It treats 40 repeat measurements of one bearing as 40 bearings.

## 4. Independence and generality

| Data | What the split separates | What a result generalises to |
| --- | --- | --- |
| Paderborn | repeat measurements minutes apart, same 3 bearings, same mounting | this rig and these 3 assemblies. The 100 Hz line exists only in the K001 series, so "K001 against KA04 and KI18" also contains a session difference |
| Ottawa | trials of the same bearing | one bearing per class |
| UORED, whole records | different bearings on one rig (the only real hold-out) | weak: speeds wrong in half of the records, bearing type assumed |
| UORED and CWRU sub-windows | nothing (same record) | nothing about cycle-to-cycle behaviour |
| CWRU | never tuned on | 8 files, 1 healthy |

- **Relative verdict:** no data set has a healthy reference and a later healthy cycle that are separated by more than minutes. The risk the method lives or dies by (drift, remounting, load and temperature) is untested. In Paderborn, Ottawa and CWRU the "rise" of a damaged cycle is the difference between two bearings and mountings. At 900 rpm that margin is thin: the damaged line stands 7.3 to 9.2 dB above K001 against a threshold of 5.2 dB (z 3.5 to 4.2 against 2.5); at 1500 rpm 20 to 27 dB.
- **Notch and envelope mean removal:** one inner ring bearing shows the order-3 effect. No second healthy bearing was available to show that nothing else appears.

## 5. Simulation

- **Healthy windows cannot fail.** 0 of 810 healthy windows have a suspect in the baseline, so no variant can show a healthy gain or a healthy loss that is driven by a fixed line. The mains mask is tested only for its cost (worst case missed +31 and +42 of 5670), the relative verdict not at all: with no line in the healthy reference, any line of 16 dB contrast is far above it, so "no regression" is automatic.
- **What the simulation does test:** wrong-part calls on whole-order geometries. This is real, independent support for the notch and the envelope mean removal. My re-score of both caches reproduces `whole_order_sim.csv` exactly:

| Variant | Wrong, both sets (11,340 windows) | Missed | Gross new wrong | Gross new missed |
| --- | ---: | ---: | ---: | ---: |
| package R | 339 | 871 | | |
| notch | 89 | 905 | 18 | 48 |
| envelope mean removed | 75 | 828 | 21 | 26 |

- **Where the gain is:** the group "outer at shaft order" (wrong 117 → 6 with the envelope mean removed, 117 → 21 with the notch) and the plain geometry cases. That group was built for package R to exercise exactly this collision.
- **Under-reported for the envelope mean removal:**
  - "13 balls at 25°": wrong 1 → 7 (`confirm`) and 0 → 7 (`fresh`). An inner or outer race suspect appears beside a rolling element fault in 1 of 18 windows of many cases. This geometry has a `whole` warning and is missing from `features_sim.py`.
  - "Two faults": wrong 5 → 5 and 4 → 13.
  - "13 balls at 40°" 1 → 2 in both sets, "6205-like" `fresh` 2 → 3, "inner = outer + 2" `fresh` 3 → 4 (a rolling element suspect on a cage fault).
  - Likely cause, not verified: the pattern rules no longer see the whole-order lines, so the shaft comb cannot own a line it owned before. The notch keeps the unmasked spectrum for the pattern rules; the envelope mean removal cannot.
- **`fresh` is not fresh for the notch** (issue 10). For the envelope mean removal it is: no parameter, run once.

## 6. Re-run spot checks

| Check | Findings file | My re-run | Match |
| --- | --- | --- | --- |
| Relative verdict (iii), test: false | 25 of 53 → 0 of 53 | 25 → 0 (Paderborn 18, UORED 7) | yes |
| Same, damaged: found, wrong, missed | 138, 15 → 11, 35 → 39 | 138, 15 → 11, 35 → 39 | yes |
| Same, tune | false 19 of 40 → 0; Ottawa wrong 7 → 2 | identical | yes |
| Envelope mean removed, test | healthy 18 → 0; inner 34 (30) → 35 (35); outer 39; UORED cage 1 wrong → 2 wrong | identical; 23 better, 0 worse | yes |
| Notch (`RECOMMENDED`), test | healthy 18 → 0; inner alone 30 → 34 | identical | yes |
| Mains mask, test | healthy 18 → 0; UORED 8 → 7 | identical | yes |
| Rejection, clean records | 0 of 172 test, 0 of 193 tune | 0 and 0 (without the level rule; largest knock ratio test 4.08, tune 7.01 with 36 blocks) | yes |
| Ottawa outer race at 3.400, test | 4 of 4 found, 2 alone; healthy 0 of 4 | identical; tune median 3.4002 | yes |
| `whole_order_sim.csv` totals | 166 → 34, 173 → 41; 428 → 405, 443 → 423; notch 38, 51; 439, 466 | identical | yes |
| 100 Hz line at 900 rpm | 20 of 20, 21 dB | 20 of 20, 20.5 and 21.0 dB median | yes |
| UORED file speed off by more than 3 % | 30 of 60 | 31 of 60 (my own comb search) | yes |

No mismatch.

## 7. Ottawa outer race

- **The observation is convincing.** All 10 valid outer race records have their strongest line at 3.332 to 3.453 (22 to 27 dB), with a second harmonic (15 to 24 dB), sidebands at ±2 orders and none at ±1. Inner race records look different: strongest at 5.40 to 5.44, strong ±1 sidebands, strong second harmonic at 10.8. So the records are not mislabelled inner race records.
- **The explanation is plausible, not shown.** A line family {1.4, 3.4, 5.4, 6.8} fits "fault at 3.4 with 2× modulation" and equally "fault at 5.4 with 2× modulation" by position alone; only the amplitudes favour 3.4. A drop of 3.4 to 6.7 % is large for cage slip, and the value differs by 1.7 % between trials of the same profile. Another bearing size for that specimen is not excluded. The data paper was not read.
- **The 3.400 test is a replication on the same bearing, not a held-out test.** The number is the tune median and the score was computed once, but trial 3 is the same bearing under the same profiles, and the search range and the idea came from all 12 records. Report it as "the line is stable across trials (4 of 4, interval 51 to 100 %)", nothing more.
- **It does not transfer.** 3.40 is where the inner race order − 2 sits (3.41 to 3.44). In the inner race records that line is three times stronger than the outer race carrier in the outer race records. Only the sideband rule keeps the window quiet there, and one inner race test record gains an outer race suspect. Widening the slip tolerance in general would put that sideband into the outer race window of every such bearing.
- **A side note the speed analyst did not draw:** the healthy Ottawa bearing has a line at 5.42 to 5.46 of about 231 µg against 304 µg in the outer race records. That is why the relative verdict silences those records.

## Verdict per proposal

| Proposal | Verdict | Numbers I would publish | Recommendation I would give |
| --- | --- | --- | --- |
| **Two-step verdict "rise and pattern"** | **does not hold as stated**; the mechanism is plausible and untested | Paderborn healthy 18 of 40 → 0 of 40, one bearing, reference minutes old, the same 100 Hz line the other fixes remove. Right part named: 138 of 188 unchanged. Any alarm on a damaged cycle: 153 → 149 of 188; Ottawa outer race 4 of 4 silenced. UORED and CWRU sub-window results withdrawn | **try on machine data**, not "adopt" |
| **Whole-order notch** | **holds with caveat** | Paderborn: KI18 extra suspects 4 of 4 removed on the test part (13 of 13 with tune), no detection lost; healthy 18 → 0 is the mains line. Simulation: wrong 339 → 89, missed 871 → 905 of 11,340 | adopt, if either whole-order fix is wanted; not as the fix for the false calls |
| **Envelope mean removed** | **holds with caveat** | Paderborn as the notch (the +1 found is noise). Simulation: wrong 339 → 75, missed 871 → 828, with 21 new wrong windows (13 balls at 25°: 1 → 7 and 0 → 7) | adopt one of the two after the 13-ball regression is understood |
| **Mains mask** | **identification holds; "held-out confirmation" does not** | The Paderborn false calls are a 100 Hz line (20 of 20 at 900 rpm at order 6.67). Mask: 18 → 0 of 40 on that one line. UORED 8 → 7 is noise. Worst-case simulated cost: missed +31 and +42 of 5670 | adopt as a configured option; evidence is one line on one rig |
| **Low-confidence policy for ball and cage** | **not an accuracy result** | Removes ball and cage suspects by definition; gives up the 3 ball faults found of 10 | product decision |
| **Cepstrum whitening, band per installation** | **does not hold** (the analyst says so for the first) | Fails the simulation (missed 166 → 358); single-rig gains that do not survive correction | drop for now |
| **Ottawa outer race at 3.40** | **observation holds; "held out" and the general lesson do not** | Line at 3.33 to 3.45 in 10 of 10 valid records; stable across trials | read the data paper; no rule change |
| **UORED speeds, speed tolerance** | **holds** (speeds re-checked) | 31 of 60 file speeds more than 3 % off | treat every UORED number as weak |
| **Unusable-cycle rejection** | **holds with caveat** | 0 of 172 clean test records rejected (re-run). Corruption results are synthetic and made by the rule's author | adopt as a quality state; false-rejection rate on machines unknown |
| **Wheel flat, trend, shaft lines, window length** | no accuracy claim made | as reported | as reported |

## Caveats that must appear in the write-up

1. All 18 Paderborn healthy false calls on the test part are one 100 Hz line on one bearing, 0 to 4 dB above the threshold, and four proposals remove the same line. It is one finding.
2. The Paderborn test half repeats measurements of the same three bearings, and its notch result was known before the split was registered. It is a replication, not a held-out test.
3. The interval "0 of 40 [0, 8.8 %]" counts repeat measurements as independent. The effective sample is one healthy bearing.
4. The UORED and CWRU results of the relative verdict compare sub-windows of one record and carry no evidence; the same protocol silences damaged bearings (19 of 19 on UORED).
5. The relative verdict silenced every Ottawa outer race record (test 4 of 4, tune 5 of 6). "0 worse" comes from a metric that ranks a wrong-part alarm and no alarm equally.
6. No data set tests a healthy reference that is older than minutes, a remounted sensor, or a second healthy bearing.
7. The simulated set has no false call on a healthy window in the baseline and no fixed-frequency line. It cannot confirm any false-call fix; it tests wrong-part calls and missed faults only.
8. Envelope mean removal: 13 balls at 25° goes from 1 to 7 and 0 to 7 wrong windows of 702; the two-fault cases from 9 to 18. The reduced run in `features_findings.md` did not include that geometry.
9. The simulated `fresh` set was used to choose the notch form.
10. Both whole-order fixes need the exact speed and cannot score a fault line within one spectrum step of a whole order. On the 6203 that switches the rolling element off in short windows.
11. Ottawa outer race at 3.40: same bearing in tune and test, cause not established, and the window coincides with the inner race order − 2.
12. UORED file speeds are wrong in half of the records (test bearing 19 by 35 %). The inner race "found" there is a speed artefact.
13. About 80 variants were read on one test part. Apart from the Paderborn mains line, no difference survives a correction for that, and none on Ottawa, CWRU or UORED is outside noise.
