# Independent test of v1 on the confirmatory_v2 set: result

**Verdict: PASS.** v1 passed all three preregistered criteria (C1, C2, C3) on 55 paced-breathing clips from 11 new adults (S36–S46), at pacer rates of 8–24 breaths/min.

**Summary as shown on the dashboard** ("Validated for paced breathing only"): Passed a preregistered test on 55 paced-breathing clips from 11 adults (8-24 breaths/min): mean error 1.9 bpm, 42/55 within 2 bpm. Spontaneous breathing is not validated and tends to read low. An earlier preregistered test (20 clips, 10 adults) failed. For research use only. Not a medical device. Validated only for paced breathing at 8-24 breaths/min under the recorded conditions (camera below the face, angled up at the nostrils).

The result applies to **paced breathing only**:
- On the 11 normal-breathing clips, which are descriptive only and have unverified labels, v1 agreed poorly with the hand counts (section 5).
- The earlier preregistered test of the same estimator (20 clips, 10 adults) **failed**, and that result stands (`REPORT_RR_FINAL.md`).

## 1. What was run
- **Preregistration:** `PREREGISTRATION_RR_V2_CONFIRM.md`, frozen at tag `rr-v2-confirm-frozen-v2`. The criteria were approved by the author on 2026-11-29 (commit `bea433b`; text unchanged).
- **Estimator:** v1 exactly as at tag `rr-final-frozen-v2` (commit `9484c45`). It was loaded from the tag at run time, and every module was checked as coming from there. No other estimator affects the verdict.
- **Run:** a single run on 2026-11-29, 20:37–21:40, at commit `bea433b`. The script then wrote a `RUN_LOCK`, which blocks any second run.
- **Outputs:**
  - the run wrote to `result/rr_v2_confirmatory/`, which keeps the lock;
  - an identical copy is in `result/rr_v2_confirm/`: `metrics.json`, `per_clip.csv`, `paced_estimate_and_bland_altman.png`, `run.log`, `series/`.
- **Data handling:**
  - all 66 files matched their manifest hashes;
  - all 66 decoded directly with OpenCV, so no AV1 conversion was needed;
  - no clip was excluded and none gave no reading;
  - no clip had weak face detection (below 80% of frames).

## 2. Verdict per criterion (55 paced clips, 11 per rate)

| criterion | threshold | result | verdict |
|--|--|--|--|
| **C1:** MAE on paced clips | ≤ 2.5 bpm | **1.89 bpm** (55 of 55 clips gave a reading) | **PASS** |
| **C2:** within 2 bpm of own pacer rate | ≥ 33 of 55 overall, and ≥ 5 of 11 at both 20 and 24 bpm | **42 of 55 (76%)**; 20 bpm: **7 of 11**; 24 bpm: **8 of 11** | **PASS** |
| **C3:** octave errors | ≤ 5 of 55 | **1 of 55** (S41_p08: 14.4 vs 8) | **PASS** |
| **Overall** | | | **PASS** |

- **Agreement (Bland–Altman):** bias −1.0 bpm; limits of agreement −8.2 to +6.2 bpm. Most clips are very close, and a few large misses make the limits wide.
- **Overlap with neighbouring rates:** 13 of 55 estimates were also within 2 bpm of a *different* pacer rate. The rates are only 4 bpm apart, so an estimate halfway between two rates counts for both.

## 3. Results by pacer rate

| pacer rate | n | within 2 bpm | MAE | median estimate |
|--|--|--|--|--|
| 8 | 11 | 9 | 1.20 | 8.1 |
| 12 | 11 | 7 | 2.03 | 11.9 |
| 16 | 11 | 11 | 0.61 | 16.1 |
| 20 | 11 | 7 | 3.12 | 19.7 |
| 24 | 11 | 8 | 2.50 | 23.7 |

**Large misses (more than 4 bpm off)**, 10 clips:
- at 20 bpm, read about half the rate: S39_p20 (11.1), S45_p20 (11.1), S46_p20 (8.1);
- S39_p24 (8.6);
- S36_p08 (12.4) and S36_p24 (16.8). S36 is the lowest-fps subject, and its video track is shorter than the file;
- S38_p12 (18.7);
- S41_p08 (14.4, the octave error) and S41_p12 (7.8);
- S44_p12 (7.1).

## 4. Secondary reports (preregistered; they cannot change the verdict)

| subgroup | paced clips | MAE | within 2 bpm | octave errors |
|--|--|--|--|--|
| Below 6 fps | 14 | 1.89 | 11 (79%) | 0 |
| 6 fps and above | 41 | 1.89 | 31 (76%) | 1 |
| Without the researcher (S45 excluded) | 50 | 1.89 | 38 (76%) | 1 |
| Researcher only (S45) | 5 | 1.96 | 4 | 0 |
| H.264 (27 Nov session) | 35 | 2.03 | 26 (74%) | 1 |
| AV1 (28 Nov session) | 20 | 1.66 | 16 (80%) | 0 |
| Flagged clips (S36 track shorter than file; S45_p20 96 s) | 6 | 4.09 | 3 | 0 |

