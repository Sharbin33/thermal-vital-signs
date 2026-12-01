# Contactless respiratory rate from phone thermal video: final preregistered evaluation

**Verdict: FAIL.** The primary estimator failed all three preregistered criteria (C1, C2, C3) on the confirmatory set of 20 clips from 10 subjects.

## 1. Problem
**Goal:** estimate respiratory rate (breaths/min) without contact, from thermal video of the face recorded with a phone-mounted FLIR camera.

**Question for this evaluation:** does a fixed, preregistered signal-processing estimator agree with ground truth on clips it was never tuned on? The ground truth is the paced-breathing rate, or a hand count for normal breathing.

## 2. Data

### Recordings
- **Camera:** FLIR phone camera.
- **Format:** rainbow-palette MP4 export, 1080×1440, variable frame rate (median about 8.7 fps), about 60 s per clip (range 16–74 s).
- **Freezes:** most clips contain one or two short timestamp freezes (about 1.4 s) near the start.
- **Not recorded:** camera position and distance were not logged for these sessions. `RECORDING_PROTOCOL.md` is a protocol proposed during this work, and these sessions are not known to have followed it.

### Conditions
Each participant gave two clips.
- **Normal breathing:** breaths per minute counted by hand by an observer and written on a sheet (`Thermal Dataset Readings1.xlsx`). The person who recorded it confirmed the sheet is correct.
- **Paced breathing:** the participant followed a custom pacer web page that times each breath as 60/bpm seconds. There were three groups: 8, 12 and 20 bpm.
  - **Label:** the pacer setting, i.e. the pacer rate by design. Pacer timing was verified with a stopwatch at 20 bpm (11th breath at about 30 s). The same timing code is used at all rates, and other rates were not separately timed.
  - **Lead-in:** pacing starts about 5 s after the recording starts. The lead-in was not trimmed.
  - **Cross-check:** the sheet also has paced hand counts. All are within 1 bpm of the pacer setting, so no clip is flagged.

### Manifest
`validation/rr_final/dataset_manifest.csv`, documented in `MANIFEST.md`.

| set | clips | subjects | paced (8 / 12 / 20 bpm) | normal |
|--|--|--|--|--|
| exploratory (all method choices made here) | 50 | 25 (S01–S25) | 25 (10 / 14 / 1) | 25 |
| confirmatory (analysed once, after the freeze) | 20 | 10 (S26–S35) | 10 (0 / 1 / 9) | 10 |

- **Duplicates:** checked by SHA-256. There are none within the 70 clips. Two earlier files, which were labelled with another participant's name (S09), are byte-identical to S02's clips and are not counted again.
- **Confirmatory clips before the freeze:** only metadata was read (name, size, hash, container duration and fps).

### Earlier data, background only
- **24 unlabelled FLIR clips:** the signal was not distinguishable from noise.
- **"Thermal Videos" set (32 clips):** label alignment was only assumed.

Neither set is used in the result.

## 3. Methods

### Primary estimator
`rr_primary.py`, method `welch_spectral_peak_v1`, frozen at git tag `rr-final-frozen-v2`.
- **Signal:** the pipeline's MediaPipe nostril ROI (landmarks 4 and 13), using rainbow-palette LUT pseudo-intensity.
  - When the face is missed, the last ROI is held; invalid values are forward-filled.
  - Freezes over 0.5 s split the clip, and only the longest clean segment is used.
  - The segment is resampled to a uniform grid at its median fps.
- **Processing:**
  1. z-score;
  2. Butterworth band-pass, 0.1–0.5 Hz, order 3, zero-phase;
  3. Welch PSD (Hann window, 30 s segments, 50% overlap, nfft 8192);
  4. RR = 60 × the frequency of the largest peak in 6–30 breaths/min.
- **Training:** none. The estimator was chosen and fixed on the exploratory clips.

### Secondary values (descriptive only; cannot change the verdict)
- **Old peak counter** (`respiratory_rate.py`): same signal and filter, `find_peaks` (1 s distance, 0.3 SD prominence), RR = (N − 1)/span.
- **ML ensemble** (`rr_model.py`): unvalidated, and not used here.

