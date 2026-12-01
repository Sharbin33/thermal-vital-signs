# Respiratory rate v2: cross-validated search for a better estimator (development set)

**Result: no improvement found.** None of the 6 pre-approved variants met the selection rule that was fixed before the run. The dashboard is unchanged.

All numbers here are **cross-validated on the development set, not independently confirmed**:
- all 70 clips (S01–S35) were seen before the candidates were chosen, including the former confirmatory set;
- the confirmatory_v2 clips (S36–S46) were not touched.

## 0. First result (unchanged): v1 failed its preregistered test
- The v1 spectral-peak estimator (`rr_primary.py`, tag `rr-final-frozen-v2`) **failed all three preregistered criteria** on 20 confirmatory clips from 10 subjects. See `REPORT_RR_FINAL.md`.
- That verdict stands. This report is a later, development-set search for improvements and does not change it.

## 1. Why v1 fails at 20 breaths/min and above
Full evidence is in `DIAGNOSIS_V2.md`.
- **Accuracy by band:** v1 is within 2 bpm in 36 of 70 clips overall, but only 6 of 21 at 20 bpm and above, where it reads too low in 15.
- **The breathing peak usually exists but loses** to a slow component at 6–9 bpm. That component is not a half-rate echo: the wrong readings are 0.32–0.60× the label.
- **The slow component is mostly contamination:**
  - in 10 of 15 failures it is also the background patch's or the ROI motion's peak;
  - the nostril signal follows the frame's intensity range, with |r| ≈ 0.5–0.6.
- **It comes and goes within a clip.**
- **Fast breathing gives a weaker signal:** the breathing share of in-band power falls from about 0.29 to 0.17 at 20 bpm and above.
- **Not the cause:** frame rate (8.6–8.8 fps), freezes, the filter (0.99 gain at 20 bpm), the analysis window, and the choice of face region.
- **ROI placement:** the camera looks up from below the face. The box takes in the mouth or eyes, and in 2 of 13 sampled clips it sat on the chin or neck in some frames.

## 2. What was tried: the trial log
- **Variants tried: 6.** These are exactly the six the author approved: candidates 1–4 alone, plus the combinations 1+2 and 1+4. No other variant was run.
- **One pre-run design correction**, which is not a data trial: the whitening floor grid was changed from {3, 5, 8} to {6, 8, 12} bpm. A synthetic unit test showed that k = 3 is narrower than the window's main lobe and flattens a clean sine's own peak. This was fixed before any real clip was run.
- The full log, with every variant's metrics, is `validation/rr_v2/trial_log.csv`.

| # | variant | change vs v1 | configuration grid (chosen inside the training folds) | configuration chosen (count of 35 folds) |
|--|--|--|--|--|
| 1 | V1_global_regress | Regress frame p1/p99 and/or background out | {bg}, {p1, p99}, {p1, p99, bg} | {bg} 33, {p1, p99, bg} 2 |
| 2 | V2_window_median | Median of per-window peaks | windows of 15, 20, 30 s | 20 s 34, 30 s 1 |
| 3 | V3_whiten | Largest peak above the noise floor | floor ±6, 8, 12 bpm | ±12 bpm 31, ±8 bpm 4 |
| 4 | V4_motion_regress | Regress ROI centre and box area out | {cy}, {cx, cy}, {cx, cy, area} | {cy} 23, {cx, cy, area} 11, {cx, cy} 1 |
| 5 | V12_global_window | 1 then 2 | 3 × 3 | {bg}, 30 s: 30; {p1, p99, bg}, 20 s: 5 |
| 6 | V14_global_motion | 1 and 4 together | 3 × 3 | {bg, cx, cy} 34; {p1, p99, cx, cy, area} 1 |

**None of the variants uses a prior toward the mean rate or any shrinkage toward the labels.** Every variant can output any rate from 6 to 30 bpm.

## 3. Evaluation and selection rule
The rule was fixed and committed before the run, in `validation/rr_v2/SELECTION_RULE.md` (commit `5f24217`).

**Evaluation:**
- **Nested leave-one-subject-out (LOSO):** for each held-out subject, each variant's configuration is chosen by the lowest MAE on the other 34 subjects. The held-out subject is then predicted with that configuration.
- **Baseline:** the mean label of the other subjects' clips.
- **Exclusions:** the old ML ensemble was not used, because it has not been evaluated under this rule.

