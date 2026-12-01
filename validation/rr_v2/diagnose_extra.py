"""
diagnose_extra.py -- Stage 1 extras: other ROIs, within-clip stationarity, shared-contaminant checks,
plus a contact sheet of real frames with the tracked nostril ROI drawn (ROI placement check).

Diagnosis only (no candidate estimator). Decodes single frames from the videos; zipped clips are
streamed to a temp file and deleted.

  python validation/rr_v2/diagnose_extra.py
"""
import os, sys, csv, json, zipfile, shutil, tempfile
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJ); sys.path.insert(0, HERE)
import diagnose as D
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

OUT = D.OUT
DATA = os.path.join(os.path.expanduser("~"), 'Desktop', 'Hand taken new dataset')
KEY = os.path.join(PROJ, "private", "participant_key.json")       # real file paths (git-ignored)


def top(x, fs):
    f, p = D.v1_psd(x, fs); b = (f >= .1) & (f <= .5)
    return float(f[b][np.argmax(p[b])] * 60)


def stats():
    man = list(csv.DictReader(open(os.path.join(PROJ, "validation", "rr_final", "dataset_manifest.csv"), encoding="utf-8")))
    diag = {r["clip_id"]: r for r in csv.DictReader(open(os.path.join(OUT, "per_clip_diag.csv")))}
    out = []
    for m in man:
        A = D.load(m); lab = float(m["label_bpm"]); x, fs, _ = D.resample(A, "nose")
        e = {k: top(D.resample(A, k)[0], fs) for k in ("nose", "forehead", "cheek", "whole")}
        n = len(x) // 2; h1, h2 = top(x[:n], fs), top(x[n:], fs)
        r = diag[m["clip_id"]]
        out.append(dict(clip_id=m["clip_id"], label=lab, band=">=20" if lab >= 20 else ("12-19" if lab >= 12 else "<12"),
                        **{f"{k}_top_ok": bool(abs(v - lab) <= 2) for k, v in e.items()},
                        **{f"{k}_top": round(v, 2) for k, v in e.items()},
                        half1=round(h1, 2), half2=round(h2, 2), halves_agree=bool(abs(h1 - h2) <= 2),
                        v1_ok=bool(abs(float(r["v1"]) - lab) <= 2), v1_over_label=float(r["v1"]) / lab,
                        bg_or_motion_peak_is_v1_peak=(r["bg_peak_matches_v1"] == "True" or r["cy_peak_matches_v1"] == "True"),
                        abs_corr_nose_bg=abs(float(r["corr_nose_bg"])),
                        abs_corr_nose_p99=abs(float(r["corr_nose_p99"])) if r["corr_nose_p99"] not in ("", "None") else None))
    summ = {}
    for b in ("<12", "12-19", ">=20"):
        q = [o for o in out if o["band"] == b]; bad = [o for o in q if not o["v1_ok"]]
        summ[b] = {"n": len(q), **{f"top_peak_within2_{k}": sum(o[f"{k}_top_ok"] for o in q) for k in ("nose", "forehead", "cheek", "whole")},
                   "n_v1_fails": len(bad),
                   "fails_v1_peak_shared_with_bg_or_motion": sum(o["bg_or_motion_peak_is_v1_peak"] for o in bad),
                   "fails_halves_disagree": sum(not o["halves_agree"] for o in bad),
                   "fails_v1_over_label": sorted(round(o["v1_over_label"], 2) for o in bad),
                   "median_abs_corr_nose_p99": float(np.median([o["abs_corr_nose_p99"] for o in q if o["abs_corr_nose_p99"] is not None]))}
    json.dump({"per_clip": out, "summary": summ}, open(os.path.join(OUT, "extra_roi_stationarity.json"), "w"), indent=1)
    return out, summ


def frame_at(path, t_s):
    cap = cv2.VideoCapture(path); cap.set(cv2.CAP_PROP_POS_MSEC, t_s * 1000.0)
    ok, fr = cap.read(); cap.release()
    return fr if ok else None


def roi_sheet(clips):
    paths = json.load(open(KEY, encoding="utf-8"))["original_file_paths"]
    man = {m["clip_id"]: m for m in csv.DictReader(open(os.path.join(PROJ, "validation", "rr_final", "dataset_manifest.csv"), encoding="utf-8"))}
    tmp = tempfile.mkdtemp(prefix="rrv2_roi_")
    fig, ax = plt.subplots(len(clips), 3, figsize=(9, 3.4 * len(clips)))
    try:
        for i, cid in enumerate(clips):
            m = man[cid]; A = D.load(m); fp = paths[cid]
            if "::" in fp:
                z, mem = fp.split("::"); dst = os.path.join(tmp, "clip.mp4")
                with zipfile.ZipFile(os.path.join(DATA, z)) as zf, zf.open(mem) as s, open(dst, "wb") as d:
                    shutil.copyfileobj(s, d, 1 << 22)
                vp = dst
            else:
                vp = os.path.join(DATA, fp)
            ts = A["ts"]
            for j, frac in enumerate((0.1, 0.5, 0.9)):
                k = int(frac * (len(ts) - 1)); fr = frame_at(vp, float(ts[k]))
                a = ax[i][j]; a.axis("off")
                if fr is None:
                    continue
                cx, cy, hw, hh = (int(A[q][k]) for q in ("cx", "cy", "hw", "hh"))
                cv2.rectangle(fr, (cx - hw, cy - hh), (cx + hw, cy + hh), (255, 255, 255), 6)
                a.imshow(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
                a.set_title(f"{cid} t={ts[k] - ts[0]:.0f}s mp={'Y' if A['mp_hit'][k] else 'N'}", fontsize=8)
            if vp.startswith(tmp):
                os.remove(vp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "F5_roi_contact_sheet.jpg"), dpi=70); plt.close(fig)


if __name__ == "__main__":
    out, summ = stats()
    print(json.dumps(summ, indent=1))
    # all 20 bpm paced clips (fails and successes) + three 12 bpm successes for comparison
    clips = ["S25_paced", "S27_paced", "S29_paced", "S30_paced", "S31_paced", "S32_paced", "S34_paced",
             "S28_paced", "S33_paced", "S35_paced", "S03_paced", "S08_paced", "S14_paced"]
    roi_sheet(clips)
    print("contact sheet written")
