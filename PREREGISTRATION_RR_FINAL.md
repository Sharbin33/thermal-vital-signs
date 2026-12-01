# Preregistration: final respiratory-rate test (v2)

- **Written:** 2026-11-26, before any confirmatory clip was decoded, plotted or analysed.
- **Branch:** `rr-palette-mediapipe`.
- **Freeze:** git tag `rr-final-frozen-v2`. The tag and commit hash are recorded at the end of this file. The v1 tag `rr-final-frozen` is kept.
- **Status of the success criteria: set by the author, awaiting the author's approval.** The confirmatory run cannot start until `validation/rr_final/criteria.json` says `"status": "APPROVED"`; the script checks this.

## 1. What is being tested
- **Primary estimator:** `rr_primary.spectral_peak_rr`, method `welch_spectral_peak_v1`. It is a fixed signal-processing method: nothing is trained or fitted. **No parameter has changed since v1.**
- **Not part of the headline result:**
  - **the old peak counter** (`respiratory_rate.py`) is reported **descriptively only and cannot change the verdict**;
  - the ML ensemble in `rr_model.py` stays labelled unvalidated and is not used.

### Fixed parameters (all of them)
| item | value |
|--|--|
| ROI | MediaPipe Face Mesh **nostril** box (landmarks 4 and 13), same as the pipeline. Not a face-wide ROI. Earlier controls showed the rhythm it picks up is mostly face-wide, so results are not claimed as nostril airflow. |
| Pixel value | Rainbow-palette LUT pseudo-intensity (`thermal_palette.py`) when the first frame is rainbow; otherwise grayscale. Off-palette pixels are excluded from the ROI mean. |
| Bad-face frames | When MediaPipe misses the face, the last detected ROI is held. If no face has been seen yet, the fixed fallback ROI is used. An invalid (NaN) ROI mean is forward-filled. No frame is dropped for weak detection; weak-detection clips (< 80% of frames) are flagged and kept. |
| Freezes | A timestamp gap > 0.5 s or a run of duplicate frames (max abs gray diff ≤ 2) > 0.5 s splits the clip. **Only the longest clean segment is used.** |
| Pacing lead-in | Pacing starts about 5 s after the recording starts. It is **not trimmed**: the whole clean segment is used. |
| Resampling | The segment is linearly interpolated (`np.interp`) onto a uniform grid at its median frame rate. |
| Pre-processing | z-score, then a Butterworth band-pass of 0.1–0.5 Hz, order 3, zero-phase (`filtfilt`). |
| Spectrum | Welch PSD with a Hann window, **segments of 30 s** (or the whole signal if shorter), 50% overlap, nfft = max(8192, segment), constant detrend |
| Estimate | RR = 60 × the frequency of the largest PSD value in 0.1–0.5 Hz (6–30 breaths/min) |
| No reading | Under 10 s of clean signal, a flat signal or invalid input give no reading, with the reason recorded. A no-reading clip stays in the counts. |
| Code | `rr_primary.py`, `validation/rr_final/stage4_confirmatory.py`, `stage_stats.py`, and `validation/flir_rr/diag_extract.py` (decoding). All are frozen at the tag. |

## 2. Data
- **Manifest v2:** `validation/rr_final/dataset_manifest.csv`, **SHA-256 `f50f5390f0b7c0c3784e5467ed366bbd3b64f5c4339c4264ecb462973ace7bca`** (working-copy CRLF file). The script refuses to run if this hash differs.
- **Exploratory set (already analysed, used for every choice above):** 50 clips from 25 subjects, S01–S25.
- **Confirmatory set:** 20 clips from 10 subjects, never decoded.
  - S26_normal, S26_paced
  - S27_normal, S27_paced
  - S28_normal, S28_paced
  - S29_normal, S29_paced
  - S30_normal, S30_paced
  - S31_normal, S31_paced
  - S32_normal, S32_paced
  - S33_normal, S33_paced
  - S34_normal, S34_paced
  - S35_normal, S35_paced
- **Pacer rate:** S26 = 12 bpm; S27–S35 = 20 bpm.
- **S26:** both file names have a typo in the participant's name (one initial), confirmed by the author. The correct name is in the local name key.
- **Integrity:** each file's SHA-256 is checked against the manifest before decoding.
- **No extra recordings are planned.** The confirmatory set is final.