**A variant is eligible only if all four conditions hold:**
- **(a)** LOSO MAE ≤ LOSO-mean baseline MAE;
- **(b)** octave errors ≤ v1's;
- **(c)** within-2-bpm count on clips labelled 20 and above ≥ v1's;
- **(d)** within-2-bpm count on clips labelled below 20 drops by no more than 2 clips compared with v1. (d) was added by the author before the run.

**Among eligible variants,** the lowest LOSO MAE wins. If no variant is eligible, the result is "no improvement found".

## 4. LOSO results (70 clips, 35 subjects; development set)
**Reference values:**
- LOSO-mean baseline MAE: **4.39**.
- v1 has **7 octave errors**, which sets condition (b).
- **Band sizes:** below 12, n = 11; 12–19, n = 38; 20 and above, n = 21; paced clips, n = 35.

| estimator | MAE | RMSE | bias | within 2 bpm (of 70) | below 20 (of 49) | 20 and above (of 21) | paced, own rate (of 35) | paced, other group's rate | octave errors | ρ all (subject-perm p) | a | b | c | d | eligible |
|--|--|--|--|--|--|--|--|--|--|--|--|--|--|--|--|
| v1 (reference) | 4.30 | 6.52 | −2.17 | 36 | 30 | 6 | 17 | 16 | 7 | 0.14 (0.40) | | | | | |
| old peak counter (reference) | 3.82 | 4.82 | +0.79 | 23 | 16 | 7 | 9 | 10 | 6 | 0.39 (0.003) | | | | | |
| 1 V1_global_regress | 4.46 | 6.59 | −2.19 | 36 | 28 | 8 | 20 | 12 | 10 | 0.16 (0.16) | ✗ | ✗ | ✓ | ✓ | no |
| 2 V2_window_median | **3.80** | 5.80 | −2.20 | 34 | 27 | 7 | 17 | 14 | 6 | 0.28 (0.022) | ✓ | ✓ | ✓ | ✗ (27 < 28) | no |
| 3 V3_whiten | 6.17 | 8.55 | −0.63 | 28 | 21 | 7 | 13 | 13 | 11 | 0.01 (0.96) | ✗ | ✗ | ✓ | ✗ | no |
| 4 V4_motion_regress | 5.55 | 7.43 | −2.84 | 24 | 21 | 3 | 15 | 14 | 10 | −0.05 (0.59) | ✗ | ✗ | ✗ | ✗ | no |
| 5 V12_global_window | 4.17 | 6.14 | −1.92 | 34 | 27 | 7 | 18 | 13 | 7 | 0.18 (0.094) | ✓ | ✓ | ✓ | ✗ (27 < 28) | no |
| 6 V14_global_motion | 4.12 | 6.20 | −1.99 | 37 | 30 | 7 | 21 | 11 | 8 | 0.25 (0.032) | ✓ | ✗ (8 > 7) | ✓ | ✓ | no |

### By label band: within 2 bpm, MAE, and LOSO-baseline MAE

| estimator | below 12 (n = 11) | 12–19 (n = 38) | 20 and above (n = 21) |
|--|--|--|--|
| baseline MAE | 7.28 | 2.51 | 6.27 |
| v1 | 6, 3.16 | 24, 2.48 | 6, 8.21 |
| peak counter | 0, 7.43 | 16, 2.71 | 7, 3.90 (one clip gave no reading) |
| V1_global_regress | 7, 3.05 | 21, 3.32 | 8, 7.27 |
| V2_window_median | 5, 2.82 | 22, 2.33 | 7, 6.99 |
| V3_whiten | 4, 8.34 | 17, 4.59 | 7, 7.88 |
| V4_motion_regress | 5, 4.00 | 16, 4.10 | 3, 9.01 |
| V12_global_window | 5, 3.29 | 22, 2.92 | 7, 6.90 |
| V14_global_motion | 7, 2.68 | 23, 3.13 | 7, 6.67 |

