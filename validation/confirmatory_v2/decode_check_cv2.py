"""
decode_check_cv2.py -- decode-ability check for the confirmatory_v2 files (author-requested, 2026-11-28).

For each of the 66 files: open with cv2.VideoCapture (the decoder diag_extract.process uses) and
count how many frames read() returns until the end. Each frame is discarded immediately:
nothing is saved, displayed or measured. No face detection, ROI or signal work.

  python validation/confirmatory_v2/decode_check_cv2.py
Output: validation/confirmatory_v2/decode_check_confirmatory_v2.csv (subject IDs only)
"""
import os, csv, json, time
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(os.path.expanduser("~"), 'Desktop', 'Experiment validate dataset')


def main():
    paths = json.load(open(os.path.join(PROJ, "private", "participant_key_confirmatory_v2.json"),
                           encoding="utf-8"))["original_file_paths_relative_to_dataset"]
    man = list(csv.DictReader(open(os.path.join(HERE, "dataset_manifest_confirmatory_v2.csv"), encoding="utf-8")))
    out = []
    for m in man:
        t0 = time.time(); path = os.path.join(DATA, paths[m["clip_id"]])
        cap = cv2.VideoCapture(path); opened = bool(cap.isOpened()); n = 0; err = ""
        try:
            while opened:
                ok, _ = cap.read()          # decoded frame is discarded at once
                if not ok:
                    break
                n += 1
        except Exception as e:              # noqa: BLE001 -- report, do not hide
            err = repr(e)
        finally:
            cap.release()
        hdr = int(m["n_frames"]) if m["n_frames"] else None
        r = {"clip_id": m["clip_id"], "codec": m["codec"], "opened": opened, "frames_read": n, "header_frames": hdr,
             "frames_read_equals_header": (hdr == n) if hdr is not None else "", "decode_ok": opened and n > 0 and not err,
             "error": err, "seconds": round(time.time() - t0, 1)}
        out.append(r); print(r, flush=True)
    with open(os.path.join(HERE, "decode_check_confirmatory_v2.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, list(out[0].keys())); w.writeheader(); w.writerows(out)
    bad = [r["clip_id"] for r in out if not r["decode_ok"]]
    print("SUMMARY opened", sum(r["opened"] for r in out), "/", len(out), "| decode_ok", sum(r["decode_ok"] for r in out),
          "| frames_read == header", sum(r["frames_read_equals_header"] is True for r in out), "| FAILED:", bad)


if __name__ == "__main__":
    main()
