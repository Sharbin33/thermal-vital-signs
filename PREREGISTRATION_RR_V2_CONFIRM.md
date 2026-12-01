# Preregistration: independent test of v1 on the confirmatory_v2 set

- **Written:** 2026-11-28, on branch `rr-v2-cv`.
- **Nothing has been opened:** no confirmatory_v2 clip has been decoded, opened or analysed. Only file metadata was read, for the manifest.
- **Freeze:** git tag `rr-v2-confirm-frozen`. The commit hash is recorded at the end of this file.
- **Status of the criteria: PROPOSED, awaiting the author's approval.** `validation/confirmatory_v2/run_confirm_v2.py` refuses to run until `validation/confirmatory_v2/criteria_confirm_v2.json` says `"status": "APPROVED"`.

## 1. Estimator
- **The primary and only verdict-relevant estimator is v1, exactly as at tag `rr-final-frozen-v2`, unchanged.**
  - Code: `rr_primary.spectral_peak_rr`, fed by the frozen extraction path (`validation/flir_rr/diag_extract.py`, `respiratory_rate.py`, `thermal_palette.py`).
  - The run script takes these files from the tag with `git show` into a temporary folder, imports them from there, and checks that every module came from that folder.
- **Fixed parameters** (as in `PREREGISTRATION_RR_FINAL.md`):
  - signal: MediaPipe nostril ROI (landmarks 4 and 13) on rainbow-palette LUT pseudo-intensity, holding the last ROI on a miss;
  - freezes: freezes over 0.5 s split the clip, and the longest clean segment is used, resampled uniformly;
  - spectrum: z-score, Butterworth band-pass 0.1–0.5 Hz (order 3, zero-phase), Welch with 30 s Hann segments, 50% overlap and nfft 8192;
  - estimate: RR = 60 × the dominant peak frequency in 6–30 bpm; less than 10 s of signal gives no reading.
- **No other estimator can affect the verdict:** not the old peak counter, not any v2 variant, and not the ML ensemble. The peak counter is reported descriptively only.

## 2. Data
- **Manifest:** `validation/confirmatory_v2/dataset_manifest_confirmatory_v2.csv`, **SHA-256 `b4bc3a436e0bf0c286cc2114d97a7b6b404293ec50962dc5119fb624b3f97707`**. This is the CRLF working-copy file that the script checks. It is manifest v2, with hand counts added on 2026-11-28; v1 was `c7fc5bc7…`.
- **Clips:** 66, from 11 subjects (S36–S46), 6 per subject: normal breathing, and paced at 8, 12, 16, 20 and 24 bpm.
- **Paced clips:** 55, i.e. 11 at each rate. Each file is checked against its SHA-256 before decoding.
- **Paced ground truth:** the pacer rate in the file name (manifest `pacer_rate_bpm`).
  - The pacer's timing was checked with a stopwatch at 20 bpm (11th breath at about 30 s). The same timing code is used at all rates, and the other rates were not timed separately.
- **Normal-breathing clips are descriptive only, and their labels are flagged unreliable.** They take no part in any criterion.
  - Hand counts from the recorder's sheet were added on 2026-11-28: breaths in 60 s, inhale plus exhale = 1, with `label_source` = "hand count over 60 s, recorder's sheet".
  - S39 (33) and S44 (32) are flagged "implausibly high for resting adult, label unverified".
  - Paced clips: `hand_count` = "not taken", flagged "pacer adherence not checked".

## 3. Handling rules (fixed now)
1. **All clips stay in.** No exclusions.
2. **Frame rate:** clips **below 6 fps** and clips at **6 fps and above** are also reported separately, as secondary results.
   - The verdict uses all paced clips.
   - Below 6 fps (by manifest mean fps): S36 (all 6 clips, 3.3–5.4 fps), S42 (all 6, 5.2–5.5), S37_p24 (5.95), S45_p08 (5.91), S45_p12 (5.98) and S45_p20 (5.47). That is 16 clips, 14 of them paced.
3. **S45_p20** (96.4 s, much longer than the other clips) is **kept and flagged**.
4. **Clips whose video track is shorter than the file** (all 6 S36 clips, by 3–8 s) are **kept and flagged**.
5. **The participant who is the researcher, S45, is kept.** Results are also reported **with and without S45**, as secondary results.
6. **AV1 clips** (24 clips: all of S36, S37, S42 and S45) are decoded directly with OpenCV.
   - **Checked on a development clip:** OpenCV's bundled FFmpeg here decodes AV1. On FLIR_20261115_112443.mp4, the first frame and the next 50 decoded correctly.
   - **If an AV1 clip still fails to decode** (first frame not readable), it is converted to H.264 with exactly this command, and the ffmpeg version and the converted file's SHA-256 are logged:
     `ffmpeg -hide_banner -nostdin -i IN.mp4 -map 0:v:0 -c:v libx264 -qp 0 -preset veryslow -pix_fmt yuv420p -fps_mode passthrough -an -map_metadata 0 OUT.mp4`
     This is lossless (`-qp 0`), keeps the variable timestamps (`-fps_mode passthrough`) and keeps the video track only.
   - ffmpeg is not installed now. If conversion is needed and ffmpeg is still missing, that clip gives no reading (reason `av1_not_decodable_and_no_ffmpeg`) and counts as a miss.
   - Converted clips are listed in the results.
7. **No relabelling and no parameter change.** After approval, nothing in this file, the criteria file, the code or the manifest changes.

## 4. Criteria (PROPOSED: the author's text, verbatim)
> **C1:** MAE on paced clips of 2.5 bpm or less.
> **C2:** at least 60% of paced clips within 2 bpm of their own pacer rate, and at least 40% within 2 bpm in each of the 20 and 24 bpm groups; a clip with no reading counts as a miss.
> **C3:** octave errors (estimate about 2x or 0.5x the label) in at most 10% of paced clips.
> **Verdict:** PASS if all three pass, FAIL if all three fail, MIXED otherwise, INCOMPLETE if any can't be evaluated.