- **Low frame rate did not hurt.** Clips below 6 fps, down to 3.3 fps, did as well as the rest.
- **The verdict does not depend on the researcher.** Without S45 the criteria quantities are almost identical.
- **Flagged clips did worse,** mainly S36's six clips: MAE 4.1, 3 of 6 within 2 bpm.
- **Within-subject rate tracking:** the Spearman correlation between estimate and pacer rate across each subject's five paced clips is **positive in 11 of 11 subjects** (median 0.90).
  - Every subject was recorded in the same order (8 → 12 → 16 → 20 → 24 after normal breathing), so **rate is confounded with time in the session**. This tracking can't be separated from a time trend.
- **The old peak counter is worse** (descriptive only): MAE 3.25; 24 of 55 within 2 bpm.

## 5. Normal-breathing clips (descriptive only; labels flagged unreliable)
The labels are the recorder's 60 s hand counts (inhale plus exhale = 1). S39 (33) and S44 (32) are flagged "implausibly high for resting adult, label unverified".

| clip | hand count | v1 estimate | difference | flags (other than missing notes) |
|--|--|--|--|--|
| S36_normal | 24 | 13.5 | −10.5 | low fps (5.36), video track shorter than file |
| S37_normal | 20 | 14.4 | −5.6 | |
| S38_normal | 25 | 10.2 | −14.8 | |
| S39_normal | 33 | 10.2 | −22.8 | implausibly high, label unverified |
| S40_normal | 14 | 13.9 | −0.1 | |
| S41_normal | 23 | 12.1 | −10.9 | |
| S42_normal | 14 | 11.3 | −2.7 | low fps (5.21) |
| S43_normal | 21 | 20.2 | −0.8 | |
| S44_normal | 32 | 10.4 | −21.6 | implausibly high, label unverified |
| S45_normal | 22 | 21.9 | −0.1 | low fps (6.37) |
| S46_normal | 22 | 7.6 | −14.4 | |

- **Agreement is poor:** v1 is within 2 bpm of the hand count in **3 of 11** clips. It is always below the count: mean difference −9.5 bpm, MAE 9.5. Without the two flagged labels: MAE 6.7, still 3 of 9 within 2 bpm.
- **Why can't be decided from this data.** Possible explanations: the hand counts are high (three are above 24/min, unusual for resting adults); v1 under-reads spontaneous breathing at 20/min and above, as in the development data; or both.
- **It isn't an accuracy result**, but it means the PASS can't be extended to spontaneous breathing.

## 6. How this fits with the earlier results
- **The first preregistered test of v1 failed** (`REPORT_RR_FINAL.md`): 20 clips from 10 adults, 9 of the 10 paced clips at 20 bpm, and normal clips judged against hand counts. In that set, v1 under-read clips at 20 bpm and above.
- **This test passed on paced breathing** at 8–24 bpm, including 7 of 11 clips at 20 bpm and 8 of 11 at 24 bpm.
- **The recordings differ,** but how can't be pinned down. The recording notes (camera angle, distance, frame-rate setting, locked scale) were not supplied. The difference in result can't be attributed to the set-up, the people, or chance.
- **The normal-breathing pattern (reading too low) is the same in both sets.**

## 7. Limits
- **Sample:** 11 subjects, 11 clips per rate. One camera model and export, with variable frame rate.
- **Fixed recording order:** rate is confounded with time in the session.
- **Pacer:** timing verified with a stopwatch at 20 bpm only (same code at all rates). Adherence to the pacer was not checked.
- **Researcher as participant:** S45, though results are unchanged without them.
- **Missing notes:** no camera-position or frame-rate-setting notes.
- **Paced breathing only:** these are adults breathing to a visual pacer, not spontaneous breathing.

## 7a. Status of other files
- **`REPORT_RR_FINAL.md`** (the failed first test) is unchanged: that verdict stands.
- **`REPORT_RR_V2.md`** (the development-set variant search, "no improvement found") is unchanged.

## 8. Dashboard and API wording (approved by the author 2026-11-29; applied)
- **Badge:** "Validated for paced breathing only"
- **Status label:** "Passed a preregistered test on 55 paced-breathing clips from 11 adults (8-24 breaths/min): mean error 1.9 bpm, 42/55 within 2 bpm. Spontaneous breathing is not validated and tends to read low. An earlier preregistered test (20 clips, 10 adults) failed. For research use only. Not a medical device."
- **Intended use:** the existing text (resting adults, controlled conditions, face-wide thermal rhythm, not nostril-airflow-specific, not a clinical device), plus: "Validated only for paced breathing at 8-24 breaths/min under the recorded conditions (camera below the face, angled up at the nostrils)."
  - "frontal view" was removed from the earlier text, because it contradicts the camera position.
- **Unchanged:** RR stays out of the status flags, and the peak counter stays labelled unvalidated.
