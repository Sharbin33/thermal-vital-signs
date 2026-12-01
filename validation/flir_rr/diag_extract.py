"""
diag_extract.py -- one pass per clip, recording raw per-frame series for the
RR diagnosis experiments (surrogate null, control ROI, differential signal,
auto-ranging check, motion). Nothing here changes the RR pipeline: the nostril
ROI replicates respiratory_rate.py v2 exactly (MediaPipe landmarks 4/13, hold
last ROI on a missed detection, palette-LUT pseudo-intensity) and is checked
against rr_results_v2.json afterwards.

Usage: python diag_extract.py <project_dir> <zip_dir> <work_dir> <out_dir>
Writes <out_dir>/<clip>.npz per clip (one clip extracted at a time, then deleted).
"""
import sys, os, zipfile, shutil
import numpy as np, cv2

proj, zipdir, work, out = sys.argv[1:5]
sys.path.insert(0, proj)
import respiratory_rate as rr
import thermal_palette as tp
import mediapipe as mp

CHEEK_LM = 117      # upper cheek below the eye (lateral, away from nostrils/mouth)
FOREHEAD_LM = 151   # forehead centre
BG_BOX = (0.05, 0.25, 0.12, 0.25)   # x0,x1,y0,y1 fractions: ceiling, top-left below logo


def box_mean(img, cx, cy, hw, hh):
    return rr._extract_roi_mean(img, (int(cx), int(cy), int(hw), int(hh)), img.shape[0], img.shape[1])


def overlap(a, b):
    ax0, ax1, ay0, ay1 = a[0] - a[2], a[0] + a[2], a[1] - a[3], a[1] + a[3]
    bx0, bx1, by0, by1 = b[0] - b[2], b[0] + b[2], b[1] - b[3], b[1] + b[3]
    w = max(0, min(ax1, bx1) - max(ax0, bx0)); h = max(0, min(ay1, by1) - max(ay0, by0))
    return w * h / max(1, (ax1 - ax0) * (ay1 - ay0))


def process(path):
    cap = cv2.VideoCapture(path)
    W, H = int(cap.get(3)), int(cap.get(4))
    fm = mp.solutions.face_mesh.FaceMesh(static_image_mode=False, max_num_faces=1, refine_landmarks=True,
                                         min_detection_confidence=0.3, min_tracking_confidence=0.3)
    bx = (int(BG_BOX[0] * W), int(BG_BOX[1] * W), int(BG_BOX[2] * H), int(BG_BOX[3] * H))
    keys = ["ts", "maxdiff", "nose", "nose_gray", "cheek", "forehead", "whole", "bg", "p1", "p99",
            "cx", "cy", "hw", "hh", "mp_hit", "cheek_overlap"]
    S = {k: [] for k in keys}
    prev_gray = None; last = None   # last = (nose_roi, cheek_c, fore_c)
    use_lut = None
    while True:
        ok, f = cap.read()
        if not ok:
            break
        S["ts"].append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)
        gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        S["maxdiff"].append(int(cv2.absdiff(gray, prev_gray).max()) if prev_gray is not None else 255)
        prev_gray = gray
        if use_lut is None:
            use_lut = tp.is_rainbow_palette(f)
        L = tp.bgr_to_pseudo_intensity(f) if use_lut else gray.astype(np.float32)
        r = fm.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
        roi = rr._get_nasal_roi_mediapipe(gray, r, H, W)
        hit = roi is not None
        if hit:
            lm = r.multi_face_landmarks[0].landmark
            ck = (lm[CHEEK_LM].x * W, lm[CHEEK_LM].y * H)
            fh = (lm[FOREHEAD_LM].x * W, lm[FOREHEAD_LM].y * H)
            last = (roi, ck, fh)
        elif last is None:
            # no face yet: same fallback as respiratory_rate.py, no controls available
            roi = rr._get_nasal_roi_fixed(np.nan_to_num(L, nan=0).astype(np.uint8), H, W)
            ck = fh = None
        else:
            roi, ck, fh = last
        S["mp_hit"].append(hit)
        if roi is None:
            for k in ["nose", "nose_gray", "cheek", "forehead", "cx", "cy", "hw", "hh", "cheek_overlap"]:
                S[k].append(np.nan)
        else:
            cx, cy, hw, hh = roi
            S["nose"].append(box_mean(L, cx, cy, hw, hh) if box_mean(L, cx, cy, hw, hh) is not None else np.nan)
            g = box_mean(gray, cx, cy, hw, hh); S["nose_gray"].append(np.nan if g is None else g)
            for k, c in (("cheek", ck), ("forehead", fh)):
                v = box_mean(L, c[0], c[1], hw, hh) if c is not None else None
                S[k].append(np.nan if v is None else v)
            S["cheek_overlap"].append(overlap((ck[0], ck[1], hw, hh), roi) if ck is not None else np.nan)
            S["cx"].append(cx); S["cy"].append(cy); S["hw"].append(hw); S["hh"].append(hh)
        sm = L[::4, ::4]; v = sm[np.isfinite(sm)]
        S["whole"].append(float(v.mean()) if v.size else np.nan)
        S["p1"].append(float(np.percentile(v, 1)) if v.size else np.nan)
        S["p99"].append(float(np.percentile(v, 99)) if v.size else np.nan)
        b = L[bx[2]:bx[3], bx[0]:bx[1]]; bv = b[np.isfinite(b)]
        S["bg"].append(float(bv.mean()) if bv.size else np.nan)
    cap.release(); fm.close()
    A = {k: np.array(v, dtype=float) for k, v in S.items()}
    A["W"] = W; A["H"] = H; A["use_lut"] = bool(use_lut)
    return A


if __name__ == "__main__":
    os.makedirs(work, exist_ok=True); os.makedirs(out, exist_ok=True)
    for z in sorted(f for f in os.listdir(zipdir) if f.startswith("datasett-") and f.endswith(".zip")):
        with zipfile.ZipFile(os.path.join(zipdir, z)) as zf:
            for m in sorted(n for n in zf.namelist() if n.lower().endswith(".mp4")):
                name = os.path.basename(m)
                dst_npz = os.path.join(out, name[:-4] + ".npz")
                if os.path.exists(dst_npz):
                    continue
                dst = os.path.join(work, name)
                with zf.open(m) as s, open(dst, "wb") as d:
                    shutil.copyfileobj(s, d, 1 << 22)
                A = process(dst)
                os.remove(dst)
                np.savez_compressed(dst_npz, **A)
                print(name, "frames", len(A["ts"]), "mp_hit", round(float(A["mp_hit"].mean()), 3),
                      "cheek_overlap_med", round(float(np.nanmedian(A["cheek_overlap"])), 3), flush=True)