## 3. Ground truth
- **Normal breathing:** label = the hand count on the handwritten sheet (`Thermal Dataset Readings1.xlsx`), in breaths/min. The person who recorded the sheet confirmed it is correct. No duration conversion is applied.
- **Paced breathing:** label = **the dial setting**, which is the pacer rate by design. Label source: "pacer by design (not independently stopwatch-verified), dial settings confirmed by recorder against the handwritten sheet".
  - The custom pacer page times each breath as 60/bpm seconds.
- **The sheet's paced hand counts are a cross-check only.** A count more than 2 bpm from the dial is flagged, never excluded or relabelled. No clip is flagged; the largest difference is 1 bpm.
- **Baseline:** the leave-one-out mean of the confirmatory labels in the same subset.

## 4. Analyses (all reported, whatever they show)
- **Normal clips:** MAE, RMSE, bias, LOO-mean baseline MAE and RMSE, count within 2 bpm, Bland–Altman limits, Spearman ρ with a subject-level permutation p-value.
- **Paced clips, reported separately and never pooled with normal clips:**
  - MAE, RMSE and bias;
  - the share within 2 bpm of their own pacer rate;
  - the share within 2 bpm of the **other** groups' rates (8 / 12 / 20);
  - the sheet hand-count cross-check.
- **Subject-level permutation test:** 5000 permutations, seed 2026. Each subject's estimate is paired with another subject's label for the same condition (labels are shuffled by subject, not by clip). Two-sided p = (hits + 1) / (valid permutations + 1).
- **Octave errors:** estimate / label within ±10% of 2 or of 0.5. Counted and reported.
- **Also listed:** weak-face clips, no-reading clips, and the old peak counter's values, descriptive only.
- **Plots:** estimate vs label, and Bland–Altman.

## 5. Success criteria (author's text, 2026-11-26)
- **C1:** on confirmatory normal-breathing clips, error lower than the leave-one-out mean baseline. Needs at least 8 clips with a reading.
- **C2:** at least 5 of the 10 confirmatory paced clips (9 at 20 bpm, 1 at another rate) are within 2 bpm of their pacer rate. A clip with no reading counts as a miss.
  - **A pass indicates agreement near 20 bpm only. It does not show that the estimator follows changes in rate, and the report must say so.**
- **C3:** on confirmatory normal-breathing clips ALONE, positive rank correlation with a subject-level permutation p < 0.05. Paced clips are reported separately and are not pooled into C3.

### Verdict
- **PASS:** all three pass.
- **FAIL:** all three fail.
- **MIXED:** anything else.
- **INCOMPLETE:** any criterion cannot be evaluated.

### When a criterion is not evaluable
- **C1:** fewer than 8 normal clips give a reading.
- **C2:** fewer than 10 paced clips in the set.
- **C3:** fewer than 8 subjects with a reading, or a constant estimate or label.

The secondary peak counter is reported descriptively only and **cannot change the verdict**.

## 6. Power: low, stated in advance
- **Only about 10 normal clips** for C1 and C3. With n = 10, a true ρ of 0.4 would reach p < 0.05 about 20% of the time; a true ρ of 0.6, about 45%. A C3 FAIL is therefore weak evidence of no relation.
- **C2:** if the hit rate equalled the exploratory one (13/25 = 52%), P(≥ 5 of 10) ≈ 0.67. If estimates were spread uniformly over 6–30, P(≥ 5 of 10 by chance) ≈ 0.016.
- **The C2 hit rate at 20 bpm is unknown.** The exploratory set had **one** 20 bpm clip (S25), and the primary estimator read 8.7 for it.
- **Paced MAE has a near-trivial baseline.** The confirmatory paced labels are almost constant (9 × 20, 1 × 12), so the LOO baseline is close to 0. That's why paced MAE isn't a criterion.

## 7. Exploratory results (EXPLORATORY, 50 clips, not validation)
Labels as in section 3. Paced labels = pacer rate by design. Source: `result/rr_final_exploratory/stage2_metrics.json`.

### Paced, n = 25: 8 bpm × 10, 12 bpm × 14, 20 bpm × 1

| | primary (30 s Welch) | old peak counter (descriptive) |
|--|--|--|
| Within 2 bpm of own pacer rate | **13 / 25 (52%)**: 8 bpm 5/10, 12 bpm 8/14, 20 bpm 0/1 | 5 / 25 (20%) |
| Within 2 bpm of another group's rate | **10 / 25 (40%)** | 8 / 25 |
| Octave errors | **4 / 25**: one at 8 bpm (read 16.1), three at 12 bpm (6.4, 24.5, 22.0) | 6 / 25 |
| Median estimate at 8 / 12 / 20 bpm | 9.9 / 12.1 / 8.7 | — |
| MAE / LOO baseline | 3.63 / 2.27 | 5.14 / 2.27 |
| Spearman ρ (subject-perm p) | 0.12 (0.60) | −0.01 (0.96) |