### How the criteria are applied (55 paced clips, 11 per rate)
- **C1:** MAE over paced clips that give a reading, ≤ 2.5 bpm.
- **C2:** at least **33 of 55** within 2 bpm of their own pacer rate, **and** at least **5 of 11** at 20 bpm, **and** at least **5 of 11** at 24 bpm. A clip with no reading counts as a miss.
- **C3:** at most **5 of 55** octave errors. An octave error is estimate / label within ±10% of 2 or of 0.5, the v1 rule. A clip with no reading is not an octave error.
- **When a criterion can't be evaluated** (proposed detail, part of the approval):
  - C1 and C3 are NOT_EVALUABLE if fewer than **80% of paced clips (44 of 55)** give a reading;
  - C2 is NOT_EVALUABLE only if the 20 or 24 bpm group is absent.
  - Any NOT_EVALUABLE criterion makes the verdict INCOMPLETE.

## 5. Secondary reports (descriptive; cannot change the verdict)
- **Per pacer rate (8, 12, 16, 20, 24):** n, number within 2 bpm, MAE and median estimate. Also the number within 2 bpm of a *different* pacer rate.
- **Within-subject rate tracking:** for each subject, the Spearman correlation between estimate and pacer rate across their 5 paced clips. Reported as the median, and the number of subjects with a positive correlation.
- **Subgroups,** each with the C1, C2 and C3 quantities:
  - below 6 fps vs 6 fps and above;
  - without the researcher (S45) vs S45 only;
  - H.264 vs AV1, which matches the two sessions;
  - flagged clips: S45_p20 and S36.
- **Agreement:** Bland–Altman bias and limits of agreement, and an estimate-vs-pacer plot.
- **The old peak counter** on the same signals: MAE and number within 2 bpm. Descriptive only.
- **Normal-breathing clips:** v1 estimates only. Their labels (the recorder's 60 s hand counts, two of them flagged implausibly high) are flagged unreliable.
- **Problem clips:** clips with no reading and their reasons; weak face detection (below 80% of frames); any AV1 conversions.

## 6. Prior evidence and limits (stated before the run)
- **Development evidence on v1** (70 clips, LOSO, `REPORT_RR_V2.md`):
  - within 2 bpm in 6 of 21 clips labelled 20 bpm and above;
  - 3 of 10 paced clips at 20 bpm;
  - overall MAE 4.30.
  - **These criteria are therefore demanding for v1, especially C2's requirement at 20 and 24 bpm.** That's expected and is not a reason to change them.
- **New rates:** v1 has never been tested at 16 or 24 bpm.
- **Small sample:** 11 subjects, 11 clips per rate. Power is low, and a single subject can shift any count.
- **Order confound:** every subject was recorded in the same order (normal → 8 → 12 → 16 → 20 → 24, from file creation times; the notes' order number is missing). So rate is confounded with time in the session.
- **Session confound:** the low-fps and AV1 clips are the same four subjects, all from the 2026-11-28 session. Frame rate, codec and session can't be separated.
- **Researcher as participant:** S45 is the researcher, who knew the study's aims. This is why results are also reported without S45.
- **Missing notes:** no recording notes were supplied (camera angle and distance, frame-rate setting, locked scale), so these can't be used to explain results.
- **One camera model and setup:** a phone FLIR camera with rainbow-palette export (the LUT is approximate), variable frame rate with freezes, and the same view as the development data.
- **Pacer timing:** verified with a stopwatch at 20 bpm only.

## 7. Procedure
1. **Approval.** The author reviews the criteria and sets `criteria_confirm_v2.json` to `"status": "APPROVED"`. The approval commit changes nothing else.
2. **One run.** `python validation/confirmatory_v2/run_confirm_v2.py` runs once. It writes `result/rr_v2_confirmatory/RUN_LOCK` and refuses any second run.
3. **Outputs.** The results go to `result/rr_v2_confirmatory/`: `metrics.json`, `per_clip.csv` and the plots. The verdict is reported per criterion, whatever it is.
4. **No retuning.** Nothing is retuned and no other method is tried on these clips.

## Amendments
(none)

## Freeze record
- Tag `rr-v2-confirm-frozen` → commit `fbffaee17f00cc2d70e6e3bb543e224fb5f94544` (2026-11-28).
- v1 code: tag `rr-final-frozen-v2` → commit `9484c45e6979323e2b2e74d630b47d100e3d235a`.
- Manifest SHA-256: `c7fc5bc72929be8c2e4a597deafa5e2f5905ad038ce19fc43abc86fb4cc5bdcb` (working copy, which the script checks). The LF-normalised copy stored in git has SHA-256 `608ffb21b171b023e036c6a1ad75999185db1121eaa76d8e37d77b35fa33b1f4`.
- Criteria at freeze: PROPOSED.
- **v2 (current):** tag `rr-v2-confirm-frozen-v2` → commit `60da7b4b7014b5f15f13c9f3e5e401afa1918e6d` (2026-11-29).
  - Manifest SHA-256: `b4bc3a436e0bf0c286cc2114d97a7b6b404293ec50962dc5119fb624b3f97707` (working copy, which the script checks). The LF-normalised copy stored in git has SHA-256 `a2de9b24ca9ebfdebf8ee0731374b77b0913a778942b8a20a8604f6d3988d14a`.
  - Changed since v1: normal-clip hand counts added, so the manifest hash changed. Estimator, criteria and handling rules are unchanged. Criteria still PROPOSED.
