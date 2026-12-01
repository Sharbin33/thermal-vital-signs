# RR v2: evaluation plan and selection rule (written and committed BEFORE any variant is run on real clips)

- **Date and branch:** 2026-11-28, branch `rr-v2-cv`.
- **Data:** the 70 development clips, S01–S35. **Not used:** the confirmatory_v2 clips (S36–S46).
- **Labels:** from `validation/rr_final/dataset_manifest.csv`. Paced = pacer rate; normal = 60 s hand count (inhale plus exhale = 1 breath). No relabelling, and flagged clips are kept.

## Variants (exactly six, approved 2026-11-28)
All are in `rr_primary_v2.py`, with configuration grids in `CONFIGS`.

| # | name | change vs v1 | configuration grid (chosen inside training folds) |
|--|--|--|--|
| 1 | V1_global_regress | Regress global intensity signals out of the nostril signal | regressors: {bg}, {p1, p99}, {p1, p99, bg} |
| 2 | V2_window_median | Median of peaks from overlapping windows (5 s step) | window: 15, 20 or 30 s |
| 3 | V3_whiten | Largest peak of the PSD divided by its running-median noise floor | floor half-width: 6, 8 or 12 bpm |
| 4 | V4_motion_regress | Regress ROI motion out of the nostril signal | regressors: {cy}, {cx, cy}, {cx, cy, area} |
| 5 | V12_global_window | 1 then 2 | 3 regressor sets × 3 windows = 9 |
| 6 | V14_global_motion | 1 and 4 regressors together | 3 global sets × 3 motion sets = 9 |

**Pre-run design correction** (unit test on a synthetic sine, before any real clip was run):
- The V3 grid was {3, 5, 8} bpm.
- k = 3 is narrower than the 30 s Hann window's main lobe (±4 bpm), so it flattened a clean sine's own peak and failed at every rate. It was replaced by {6, 8, 12}.
- This is logged in `trial_log.csv`. It does not count as a variant, because it was never evaluated on data.

## Evaluation: nested leave-one-subject-out (LOSO)
1. **Configuration estimates.** Every configuration of every variant is run once per clip. Configurations use no labels: the regressions are fitted within each clip, on its own signals.
2. **Per outer fold (one subject held out):** for each variant, choose the configuration with the **lowest MAE on the other 34 subjects' clips**. Ties go to the configuration listed first. The held-out subject's predictions come from that configuration.
3. **v1 and the old peak counter** have no configurations. They are evaluated on the same clips as references.
4. **Baseline (LOSO mean):** each clip is predicted by the mean label of all clips from the other subjects.
5. **The old ML ensemble is not used.** It has not been evaluated under this LOSO rule.

## Metrics (reported for every variant, v1 and the peak counter)
- **Errors:** LOSO MAE, RMSE and bias; LOSO-mean baseline MAE; count within 2 bpm. Each for all 70 clips and **by label band**: below 12 (n = 11), 12–19 (n = 38), 20 and above (n = 21).
- **Paced clips:** within 2 bpm of their own pacer rate; within 2 bpm of another group's rate (8, 12 or 20).
- **Octave errors:** estimate / label within ±10% of 2 or of 0.5 (v1 rule).
- **Correlation:** Spearman ρ with a subject-level permutation p-value (5000 permutations, seed 2026), for all clips, normal only and paced only.
- **No-reading clips** count as misses in every count, are excluded from MAE, and are reported.
- **Candidate-4 check** (V4 and V14): clip by clip, which of the clips v1 gets right (within 2 bpm) a motion variant breaks, and which v1 failures it fixes.

## Selection rule (fixed now; not to be relaxed afterwards)
A variant is **eligible** only if all four conditions hold, on all 70 clips under LOSO:
- **(a)** its MAE is not worse than the LOSO-mean baseline: MAE ≤ baseline MAE;
- **(b)** it does not increase the octave-error count: octave errors ≤ v1's octave errors;
- **(c)** on clips labelled 20 and above, its within-2-bpm count is not worse than v1's: count ≥ v1's count;
- **(d)** on clips labelled below 20, its within-2-bpm count does not drop by more than 2 clips compared with v1: count ≥ v1's count − 2.

**Choosing among eligible variants:**
- the eligible variant with the **lowest LOSO MAE** across all clips is selected;
- ties go to fewer octave errors, then to the order in the table.

**If no variant is eligible, the result is "no improvement found".**

**Total variants tried: 6.** Every one is logged with its metrics, including variants that fail.

**Status of any selected variant:** it is "cross-validated on the development set, not independently confirmed".
- All 70 clips, including the former confirmatory set, were seen before the candidates were chosen.
- So the result is optimistically biased.