### Reading
- **No variant fixes the main failure.** At 20 bpm and above, the best variant gets 8 of 21 clips within 2 bpm, against v1's 6. Every variant still reads far too low in most of these clips: MAE 6.7–9.0 in that band, against a baseline of 6.27.
- **The window median (2) has the lowest MAE (3.80)** and the best correlation among the variants. It misses condition (d) by one clip: 27 of 49 below 20, where 28 were needed.
- **Global plus motion regression (1+4) gets the most clips within 2 bpm (37) and the most paced clips on their own rate (21).** It misses (b) with 8 octave errors against 7.
- Under the fixed rule, **neither is selected**, and the rule is not relaxed. The gains are 1–3 clips, within noise for 35 subjects, and would be optimistic in any case.
- **The old peak counter** has a low MAE (3.82) and the best correlation. But it gets 0 of 11 clips right below 12 bpm and only 9 of 35 paced clips. It would fail (d) by a wide margin.

## 5. Candidate 4 (motion regression): clip-by-clip check against v1's correct clips
v1 is within 2 bpm in **36 clips**.

**Motion regression alone (V4_motion_regress) keeps 23 and breaks 13. It fixes 1 v1 failure (S07_paced).**

Clips broken (label → v1 → V4):

| clip | label | v1 | V4 |
|--|--|--|--|
| S08_normal | 14 | 13.3 | 19.0 |
| S08_paced | 12 | 11.9 | 22.9 |
| S12_normal | 19 | 20.0 | 9.4 |
| S13_normal | 20 | 20.9 | 8.9 |
| S15_normal | 16 | 16.7 | 18.1 |
| S16_normal | 18 | 18.0 | 9.7 |
| S17_normal | 15 | 15.9 | 11.7 |
| S17_paced | 8 | 8.6 | 17.1 |
| S21_normal | 20 | 20.1 | 15.1 |
| S27_normal | 18 | 18.1 | 8.0 |
| S28_paced | 20 | 19.6 | 17.3 |
| S31_normal | 17 | 18.1 | 10.7 |
| S35_normal | 13 | 12.0 | 8.1 |

This confirms the risk noted in the diagnosis: head motion is partly breathing, and removing it removes breathing.

**Global plus motion regression (V14_global_motion) keeps 27 and breaks 9.** Broken: S03_normal, S15_normal, S16_normal, S17_normal, S21_normal, S23_paced, S27_normal, S28_paced, S31_normal.

It fixes 10 v1 failures:
- three paced at 20 bpm: S25_paced (8.7 → 21.3), S27_paced (10.9 → 20.2), S31_paced (8.0 → 20.3);
- two paced at 8: S15_paced, S18_paced;
- S02_normal, S07_paced, S09_normal, S11_normal and S22_normal.

## 6. Per-clip LOSO predictions
**Bold** = within 2 bpm of the label. The variant columns are each variant's LOSO prediction, using the configuration chosen without that subject. C1–C4 are candidates 1–4. Full table with the chosen configurations: `result/rr_v2_loso/per_clip.csv`.

