# Manifest: confirmatory_v2 ("Experiment validate dataset")

- **Built:** 2026-11-28 by `build_manifest_cv2.py`.
- **Set:** `confirmatory_v2`, i.e. held-out clips for a future independent test.
- **Files:** `dataset_manifest_confirmatory_v2.csv` has one row per clip. Checks are in `manifest_checks_confirmatory_v2.json`.
- **Notes template:** `notes_template_confirmatory_v2.csv` (`clip_id` plus the notes fields) is for filling in the recording notes.

**Only file metadata was read**:
- file name and size, SHA-256 and CRC32 of the bytes;
- the MP4 header boxes (`mvhd`, `tkhd`, `mdhd`, `stts`, `stsd`), parsed directly. No video decoder was opened.

**Nothing was done to the content**: no frame was decoded, no face detection was run, no signal was extracted, and no estimator was run.

## Summary

| item | value |
|--|--|
| Clips | 66 |
| Subjects | 11 (S36–S46; S01–S35 are the earlier development subjects) |
| Clips per subject | **6 for every subject**: normal, paced 8, 12, 16, 20 and 24 bpm |
| Duplicates by SHA-256 | none within the set; none matching the earlier 70 clips |
| Extracted files vs source zips | all 66 zip members present and identical (size and CRC32) |
| Possible overlap with earlier subjects (names compared privately) | none found |
| Notes | normal-breathing hand counts only (`notes_confirmatory_v2.csv`, added 2026-11-28); all other notes fields missing |

## Fields that come from notes
- `order_number`, `camera_angle`, `camera_distance` and `frame_rate_setting` are `missing`, and `scale_locked` is `unknown`.
- **`hand_count` (updated 2026-11-28):**
  - normal clips: the recorder's sheet, breaths in 60 s, inhale plus exhale = 1, taken from `notes_confirmatory_v2.csv` (subject IDs only), with `label_source` = "hand count over 60 s, recorder's sheet";
  - S39 (33) and S44 (32) are flagged "implausibly high for resting adult, label unverified";
  - paced clips: "not taken", flagged "pacer adherence not checked".
- Every row is flagged `missing_notes(...)`.
- Normal-breathing clips remain descriptive only. Their labels are not verified.
- The paced clips' rate is taken from the file name, e.g. "(20)".
- **Nothing was guessed.** Fill in `notes_template_confirmatory_v2.csv`, and the manifest can be rebuilt from it.

## Metadata-only observations (flags are informational; all clips are kept)
- **Recording order:** `order_by_creation_time` comes from the file's creation time. It is a cross-check, **not** the notes' order number. Creation time may be the save or export time.
  - For every subject the order is the same: normal → 8 → 12 → 16 → 20 → 24.
  - Each subject's 6 clips span 6–20 minutes.
  - **Rate is therefore confounded with time in the session** (for example fatigue, warming up, or camera drift).
- **Two sessions:**
  - 2026-11-27, 16:59–18:29: S38, S39, S40, S41, S43, S44, S46;
  - 2026-11-28, 11:43–12:21: S36, S37, S42, S45.
- **`low_measured_fps(x)`:** 22 clips, i.e. **all 6 clips of S36, S42 and S45, and 4 of S37's**. All four subjects are from the 28 Nov session.
  - Mean fps (frames ÷ video-track duration): S36 3.3–5.4, S37 5.9–6.9, S42 5.2–5.5, S45 5.5–6.7.
  - The other 44 clips are 7.2–8.8 fps. S37's first two clips are at 7.2–7.3 and its rate falls across the session.
- **Variable frame rate everywhere:** every clip is VFR, with frame intervals of up to about 1.3–1.5 s (freezes).
- **`video_track_shorter_than_file(x s)`:** all 6 clips of S36. The file's duration exceeds the video track by 3–8 s.
- **`long_clip`:** S45_p20, 96.4 s. The others are 60–64 s.
- **Format:** all clips are 1080×1440. The codec is H.264 (`avc1`) in 42 clips and AV1 (`av01`) in 24.

## Measured fps
`measured_fps` is the mean rate over the whole video track (frames ÷ track duration), so freezes count in it. It is not the camera's frame-rate setting, which is a notes field and missing.

## Privacy
- **Tracked files** use subject IDs only, and `file_path` is `<drive-download part>::<clip_id>`.
- **Private key:** names and original file paths are in `private/participant_key_confirmatory_v2.json` (gitignored).
- **Videos** stay in `<USER_HOME>\Desktop\Experiment validate dataset\` and are not copied or tracked.
