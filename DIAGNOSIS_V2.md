# Why the v1 RR estimator fails at 20 breaths/min and above (RR v2, Stage 1)

- **Date and branch:** 2026-11-27, branch `rr-v2-cv`.
- **Data:** all 70 clips (S01–S35), which are now **development data**. The confirmatory clips have been seen, so nothing below, and nothing chosen from it, is independent evidence.
- **Scope:** diagnosis only. No candidate change has been run.
- **Scripts:** `validation/rr_v2/diagnose.py` and `diagnose_extra.py`.
- **Outputs:** `result/rr_v2_diag/` (gitignored): `per_clip_diag.csv`, `summary.json`, `extra_roi_stationarity.json`, figures F1–F5. F5 shows participants' faces and is kept out of git for privacy.

## Baseline: where v1 is right and wrong
v1 is within 2 bpm in **36 of 70** clips.

| label band | clips | v1 within 2 bpm | reads too low (> 2) | reads too high (> 2) |
|--|--|--|--|--|
| below 12 (all paced at 8) | 11 | 6 | 0 | 5 |
| 12–19 | 38 | 24 | 9 | 5 |
| 20 and above | 21 | 6 | **15** | 0 |

**Note on the data:** there are no 24 bpm paced clips; the paced groups are 8, 12 and 20. So the "20 and above" band is the 10 clips paced at 20 plus 11 normal clips labelled 20–29.

## Evidence

### 1. The breathing peak is usually there, but a slow component beats it
**Figure F1:** group-median spectra.
- In the paced-20 group, the median v1 spectrum has a clear peak at about **20–21 bpm**. It is smaller than a broad peak at **6–9 bpm**, so the largest-peak rule picks the slow one.
- Without the band-pass filter (lower panel of F1), power rises steeply below 10 bpm in every group.

**Figure F2:** per-clip spectra for clips labelled 20 and above.
- Of the 15 failures, the breathing peak is the **2nd or 3rd largest** in 5. In the other 10 it is small, or not a separate peak.
- In failing clips, the spectral power at the label rate is a median **0.36×** the winning peak.

### 2. The slow component is not a subharmonic
- In the 15 failures at 20 and above, v1's estimate is **0.32–0.60× the label**, mostly 0.32–0.45. It isn't clustered at 0.5, so this is a separate slow component, not breathing showing up at half its rate.
- Harmonics can't be seen here: the 2nd harmonic of 20 bpm is 40 bpm, above the search band.

### 3. The slow component is often shared with the background, the frame's intensity range, or head motion
- In **10 of 15** failures at 20 and above, v1's peak is also the dominant peak of the **background patch** (7 clips) or of the **ROI's vertical position** (5 clips; some clips match both).
- In the 12–19 band the same is true for 7 of 14 failures. In the below-12 band it's true for 0 of 5.
- The nostril signal tracks the frame's 99th-percentile intensity closely: median |r| is 0.50–0.61 in every band, which points to auto-ranging and global intensity changes.
- The box size varies within a clip by a median of about 20%, and in failures at 20 and above its changes follow the nostril signal (median |r| 0.42; 0.22 in successes).
  - Box size also follows the breathing rhythm in 14 of 30 correct clips below 20, so **head motion is partly caused by breathing**.

### 4. The slow component changes within a clip
- In **11 of 15** failures at 20 and above, the first and second halves of the clip have different dominant peaks. The same holds in 12 of 14 failures in the 12–19 band.
- Only 3 of 15 failures at 20 and above have one half that gets the label right.
- So the slow component comes and goes. It's not a steady second rhythm.

### 5. The breathing component is weaker at fast rates
**Figure F3:**
- **Share of in-band power near the label (±0.03 Hz), median:** 0.29 (below 12), 0.29 (12–19), **0.17** (20 and above).
- **Absolute amplitude at the label rate (narrow-band SD), median:** 1.31, 1.33 and 1.00 intensity units for the same three bands.
- **Share of in-band power at 6–12 bpm:** about the same across bands (0.32–0.45).

So at fast rates the breathing component is smaller, and the slow contamination is just as large. Faster breaths are shallower, which fits this.

### 6. Frame rate, freezes, filter and window are not the cause
- **Frame rate** is 8.63–8.79 fps in every clip, not about 7 fps. Error isn't related to frame rate (Spearman ρ −0.01), usable length (−0.05) or number of freezes (0.10). See F4.
- **Filter** (v1 band-pass, applied twice by filtfilt): gain 0.99 at 20 bpm, 0.91 at 24 bpm and 0.66 at 28 bpm.
  - Only 4 clips are labelled 25 or above, and 3 of them read 7–11 bpm. Their failure is the slow peak, not attenuation.