| clip | band | label | v1 | peak counter | C1 | C2 | C3 | C4 | C1+2 | C1+4 |
|--|--|--|--|--|--|--|--|--|--|--|
| S01_normal | <12 | 11 | **10.5** | 15.2 | **10.9** | **10.5** | **10.5** | **10.5** | **10.9** | **11.2** |
| S15_paced | <12 | 8 | 10.4 | 12.3 | **9.7** | 11.7 | 14.8 | 10.3 | 12.2 | **9.7** |
| S16_paced | <12 | 8 | 20.0 | 18.1 | 20.7 | **8.9** | 21.7 | 20.7 | **8.4** | 20.8 |
| S17_paced | <12 | 8 | **8.6** | 16.9 | **8.8** | 11.0 | 26.1 | 17.1 | 12.4 | **8.8** |
| S18_paced | <12 | 8 | 13.2 | 15.4 | 13.0 | 10.6 | 30.0 | 13.5 | **9.8** | **8.4** |
| S19_paced | <12 | 8 | **8.2** | 14.5 | **7.9** | **8.0** | **8.8** | **8.3** | 13.9 | **8.1** |
| S20_paced | <12 | 8 | 11.7 | 18.6 | 11.4 | 15.9 | 12.0 | 11.7 | 13.9 | 11.2 |
| S21_paced | <12 | 8 | **7.9** | 16.4 | **7.9** | 11.8 | **6.0** | **7.8** | 12.0 | **8.0** |
| S22_paced | <12 | 8 | **9.4** | 11.9 | **6.7** | **8.2** | 22.4 | **8.8** | **7.7** | **8.0** |
| S23_paced | <12 | 8 | **8.5** | 16.5 | **8.0** | **9.2** | **8.5** | **8.9** | **9.2** | 10.0 |
| S24_paced | <12 | 8 | 16.1 | 16.9 | 16.2 | 15.2 | 16.8 | 16.0 | 16.0 | 16.3 |
| S01_paced | 12-19 | 12 | 6.4 | 15.1 | 6.4 | 7.7 | 6.0 | 6.5 | 6.7 | 6.6 |
| S02_normal | 12-19 | 15 | 17.4 | 18.6 | **16.9** | 17.4 | 6.0 | 17.4 | **16.7** | **16.5** |
| S02_paced | 12-19 | 12 | **11.9** | 14.0 | **11.9** | **12.1** | **11.9** | **11.9** | **11.9** | **11.9** |
| S03_normal | 12-19 | 14 | **12.1** | 20.2 | 16.4 | 11.6 | **12.1** | **12.2** | 16.1 | 16.9 |
| S03_paced | 12-19 | 12 | **12.0** | **12.2** | **11.9** | **12.0** | **12.0** | **12.1** | **12.0** | **12.0** |
| S04_paced | 12-19 | 12 | 24.5 | 8.5 | 24.6 | **13.3** | 24.9 | 24.6 | 22.2 | 24.4 |
| S05_normal | 12-19 | 14 | **12.5** | **14.2** | **13.1** | **14.2** | **12.4** | **12.9** | **12.8** | **13.3** |
| S05_paced | 12-19 | 12 | 7.7 | 7.2 | 15.7 | 8.2 | 16.0 | 8.2 | 15.6 | 8.0 |
| S06_normal | 12-19 | 19 | 9.0 | **18.8** | 9.0 | 13.2 | 6.1 | 7.6 | 13.6 | 12.5 |
| S06_paced | 12-19 | 12 | **12.5** | 15.4 | **12.5** | **11.7** | 26.2 | **12.7** | **11.9** | **13.0** |
| S07_normal | 12-19 | 14 | 10.6 | 9.9 | 10.6 | 10.5 | 6.0 | 10.4 | 10.6 | 10.1 |
| S07_paced | 12-19 | 12 | 8.1 | **13.8** | 8.1 | 8.7 | 7.8 | **10.8** | 8.2 | **11.2** |
| S08_normal | 12-19 | 14 | **13.3** | **14.8** | **13.5** | **13.3** | **13.4** | 19.0 | **13.4** | **13.5** |
| S08_paced | 12-19 | 12 | **11.9** | **12.2** | **11.9** | **11.9** | **12.2** | 22.9 | **11.9** | **11.9** |
| S09_normal | 12-19 | 15 | 12.6 | **14.8** | 12.8 | **14.2** | 12.9 | 12.6 | **14.3** | **13.2** |
| S09_paced | 12-19 | 12 | **12.7** | 17.3 | **12.7** | **12.8** | 7.2 | **12.5** | **12.8** | **12.6** |
| S10_normal | 12-19 | 19 | 15.2 | 15.9 | 10.1 | 14.9 | 15.2 | 8.3 | 13.2 | 8.3 |
| S10_paced | 12-19 | 12 | 21.9 | 20.9 | 21.7 | 22.0 | 21.9 | 22.1 | 21.7 | 21.8 |
| S11_normal | 12-19 | 13 | 15.1 | 17.0 | **14.6** | **14.4** | 15.1 | 9.2 | **14.5** | **13.9** |
| S11_paced | 12-19 | 12 | 18.5 | 19.0 | 19.2 | 18.2 | 18.6 | 18.6 | 19.6 | 19.7 |
| S12_normal | 12-19 | 19 | **20.0** | **19.8** | **18.8** | **19.3** | **20.5** | 9.4 | **17.9** | **18.3** |
| S12_paced | 12-19 | 12 | **11.5** | 17.6 | **11.6** | **11.7** | **11.5** | **11.0** | **12.1** | **10.5** |
| S13_paced | 12-19 | 12 | **12.2** | 17.0 | **11.6** | **12.4** | **12.2** | **12.1** | **11.6** | **11.5** |
| S14_paced | 12-19 | 12 | **12.3** | **12.1** | **12.3** | **12.2** | **12.3** | **12.1** | **12.3** | **12.5** |
| S15_normal | 12-19 | 16 | **16.7** | **17.5** | 11.6 | 12.3 | 11.8 | 18.1 | 11.3 | 11.8 |
| S16_normal | 12-19 | 18 | **18.0** | 15.4 | 9.1 | 15.2 | **18.1** | 9.7 | 10.0 | 9.1 |
| S17_normal | 12-19 | 15 | **15.9** | **15.9** | 7.8 | 8.6 | 6.3 | 11.7 | 8.2 | 17.2 |
| S19_normal | 12-19 | 15 | **15.6** | 18.3 | **16.4** | **15.5** | **16.6** | **15.6** | **14.3** | **16.3** |
| S20_normal | 12-19 | 14 | **13.6** | **13.8** | **13.9** | **13.4** | **13.9** | **13.1** | **13.5** | **13.5** |
| S22_normal | 12-19 | 13 | 8.2 | 15.3 | 8.3 | **12.4** | 6.0 | 8.7 | **12.1** | **12.7** |
| S24_normal | 12-19 | 15 | 6.0 | — | 6.0 | 6.0 | 30.0 | 6.0 | 6.0 | 6.0 |
| S25_normal | 12-19 | 16 | **16.2** | **16.2** | **16.6** | **15.9** | **16.2** | **16.1** | **16.0** | **16.6** |
| S26_normal | 12-19 | 13 | **13.0** | 15.5 | **12.0** | **13.4** | 27.2 | **12.8** | **12.0** | **12.7** |
| S26_paced | 12-19 | 12 | **11.3** | 15.1 | **11.5** | **12.1** | 6.0 | **11.3** | **11.7** | **11.5** |
| S27_normal | 12-19 | 18 | **18.1** | **16.0** | 9.1 | 12.6 | 25.9 | 8.0 | 8.9 | 8.4 |
| S29_normal | 12-19 | 19 | **18.9** | **17.6** | **19.1** | **18.4** | **18.9** | **18.9** | **18.7** | **18.9** |
| S31_normal | 12-19 | 17 | **18.1** | **16.1** | **18.2** | 12.6 | **18.1** | 10.7 | 13.8 | 10.9 |
| S35_normal | 12-19 | 13 | **12.0** | 18.5 | **12.0** | **11.7** | **12.0** | 8.1 | **12.0** | **12.0** |
| S04_normal | >=20 | 22 | 9.5 | 18.4 | 9.5 | 16.2 | 9.5 | 9.4 | 10.2 | 10.3 |
| S13_normal | >=20 | 20 | **20.9** | 17.7 | **21.7** | **18.6** | **21.3** | 8.9 | 24.4 | **21.8** |
| S14_normal | >=20 | 22 | 19.1 | **21.8** | 19.0 | **22.2** | 19.1 | 19.0 | **22.5** | 18.7 |
| S18_normal | >=20 | 25 | 8.1 | 17.9 | 9.0 | 8.4 | **26.3** | 8.3 | 14.3 | 7.2 |
| S21_normal | >=20 | 20 | **20.1** | **19.1** | **20.1** | **21.0** | 6.0 | 15.1 | 17.9 | 15.7 |
| S23_normal | >=20 | 23 | **21.4** | 18.4 | **22.0** | **21.0** | **21.8** | **21.4** | **21.4** | **22.1** |
| S25_paced | >=20 | 20 | 8.7 | **20.1** | **21.5** | 13.3 | 6.0 | 9.4 | **19.0** | **21.3** |
| S27_paced | >=20 | 20 | 10.9 | 13.5 | **20.2** | 10.5 | 10.9 | 10.7 | **20.0** | **20.2** |
| S28_normal | >=20 | 29 | 20.1 | 19.6 | 20.1 | 11.7 | 19.9 | 10.8 | 11.1 | 20.3 |
| S28_paced | >=20 | 20 | **19.6** | 17.3 | **19.8** | **20.1** | **20.2** | 17.3 | **20.2** | 16.9 |
| S29_paced | >=20 | 20 | 7.8 | 14.5 | 11.4 | 11.7 | 6.5 | 8.2 | 11.6 | 8.3 |
| S30_normal | >=20 | 25 | 11.3 | 18.0 | 11.4 | 11.7 | 29.1 | 11.0 | 11.1 | 11.2 |
| S30_paced | >=20 | 20 | 11.5 | **19.1** | 8.9 | 13.7 | 25.3 | 11.3 | 13.9 | 9.0 |
| S31_paced | >=20 | 20 | 8.0 | **18.9** | **20.2** | 16.5 | **20.2** | 7.8 | 15.8 | **20.2** |
| S32_normal | >=20 | 25 | 7.9 | 18.5 | 8.1 | 8.5 | 6.0 | 21.4 | 8.1 | 21.2 |
| S32_paced | >=20 | 20 | 7.2 | 13.8 | 7.5 | 7.2 | 6.0 | 7.1 | 7.5 | 6.8 |
| S33_normal | >=20 | 22 | 7.8 | 15.8 | 7.4 | 9.9 | 6.2 | 8.2 | 7.1 | 8.1 |
| S33_paced | >=20 | 20 | **19.3** | **19.7** | 6.8 | **19.4** | **19.5** | **19.4** | **19.6** | **19.6** |
| S34_normal | >=20 | 21 | 12.5 | 14.8 | 12.2 | 11.4 | 6.0 | 12.6 | 11.5 | 10.3 |
| S34_paced | >=20 | 20 | 12.0 | 15.5 | 12.0 | 17.2 | 7.6 | 7.7 | 12.2 | 12.0 |
| S35_paced | >=20 | 20 | **20.0** | **19.9** | **20.0** | **20.0** | **20.0** | **19.8** | **20.0** | **20.0** |

