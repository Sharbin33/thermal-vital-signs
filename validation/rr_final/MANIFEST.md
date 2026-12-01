# Dataset manifest: RR final evaluation

- **Files:** `dataset_manifest.csv` has one row per clip (70 rows). `manifest_checks.json` holds the duplicate and copy checks. `manifest_sha256.txt` holds the SHA-256 that the preregistration freezes. Builder: `build_manifest.py`.
- **Data location:** the videos stay where they are; see `DATASET_LOCATION.md` (gitignored). Dataset folder: `<USER_HOME>\Desktop\Hand taken new dataset\`.
- **Metadata only for confirmatory clips:** no confirmatory clip was decoded to build this. Their rows come from:
  - file name and size;
  - SHA-256 of the bytes;
  - the container's frame count and nominal fps (`cv2.CAP_PROP_FRAME_COUNT` / `CAP_PROP_FPS`, no frame read).

## Summary (v2, rebuilt 2026-11-26 after the Stage 3 follow-up)

| set | clips | subjects | paced | normal | clips with a usable label |
|--|--|--|--|--|--|
| exploratory (already analysed in `dataset2_eval`) | 50 | 25 (S01–S25) | 25 | 25 | 50 |
| confirmatory (never analysed) | 20 | 10 (S26–S35) | 10 | 10 | 20 |

- **Every clip has a label.** Paced = pacer rate by design; normal = hand count. See Labels.
- **v2 compared with v1:** only `label_bpm`, `label_source` and `flags` changed. Every hash, size, duration, path and set assignment is identical.
- **Pacer dial in the confirmatory set:** S26 = 12; S27–S35 = 20.

## Columns

| column | meaning |
|--|--|
| `clip_id` | `<subject_id>_<condition>` |
| `subject_id` | Participant code. S01–S25 are the same codes as in `result/dataset2_eval`; S26–S35 are the new participants in sheet order. The name key is `private/participant_key.json` (gitignored). |
| `file_path` | Redacted (2026-11-27): `<zip name>::<clip_id>`, or `loose_mp4::<clip_id>` for the loose confirmatory files. The real paths, relative to the dataset folder, are in `private/participant_key.json` (gitignored). Files are identified by `file_sha256`. |
| `condition` | `paced` (breathing with the pacer) or `normal` |
| `dial_setting` | Pacer dial value for paced clips (the group rate on the sheet); empty for normal |
| `measured_pacer_rate_bpm` | Rate the pacer actually delivered, measured with a stopwatch with no person. **Empty for every clip.** No per-clip measured rate is recorded; the pacer timing check is described in Labels. |
| `hand_count` | Value from `Thermal Dataset Readings1.xlsx`: normal-breathing count, or paced-breathing count for paced clips |
| `hand_count_duration_s` | 60. The sheet values are breaths per minute (see Labels). |
| `label_bpm` | Ground truth used. Normal = hand count. Paced = the dial setting (pacer rate by design). |
| `label_source` | Where `label_bpm` comes from |
| `clip_duration_s`, `fps_mean` | Container frame count / nominal fps, and their ratio. The recordings are variable frame rate, so these are approximate. |
| `camera_position_notes` | `not recorded`. No position log exists for these sessions. |
| `overlay_on` | `not recorded`. Not inspected for confirmatory clips, which are metadata only. |
| `set` | `exploratory` or `confirmatory` |
| `flags` | Known quality problems. Informational only: flagged clips stay in the results. |
| `file_sha256`, `file_size_bytes` | SHA-256 of the video bytes (the member bytes for zipped clips), and its size |

## Labels

- **The sheet values are breaths per minute, so no duration conversion is applied** (`label = hand_count`, `hand_count_duration_s = 60`).
  - **Why this departs from "convert using the clip duration":** that conversion was planned first and withdrawn before any analysis (see `result/dataset2_eval/PREREGISTRATION.md`).
  - S24_normal is 16.2 s long with a count of 15. Converting by duration would give 56 breaths/min, which is not plausible.
  - S01, S03 and S04's paced clips run 69–74 s, yet their counts equal the 12 bpm dial.
  - So the counts were taken per minute, not per clip.
  - **Confirmed (2026-11-26):** the person who recorded the handwritten sheet has confirmed it is correct.
- **Paced labels (v2):** `label_bpm` = the dial setting.
  - The `label_source` text in the CSV ("pacer by design (not independently stopwatch-verified), ...") was written before the timing check below. The frozen CSV is left unchanged.
  - Current wording: pacer by design, dial settings confirmed by the recorder against the handwritten sheet. Pacer timing was verified with a stopwatch at 20 bpm (11th breath at about 30 s). The same timing code is used at all rates, and other rates were not separately timed.
  - The pacer is the custom pacer page, which times each breath as 60/bpm seconds. Its rate therefore equals the dial by construction.
  - Pacer timing was verified with a stopwatch at 20 bpm (11th breath at about 30 s). The same timing code is used at all rates, and other rates were not separately timed.
  - `measured_pacer_rate_bpm` stays empty because there is no separate per-rate measurement.
  - The check removes the pacer as an explanation for the 20 bpm failures in the confirmatory run. It was made after that run and does not change the verdict.
- **Pacing lead-in:** pacing starts about **5 s after the recording starts**.
  - The whole clip is still used; no lead-in is trimmed.
  - The pipeline already drops everything before a freeze, since only the longest clean segment is kept. Any lead-in left over is included in the estimate.
- **Paced hand counts are a cross-check column only.** They stay in `hand_count` and are never used as a label.
  - A paced clip whose hand count differs from its dial by **more than 2 bpm** gets the flag `handcount_far_from_dial(...)`. It's a flag only: never an exclusion or relabel.
  - **No clip is flagged.** The largest difference is 1 bpm: S14 (11 at dial 12) and S17 (9 at dial 8). All the other 33 equal the dial.

## Duplicates (by SHA-256)
- Within the 70 clips: **no duplicates**.
- The two earlier clips in the first hand-taken folder (file names carry a participant name; see the local key) are **byte-identical to S02's clips**: S02_normal and S02_paced.
  - They aren't manifest rows, and each person is counted once.
  - S09, whose name those files carried, has their own distinct clips in dataset 2.
- The zips 001–004 and the xlsx in the dataset folder are identical (zip CRC and size per member; xlsx SHA-256) to the copies in `Downloads`.

## Flags present
- **`weak_face_detection(x%)`:** MediaPipe found the face in less than 80% of frames. Exploratory clips only (from the earlier decode): S01_normal 77%, S06_normal 42%, S06_paced 72%, S18_paced 74%, S22_paced 63%. Confirmatory clips aren't decoded yet, so this is unknown for them.
- **`no_peak_count_reading`, `short_clip(16.2s)`:** S24_normal.
- **`filename_typo(confirmed_by_author)`:** S26.
  - The correct name is recorded in the local name key.
  - Both file names misspell it (one initial differs), a typo confirmed by the author on 2026-11-26.
- **`handcount_far_from_dial(...)`:** none.

## Privacy (redacted 2026-11-27)
- **Tracked files now use subject IDs S01–S35 only.** The names were removed from this file, the CSV's `file_path` and flags, `manifest_checks.json`, the preregistration, the report and `validation/handtaken_eval.py`.
- **Name-to-ID key:** `private/participant_key.json` (gitignored). It holds the original file paths and the earlier hand-taken file names.
- **Frozen manifest:**
  - an unchanged copy is at `private/dataset_manifest_frozen_v2.csv`, SHA-256 `f50f5390…7bca`, the hash the preregistration and the confirmatory run used;
  - the tracked CSV no longer has that hash, because only `file_path` and one flag's text changed;
  - the frozen version is still in git at tags `rr-final-frozen` and `rr-final-frozen-v2`.
- **Not removed:** names remain in **git history**: the tagged commits, and one commit message (`89298f8`). Removing them would mean rewriting history, which would break the frozen tags. Decide before pushing whether to publish the history at all, or to push only a fresh, history-free copy.
