"""
stage2_exploratory.py -- Stage 2: primary estimator (rr_primary.spectral_peak_rr) on the 50
EXPLORATORY clips only. Every number this script writes is EXPLORATORY.

Uses the saved per-clip series from result/dataset2_eval/series/ (one decode pass per clip, made
earlier with validation/flir_rr/diag_extract.py). Refuses to touch any confirmatory row.

  python validation/rr_final/stage2_exploratory.py
"""
import os, sys, csv, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJ); sys.path.insert(0, HERE)
import rr_primary as P
import stage_stats as st

SER = os.path.join(PROJ, "result", "dataset2_eval", "series")
OUT = os.path.join(PROJ, "result", "rr_final_exploratory")


def main():
    os.makedirs(OUT, exist_ok=True)
    man = list(csv.DictReader(open(os.path.join(HERE, "dataset_manifest.csv"), encoding="utf-8")))
    expl = [m for m in man if m["set"] == "exploratory"]
    old = {r["id"]: r for r in csv.DictReader(open(os.path.join(PROJ, "result", "dataset2_eval", "per_clip.csv")))}
    rows = []
    for m in expl:
        sid = m["clip_id"].replace("_paced", "_pacer")
        A = np.load(os.path.join(SER, sid + ".npz"))
        sig, fs, info = P.clean_uniform_signal(A["ts"], A["nose"], A["maxdiff"][1:])
        R = P.spectral_peak_rr(sig, fs)
        op = old[sid]["rr_peak"]
        rows.append(dict(clip_id=m["clip_id"], subject_id=m["subject_id"], condition=m["condition"],
                         dial_setting=m["dial_setting"], label_bpm=float(m["label_bpm"]) if m["label_bpm"] else None,
                         sheet_hand_count=float(m["hand_count"]), est=R["rr_bpm"], reason=R["reason"],
                         at_band_edge=R["at_band_edge"], peak_fraction=R["peak_fraction"], n_segments=R["n_segments"],
                         usable_s=info["usable_s"], fs=fs, old_peak_count=float(op) if op not in ("", "None") else None,
                         flags=m["flags"]))
    for r in rows:
        r["dial"] = float(r["dial_setting"]) if r["dial_setting"] else None
    paced = [r for r in rows if r["condition"] == "paced"]; normal = [r for r in rows if r["condition"] == "normal"]
    res = {"_label": "EXPLORATORY -- 50 clips already analysed; not a validation result", "params": P.PARAMS,
           "n_no_reading": {r["clip_id"]: r["reason"] for r in rows if r["est"] is None}}

    def block(sub, lab_key, est_key="est"):
        s = [r for r in sub if r[est_key] is not None and r[lab_key] is not None]
        b = st.err_metrics([r[est_key] for r in s], [r[lab_key] for r in s])
        b.update(st.subject_perm_spearman([(r["subject_id"], r["condition"], r[est_key], r[lab_key]) for r in s]))
        b["octave_errors"] = sum(P.is_octave_error(r[est_key], r[lab_key]) for r in s)
        b["n_no_reading"] = sum(1 for r in sub if r[est_key] is None)
        return b

    # ground truth per manifest (v2): normal = hand count; paced = pacer rate by design (= dial)
    res["normal_vs_handcount"] = block(normal, "label_bpm")
    res["paced_vs_pacer_label"] = block(paced, "label_bpm")
    res["paced_vs_pacer_label"].update(st.pacer_hits(paced, "est", "label_bpm"))
    res["paced_vs_SHEET_HANDCOUNT_crosscheck"] = block(paced, "sheet_hand_count")
    for g in st.PACER_GROUPS:
        e = [r["est"] for r in paced if r["dial"] == g and r["est"] is not None]
        res[f"paced_dial_{g}_median_est"] = float(np.median(e)) if e else None
        res[f"paced_dial_{g}_n"] = len(e)
    # same metrics for the old peak counter, for reference
    res["OLD_peak_count_normal"] = block(normal, "label_bpm", "old_peak_count")
    res["OLD_peak_count_paced_vs_pacer_label"] = block(paced, "label_bpm", "old_peak_count")
    res["OLD_peak_count_paced_vs_pacer_label"].update(st.pacer_hits(paced, "old_peak_count", "label_bpm"))
    json.dump(res, open(os.path.join(OUT, "stage2_metrics.json"), "w"), indent=1, default=lambda o: o.item())
    keys = ["clip_id", "condition", "dial_setting", "label_bpm", "sheet_hand_count", "est", "old_peak_count", "reason",
            "at_band_edge", "peak_fraction", "n_segments", "usable_s", "fs", "flags"]
    with open(os.path.join(OUT, "stage2_per_clip.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(keys)
        for r in rows:
            w.writerow([round(r[k], 3) if isinstance(r[k], float) else r[k] for k in keys])
    print(json.dumps(res, indent=1, default=lambda o: o.item()))


if __name__ == "__main__":
    main()
