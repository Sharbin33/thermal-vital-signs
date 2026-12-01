"""
confirmatory_peak_counter_descriptive.py -- SECONDARY, DESCRIPTIVE ONLY.

The old peak counter (same as respiratory_rate.py: z-score, 0.1-0.5 Hz band-pass, find_peaks with
distance 1 s and prominence 0.3 SD, RR = (N-1)/span) applied to the confirmatory series that the
single Stage-4 run saved (result/rr_final_confirmatory/series). Nothing is decoded again, the
primary estimator is not re-run, and this cannot change the preregistered verdict.
"""
import os, sys, csv, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(PROJ, "result", "rr_final_confirmatory")
sys.path.insert(0, PROJ); sys.path.insert(0, HERE)
import rr_primary as P
import stage_stats as st
_argv = sys.argv; sys.argv = ["x", PROJ, "", "", ""]
sys.path.insert(0, os.path.join(PROJ, "validation", "flir_rr"))
import diag_analyze as dg
sys.argv = _argv


def main():
    rows = [r for r in csv.DictReader(open(os.path.join(OUT, "per_clip.csv")))]
    out = []
    for r in rows:
        A = np.load(os.path.join(OUT, "series", r["clip_id"] + ".npz"))
        sig, fs, _ = P.clean_uniform_signal(A["ts"], A["nose"], A["maxdiff"][1:])
        pc, _ = dg.peak_rr(sig, fs)
        out.append(dict(clip_id=r["clip_id"], subject_id=r["subject_id"], condition=r["condition"],
                        dial_setting=r["dial_setting"], label_bpm=float(r["label_bpm"]),
                        primary_est=float(r["est"]) if r["est"] else None,
                        peak_counter=round(pc, 2) if pc is not None else None))
    res = {"_label": "SECONDARY peak counter, DESCRIPTIVE ONLY -- not part of the preregistered verdict"}
    for cond in ("normal", "paced"):
        s = [o for o in out if o["condition"] == cond]
        g = [o for o in s if o["peak_counter"] is not None]
        b = st.err_metrics([o["peak_counter"] for o in g], [o["label_bpm"] for o in g])
        b.update(st.subject_perm_spearman([(o["subject_id"], cond, o["peak_counter"], o["label_bpm"]) for o in g]))
        b["octave_errors"] = int(sum(P.is_octave_error(o["peak_counter"], o["label_bpm"]) for o in g))
        b["n_no_reading"] = len(s) - len(g)
        if cond == "paced":
            b.update(st.pacer_hits(s, "peak_counter", "label_bpm"))
        res[cond] = b
    json.dump(res, open(os.path.join(OUT, "peak_counter_descriptive.json"), "w"), indent=1, default=lambda o: o.item())
    with open(os.path.join(OUT, "peak_counter_descriptive.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, list(out[0].keys())); w.writeheader(); w.writerows(out)
    print(json.dumps(res, indent=1, default=lambda o: o.item()))
    for o in out:
        print(o["clip_id"], o["label_bpm"], o["primary_est"], o["peak_counter"])


if __name__ == "__main__":
    main()