## 7. Dashboard and status flags
- **Dashboard:** no variant was selected, so the dashboard is **unchanged**. It still shows v1 as the headline, labelled "Experimental: FAILED preregistered test on 20 clips (10 subjects)", with the peak counter as unvalidated.
- **Status flags:** RR stays out of the overall status; the flags were not changed.

## 8. Limits
- **35 subjects** and one camera model (a phone FLIR camera, rainbow-palette export).
- **One recording setup:** the view is from below the face, with the head tilted back, at one distance.
- **About 8.6–8.8 fps,** variable frame rate with freezes.
- **Narrow rate coverage:** the paced rates are 8, 12 and 20 only. Nothing is paced between 12 and 20 or above 20, and only 21 clips are labelled 20 or above.
- **Optimistic bias from choosing on the development set:** the candidates were chosen after looking at all 70 clips. Nested LOSO protects the configuration choice, but not the shortlist. Even a variant that had passed would only count as a development-set result.
- **Small differences between variants:** 1–3 clips. With 35 subjects, differences of this size are within chance.

## 9. Proposal for a future independent test
The next test should use the **confirmatory_v2 set**: 66 clips from 11 new subjects (S36–S46), paced at 8, 12, 16, 20 and 24 bpm plus normal breathing. It has been held out: metadata only, with no signal extracted.
1. **Fill in the recording notes first**, using `validation/confirmatory_v2/notes_template_confirmatory_v2.csv`:
   - hand counts for the 11 normal clips, which have no label without them;
   - order, camera angle and distance, frame-rate setting, and whether the scale was locked.
2. **Decide how to handle the known metadata problems before any analysis:**
   - 4 subjects (S36, S37, S42, S45) average 3.3–6.9 fps, against about 8.6 elsewhere;
   - every subject was recorded in the same order, normal → 8 → 12 → 16 → 20 → 24, so rate is confounded with time in the session.
3. **Preregister one estimator, with fixed parameters and numeric criteria, before decoding any clip.** No v2 variant passed the rule, so the candidates are:
   - (i) v1 unchanged, to test whether its failure at 20 bpm and above repeats on new people and new rates (16 and 24);
   - (ii) at most one development-set variant, declared in advance with a fixed configuration, for example the 20 s window median. It must be labelled as not having passed the development-set rule.
4. **Run once, report the result whatever it is, and do not tune on these clips.**
5. **Longer term:** record a respiratory belt or a nasal flow reference at the same time, at a fixed frame rate with a locked temperature scale, and from a frontal view.