- **Welch window** (30 s Hann, about 4 bpm wide):
  - a pure 20 bpm sine with large random-walk drift is still read as 20.0;
  - a 20 bpm sine plus a 10 bpm sine reads 20 until the 10 bpm component reaches **equal amplitude**, then 10;
  - filter edge transients carry about 8% of in-band power.
  - So the method works as designed. It fails because a comparable slow component exists in the real signal.

### 7. ROI placement from below the face
**Figure F5** shows 13 clips: all 10 paced at 20 bpm, plus three correct clips paced at 12, with three frames each.
- The camera looks **up at the face from below**, with the head tilted back.
- The tracked box usually covers the nose but **also takes in the mouth, upper lip or eyes**, and its size changes between frames.
- In **2 of 13** clips (S29, S33) the box is on the **chin or neck** in at least one of the three frames. S29's last frame is a missed detection, so the last box was held.
- These problems also appear in successful clips, so placement is a contributing noise source but doesn't explain the failures by itself. It can't be fixed reliably after recording.

### 8. Other face regions do not help
At 20 and above, the dominant peak is within 2 bpm of the label in:
- **nostril:** 6 of 21
- **forehead:** 3
- **cheek:** 2
- **whole face:** 3
- **any of nostril, forehead or cheek:** 8

Fusing face regions is therefore not a strong candidate.

## Candidate changes, ranked (at most 5; none has been run)
None of these uses a prior toward the mean rate, and each can still output any rate from 6 to 30 bpm.

**1. Remove global intensity changes before the spectrum.**
- **Change:** regress the frame's 1st/99th-percentile intensity series and the background-patch series out of the nostril signal (least squares, after the same freeze handling and resampling). Then apply v1's spectral peak.
- **Reason:** the nostril signal tracks the frame's intensity range (|r| 0.5–0.6); v1's wrong peak is the background's peak in 7 of 15 failures at 20 and above; background in-band variation is about 0.3× the nostril's.
- **Expected effect:** fixes a share of the failures where the background is involved, at 20 and above and in 12–19. Small effect below 12.
- **Risk:** if auto-ranging partly follows face temperature, some breathing signal is removed. Which regressors to use is chosen inside the training folds.

**2. Take the median of short windows instead of one whole-clip spectrum.**
- **Change:** find the peak in overlapping shorter windows (window length chosen in the inner folds from 15, 20 or 30 s; 5 s step) and report the median of the per-window peaks.
- **Reason:** the slow component comes and goes: in 11 of 15 failures at 20 and above, the two halves disagree. A steady breathing rhythm should win most windows.
- **Expected effect:** fixes failures caused by brief slow episodes.
- **Risk:** shorter windows give a wider spectral peak, which could worsen 8 vs 12 bpm separation. It may not help when the slow component lasts the whole clip.

**3. Judge peaks against the local noise floor (spectral whitening).**
- **Change:** divide the PSD by a smooth estimate of its background (running median over ±k bpm, with k chosen in the inner folds), then take the largest peak.
- **Reason:** the raw spectrum falls steeply with frequency, and in 5 of 15 failures at 20 and above the breathing peak exists but is 2nd or 3rd largest.
- **Expected effect:** helps when the breathing peak is present but smaller.
- **Risk:** it could pick higher-frequency peaks in slow clips. The below-12 band already over-reads in 5 of 11 clips (v1 reads 10–20 at a pacer rate of 8), so this band may get worse.

**4. Remove head-motion signals before the spectrum.**
- **Change:** regress the ROI centre (x, y) and box-size series out of the nostril signal. May be combined with candidate 1, as a separately named variant.
- **Reason:** the head-motion peak is v1's peak in 5 of 15 failures at 20 and above, and 7 of 14 failures in 12–19. Box size follows the signal in failures (|r| 0.42).
- **Expected effect:** fixes some failures caused by motion.
- **Risk is high:** box size also follows the breathing rhythm in 14 of 30 correct slow clips, so this can remove real breathing. Ranked below candidates 1–3 for that reason.

**5. (none)** Every other idea investigated lacks support in the evidence:
- fusing face regions (no better than the nostril at 20 and above);
- harmonic or subharmonic correction (the errors aren't at half the rate);
- widening the filter (only 4 clips are labelled 25 or above, and they fail for the slow-peak reason);
- a better ROI (can't be checked automatically, and the problem also appears in successful clips).

## Caveats for Stage 2
- **Bias from choosing on the same data:** these candidates were chosen after looking at all 70 clips, including the former confirmatory set. Even with nested leave-one-subject-out (LOSO) evaluation, the shortlist itself was influenced by those clips, so any improvement found will be optimistic.
- **Narrow rate coverage:** only 21 clips are at 20 bpm or above, 10 of them paced at exactly 20 bpm. Nothing is paced between 12 and 20 or above 20.