### Preregistration
`PREREGISTRATION_RR_FINAL.md`, written before any confirmatory clip was opened. The criteria were set by the author and approved before the run:
- **C1:** on confirmatory normal-breathing clips, error (MAE) lower than the leave-one-out-mean baseline, with at least 8 readings.
- **C2:** at least 5 of the 10 confirmatory paced clips within 2 bpm of their pacer rate; a clip with no reading counts as a miss. A pass would show agreement near 20 bpm only, not that the estimator follows changes in rate.
- **C3:** on normal-breathing clips alone, Spearman ρ > 0 with a subject-level permutation p < 0.05 (5000 permutations, labels shuffled by subject).

**Verdict rule:** PASS if all three pass, FAIL if all three fail, MIXED otherwise, INCOMPLETE if any criterion can't be evaluated. Octave errors (estimate / label within ±10% of 2 or 0.5) are reported but are not criteria.

### Run procedure
- **Single run:** `stage4_confirmatory.py` ran once, on code identical to the tag, at commit `eb794bb` (only the criteria file's status differs).
- **Guards:**
  - it refuses to run unless the criteria are approved and the manifest hash matches;
  - it checks every file's hash before decoding;
  - it writes a `RUN_LOCK` file, which blocks any second run.
- **No re-runs or other methods:** nothing was re-run, and no other method was tried on these clips.

## 4. Exploratory results (EXPLORATORY: 50 clips used to choose the method, not validation)

| | primary (spectral peak) | old peak counter |
|--|--|--|
| Normal (n = 25): MAE / baseline | 3.25 / 3.22 (does not beat the baseline) | 2.38 / 3.29 |
| Normal: Spearman ρ (subject-perm p) | 0.40 (0.050) | 0.60 (0.003) |
| Paced (n = 25): within 2 bpm of own pacer rate | 13 / 25 | 5 / 25 |
| Paced: within 2 bpm of another group's rate | 10 / 25 | 8 / 25 |
| Paced: octave errors | 4 | 6 |
| Paced: median estimate at 8 / 12 / 20 bpm | 9.9 / 12.1 / 8.7 | 16.4 / 14.5 / 20.1 (earlier report) |

- **Weak evidence before the test.** Neither estimator did well on both conditions. Only one exploratory clip was at 20 bpm, and the spectral peak read it as 8.7.
- **Signal checks on this data** (earlier interim report):
  - 9–12 of 50 clips beat their own surrogate-noise null; chance is about 2.5;
  - the rhythm was face-wide: the forehead correlates with the nostril at r = 0.47, and the nostril is the more periodic of the two in only 23 of 50 clips.

## 5. Confirmatory result (CONFIRMATORY: single preregistered run)

| criterion | result | numbers |
|--|--|--|
| **C1:** normal MAE < LOO-mean baseline | **FAIL** | MAE 6.48 vs baseline 4.67 (10/10 clips gave a reading) |
| **C2:** ≥ 5/10 paced within 2 bpm of the pacer rate | **FAIL** | 4/10 within 2 bpm; 6/10 within 2 bpm of another group's rate (8 or 12) |
| **C3:** normal ρ > 0, subject-level perm p < 0.05 | **FAIL** | ρ = −0.13, p = 0.72 |
| **Overall** | **FAIL** | |

**Other details:**
- **Bias:** −6.2 bpm on normal clips and −6.4 bpm on paced clips. Limits of agreement: −20.1 to +7.6 bpm (normal) and −17.0 to +4.2 bpm (paced).
- **Octave errors:** 2, one in each condition: S30_normal (11.3 vs 25) and S27_paced (10.9 vs 20).
- **No-reading clips:** none.
- **Weak face detection (< 80% of frames):** none; the lowest detection rate was 91%.

### Per clip
"Peak counter" is the secondary value, descriptive only.

| clip | label | primary | peak counter |
|--|--|--|--|
| S26_normal | 13 | 13.0 | 15.5 |
| S26_paced (12) | 12 | 11.3 | 15.1 |
| S27_normal | 18 | 18.1 | 16.0 |
| S27_paced (20) | 20 | 10.9 (octave) | 13.5 |
| S28_normal | 29 | 20.1 | 19.6 |
| S28_paced (20) | 20 | 19.6 | 17.3 |
| S29_normal | 19 | 18.9 | 17.6 |
| S29_paced (20) | 20 | 7.8 | 14.5 |
| S30_normal | 25 | 11.3 (octave) | 18.0 |
| S30_paced (20) | 20 | 11.5 | 19.1 |
| S31_normal | 17 | 18.1 | 16.1 |
| S31_paced (20) | 20 | 8.0 | 18.9 |
| S32_normal | 25 | 7.9 | 18.5 |
| S32_paced (20) | 20 | 7.2 | 13.8 |
| S33_normal | 22 | 7.8 | 15.9 |
| S33_paced (20) | 20 | 19.3 | 19.7 |
| S34_normal | 21 | 12.5 | 14.9 |
| S34_paced (20) | 20 | 12.0 | 15.5 |
| S35_normal | 13 | 12.0 | 18.5 |
| S35_paced (20) | 20 | 20.0 | 19.9 |

**Secondary peak counter on the same clips (descriptive; cannot change the verdict):**
- **Normal:** MAE 4.74 vs baseline 4.67, ρ 0.36 (p 0.31).
- **Paced:** 4/10 within 2 bpm, bias −2.5 bpm, and it reads 13.5–19.9 at 20 bpm. It wouldn't have passed either.

Files: `result/rr_final_confirmatory/`, which holds `VERDICT.md`, `metrics.json`, `per_clip.csv`, `estimate_vs_label.png`, `bland_altman.png`, `peak_counter_descriptive.*`, `run.log` and `RUN_LOCK`.

## 6. Failure analysis
Everything in this section is post hoc and descriptive. None of it was preregistered, and it doesn't change the verdict.

### The estimator under-reads fast breathing
- **Below 20 bpm it works fairly well:**
  - in the confirmatory set, all 6 clips labelled 12–19 bpm are within 2 bpm (all within 1.2);
  - in the exploratory set, 24 of 43 such clips are.
- **At 20 bpm or above it mostly fails:**
  - in the confirmatory set, only 3 of 14 clips are within 2 bpm, and 11 read more than 2 bpm low, often 7–12 bpm;
  - in the exploratory set, 3 of 7.
- **The confirmatory set was mostly fast breathing.** By design it had 14 of 20 labels at 20 bpm or above, a range the exploratory set (7 of 50) barely tested. The test was therefore mostly about the weakest region.
- **Likely mechanism, not tested:**
  - At about 8.7 fps, a 20 breaths/min rhythm is 0.33 Hz, about 26 frames per breath. That should be resolvable, so frame rate alone doesn't explain the failure.
  - The likelier explanation is a stronger slow component at 0.12–0.2 Hz in the ROI signal. It wins the "largest spectral peak" rule over a weaker breathing component, which suggests that component is not breathing. Possible sources are slow head movement, posture sway, camera auto-ranging, or the face-wide thermal drift seen earlier.

### Octave errors
- Only 2 of the confirmatory errors are clean factor-of-2 (octave) errors. The rest are not simple halvings of the rate: estimates of 7.2–8.0 against labels of 20–25.
- 6 of 10 paced estimates land within 2 bpm of the other groups' rates (8 or 12 bpm).
  - Pacer timing was verified with a stopwatch at 20 bpm (11th breath at about 30 s). The same timing code is used at all rates, and other rates were not separately timed.
  - This verification **removes the pacer as an explanation for the 20 bpm failures**: the pacer delivered 20 bpm, so the low readings are estimator failures.
  - The verification was made after the confirmatory run and **does not change the verdict**: the labels, criteria and results are as preregistered.

### The peak counter has the opposite problem
- At slow paced rates (8–12 bpm) it over-counts, adding small peaks on top of slow cycles. Exploratory medians were 16.4 at 8 bpm and 14.5 at 12 bpm.
- At 20 bpm it under-reads (13.5–19.9).
- Its output clusters around 14–19 regardless of the true rate. That makes it look reasonable on normal breathing, which falls in that range, while not following the pacer. The two estimators fail in different ways.

### Face-wide rhythm, not nostril airflow
In the exploratory data:
- the forehead control shows the same rhythm as the nostril (median r = 0.47);
- the nostril is the more periodic of the two in only 23 of 50 clips;
- the background patch's in-band variation is 0.31× the nostril's.

The measured signal is a face-wide thermal or motion rhythm, partly linked to breathing. It is not a specific measurement of nostril airflow.

### Motion contamination
- It was not measured directly here: no motion reference and no camera log.
- Indirect evidence:
  - the face-wide rhythm above;
  - an earlier hand-held clip with a strong whole-face oscillation at about 17.5/min that did not match its hand count;
  - the dominance of slow components described above.
- Motion and auto-ranging are the most plausible contaminants, but this is unconfirmed.

## 7. Limitations
- **Small sample:** 10 confirmatory subjects and 20 clips, so power was low. With 10 normal clips, a true ρ of 0.4 would reach p < 0.05 only about 20% of the time.
  - A FAIL on C3 alone would be weak evidence. Here, however, all three criteria failed, and C1 failed by a wide margin (6.48 vs 4.67).
- **Narrow paced test:** the confirmatory paced set is almost a single rate (9 clips at 20 bpm, 1 at 12), so it says nothing about tracking changes in rate.
- **Ground truth:**
  - the paced labels are the pacer setting, not a measured airflow or belt signal;
  - the normal labels are an observer's per-minute count, which has its own error. Hand counts were taken over 60 s of live observation with inhale plus exhale counted as one breath. Recorded clip lengths varied from 16 to 74 s, so a count may not align exactly with the recorded clip window.
- **Narrow conditions:** one camera model, rainbow-palette export (an approximate LUT, not radiometric data), about 8.7 fps with freezes, resting adults, one setting, and camera position not logged.
- **Clip length:** short clips of about 60 s; the 30 s Welch segments give only about 3 segments per clip.

## 8. Conclusion
On clips it was never tuned on, the preregistered spectral-peak estimator **did not measure respiratory rate acceptably**:
- on normal breathing it was worse than simply guessing the group average;
- its readings did not rank subjects correctly;
- it matched the 20 bpm pacer in only 4 of 10 clips.

The old peak counter, reported descriptively, would not have passed either.

The thermal signal does contain a breathing-related rhythm, as the surrogate tests and the slow-rate agreement show. But with this camera, export format and recording setup, neither the dominant-spectral-peak rule nor the peak counter turns it into a reliable rate, especially at 20 breaths/min and above.

**The system should not be described as measuring respiratory rate.** The dashboard now shows the estimate labelled "Experimental: FAILED preregistered test on 20 clips (10 subjects)".

**Update (2026-11-29):** this verdict is unchanged. A later, independent preregistered test of the same frozen estimator, on paced breathing (55 clips, 11 adults), passed; see `REPORT_RR_V2_CONFIRM.md`.
- The dashboard now shows the badge "Validated for paced breathing only".
- Its label states both tests.

## 9. What I would do next
1. **More subjects, spread across rates.** Record paced breathing at several rates per person (for example 8, 12, 16, 20 and 24 bpm), so that rate tracking can be tested within each subject rather than only between groups.
2. **True airflow or chest-motion reference.** Record a respiratory belt (or a nasal thermistor or flow sensor) at the same time, time-synchronised with the video. This replaces per-minute hand counts and pacer settings, and allows breath-by-breath comparison.
3. **Better recording:**
   - tripod, fixed distance, locked temperature range;
   - radiometric or white-hot export instead of rainbow MSX;
   - a motion and background reference in frame (see `RECORDING_PROTOCOL.md`).
4. **New estimator work only with a new preregistration.** For example, rejecting slow non-breathing components, or a face-wide ROI with a motion-regression step. Develop it on new exploratory data and test it once on new held-out data. Don't reuse these 20 confirmatory clips for tuning.
5. **Pulse only with a higher frame rate.** At about 8.7 fps, heart rate (1–2 Hz) is below the Nyquist limit (4.35 Hz) but gets only 4–9 frames per beat. The pulse signal in thermal video is also much weaker than breathing, and freezes plus variable frame timing would corrupt such a short-period signal. Attempt pulse only with a camera that records at 25–30 fps or more without frame drops.