### Normal, n = 25

| | primary (30 s Welch) | old peak counter (descriptive) |
|--|--|--|
| MAE / LOO baseline | 3.25 / 3.22 (**does not beat baseline**) | 2.38 / 3.29 (n = 24) |
| Bias | −2.5 | 0.0 |
| Spearman ρ (subject-perm p) | 0.40 (0.050) | 0.60 (0.003) |
| Octave errors | 1 | 0 |

### Reading (exploratory)
- The spectral peak lands on its own pacer rate in about half the paced clips. It lands near another group's rate almost as often (40%), so it does not cleanly separate 8 from 12 bpm.
- On normal breathing it doesn't beat the baseline, and it reads 2.5 bpm low on average.
- **Sensitivity check, not adopted:** a whole-segment window was run once on the exploratory clips:
  - paced: 15/25 own rate, 6/25 another group's rate;
  - normal: MAE 3.63.
  The 30 s window was fixed before either run and is kept.

## 8. Rules after the confirmatory run
- **No parameter, threshold, ROI, label or criterion may change after the confirmatory run.**
- The run happens once, and the script writes `RUN_LOCK` and refuses a second run.
- A failure is reported as a failure. No alternative method is tried on the confirmatory clips.

## Amendments
- **2026-11-26 (v1 → v2, before any confirmatory analysis):**
  - **Paced label:** the v1 rule (stopwatch-measured pacer rate, otherwise excluded) is replaced by the pacer rate by design (= dial), with the label source stated in section 3.
  - **Sheet:** the handwritten sheet is confirmed correct by the person who recorded it.
  - **Lead-in:** about 5 s, noted; not trimmed.
  - **Paced hand counts:** cross-check column only, with a flag when more than 2 bpm from the dial.
  - **S26:** correct name recorded in the local key; the file-name typo is noted.
  - **Criteria:** replaced by the author's C1–C3 (C3 is now normal-only, not pooled).
  - **Manifest:** rebuilt as v2. Only labels, label sources and flags changed; the hashes, durations and sets are identical.
  - **Removed:** `pacer_measurements.csv`, no longer used.
  - **Estimator:** no parameter changed.
  - **Exploratory:** the paced numbers were recomputed against the pacer labels.
- 2026-11-26 (v1): the author confirmed that S26's misspelled file names belong to the participant on the sheet.

## Post-run notes (2026-11-27; no effect on the analysis, labels, criteria or verdict)
- **Pacer timing:** pacer timing was verified with a stopwatch at 20 bpm (11th breath at about 30 s). The same timing code is used at all rates, and other rates were not separately timed.
  - This removes the pacer as an explanation for the 20 bpm failures.
  - It does not change the verdict.
- **Privacy redaction:** participant names were replaced with subject IDs in tracked files after the run.
  - In `dataset_manifest.csv`, `file_path` now names the container and clip ID, and the S26 typo flag is shortened.
  - So the tracked manifest no longer has the frozen SHA-256 below.
  - The frozen manifest is preserved unchanged at both tags, and in a local git-ignored copy (`private/dataset_manifest_frozen_v2.csv`, SHA-256 `f50f5390…7bca`).
  - Names remain in git history (the tagged commits and one commit message). Removing them would require rewriting history, which would break the frozen tags, so it was not done.

## Freeze record
- **v1** (superseded, kept): tag `rr-final-frozen` → commit `5e8aea718c29e1d456e244db79e19da61926846b`, manifest v1 SHA-256 `b98be447…f529`.
- **v2 (current):** tag `rr-final-frozen-v2` → commit `9484c45e6979323e2b2e74d630b47d100e3d235a` (2026-11-26).
  - Manifest v2 SHA-256: `f50f5390f0b7c0c3784e5467ed366bbd3b64f5c4339c4264ecb462973ace7bca` (working-copy CRLF file, which the script checks).
  - Git stores it LF-normalised; that version's SHA-256 is `0cb6b353bc62cea1bce797d8a60ce33e5a6b89a992ea7e405494501c525dc3f9`.
  - Criteria at freeze: author's text, status PROPOSED pending approval (`validation/rr_final/criteria.json`).
