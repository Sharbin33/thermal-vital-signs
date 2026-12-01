"""
stage4_confirmatory.py -- Stage 4: the ONE confirmatory run of the frozen primary estimator.

Frozen at git tag rr-final-frozen together with rr_primary.py, the manifest and
PREREGISTRATION_RR_FINAL.md. Run ONCE, only after the success criteria are APPROVED:

  python validation/rr_final/stage4_confirmatory.py --criteria validation/rr_final/criteria.json

* refuses to run if criteria status != "APPROVED" or the manifest hash differs from the preregistered one;
* refuses to run twice (result/rr_final_confirmatory/RUN_LOCK exists);
* decodes each confirmatory clip once (diag_extract.process, same as the exploratory series);
* labels come from the frozen manifest: normal = hand count; paced = pacer rate by design (= dial);
* C3 uses normal clips ONLY; paced clips are reported separately; the old peak counter is not used.

  --dry-run-exploratory OUTDIR : code check only. Runs the SAME analysis on the saved EXPLORATORY
  series (no decoding, no confirmatory file is opened), writes to OUTDIR, no lock, ignores approval.
"""
import os, sys, csv, json, hashlib, argparse, datetime, subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(os.path.expanduser("~"), 'Desktop', 'Hand taken new dataset')
OUT = os.path.join(PROJ, "result", "rr_final_confirmatory")
EXPL_SER = os.path.join(PROJ, "result", "dataset2_eval", "series")
WEAK_FACE = 0.80
sys.path.insert(0, PROJ); sys.path.insert(0, HERE)
import rr_primary as P
import stage_stats as st


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def prereg_manifest_sha():
    return open(os.path.join(HERE, "manifest_sha256.txt")).read().split()[0]


def clip_row(m, A):
    sig, fs, info = P.clean_uniform_signal(A["ts"], A["nose"], A["maxdiff"][1:])
    R = P.spectral_peak_rr(sig, fs)
    lab = float(m["label_bpm"]) if m["label_bpm"] not in ("", None) else None
    src = m["label_source"]
    r = dict(clip_id=m["clip_id"], subject_id=m["subject_id"], condition=m["condition"], dial_setting=m["dial_setting"],
             label_bpm=lab, label_source=src, est=R["rr_bpm"], reason=R["reason"], at_band_edge=R["at_band_edge"],
             peak_fraction=R["peak_fraction"], usable_s=info["usable_s"], n_freeze=info["n_freeze"], fs=fs,
             mp_hit=float(np.mean(A["mp_hit"])), lut=bool(A["use_lut"]), sheet_hand_count=float(m["hand_count"]))
    r["weak_face"] = r["mp_hit"] < WEAK_FACE
    r["octave_error"] = P.is_octave_error(r["est"], lab)
    return r


def block(sub, key="label_bpm"):
    s = [r for r in sub if r["est"] is not None and r[key] is not None]
    b = st.err_metrics([r["est"] for r in s], [r[key] for r in s])
    b.update(st.subject_perm_spearman([(r["subject_id"], r["condition"], r["est"], r[key]) for r in s]))
    b["octave_errors"] = int(sum(P.is_octave_error(r["est"], r[key]) for r in s))
    b["n_with_label"] = sum(1 for r in sub if r[key] is not None)
    b["n_no_reading"] = sum(1 for r in sub if r["est"] is None and r[key] is not None)
    b["n_no_label"] = sum(1 for r in sub if r[key] is None)
    return b


def verdict(C, res):
    out = {}
    nm = res["normal_vs_handcount"]; pc = res["paced_vs_pacer_label"]
    c1 = C["C1_normal_MAE_below_baseline"]
    if nm["n_with_label"] < c1["min_n_with_label"]:
        out["C1"] = "NOT_EVALUABLE"
    elif nm["n"] < c1["min_n_readings"]:
        out["C1"] = "NOT_EVALUABLE"      # fewer than 8 normal clips gave a reading
    else:
        out["C1"] = "PASS" if nm["MAE"] < nm["baseline_LOO_mean_MAE"] else "FAIL"
    c2 = C["C2_paced_within_2bpm"]
    out["C2"] = ("NOT_EVALUABLE" if pc["n"] < c2["n_expected"] else
                 "PASS" if pc["within_2_own"] >= c2["min_count"] else "FAIL")
    c3 = C["C3_normal_subject_perm_p_below"]
    p = nm.get("perm_p_subject_level")
    out["C3"] = ("NOT_EVALUABLE" if p is None or nm.get("n_subjects", 0) < c3["min_subjects"] else
                 "PASS" if (p < c3["alpha"] and nm["spearman"] > 0) else "FAIL")
    vals = [v.split()[0] for v in out.values()]
    if "NOT_EVALUABLE" in vals:
        ne = [k for k, v in out.items() if v == "NOT_EVALUABLE"]
        rest = [v for v in vals if v != "NOT_EVALUABLE"]
        out["overall"] = f"INCOMPLETE ({', '.join(ne)} not evaluable)" + \
            ("; every evaluable criterion FAILED" if rest and all(v == "FAIL" for v in rest) else
             "; every evaluable criterion PASSED" if rest and all(v == "PASS" for v in rest) else "")
    else:
        out["overall"] = "PASS" if all(v == "PASS" for v in vals) else ("FAIL" if all(v == "FAIL" for v in vals) else "MIXED")
    return out


def analyse(rows, C, out_dir, label, commit):
    normal = [r for r in rows if r["condition"] == "normal"]; paced = [r for r in rows if r["condition"] == "paced"]
    res = {"_label": label, "params": P.PARAMS, "method": P.METHOD_NAME, "code_commit": commit}
    res["normal_vs_handcount"] = block(normal)
    res["paced_vs_pacer_label"] = block(paced)
    res["paced_vs_pacer_label"].update(st.pacer_hits(paced, "est", "label_bpm"))
    res["paced_note"] = ("9 of 10 confirmatory paced clips are at 20 bpm: a C2 pass shows agreement near 20 bpm only, "
                         "not that the estimator follows changes in rate")
    res["descriptive_paced_vs_sheet_hand_count"] = block(paced, "sheet_hand_count")
    res["weak_face_clips"] = [r["clip_id"] for r in rows if r["weak_face"]]
    res["no_reading_clips"] = {r["clip_id"]: r["reason"] for r in rows if r["est"] is None}
    res["verdict"] = verdict(C["criteria"], res)
    json.dump(res, open(os.path.join(out_dir, "metrics.json"), "w"), indent=1, default=lambda o: o.item())
    keys = ["clip_id", "subject_id", "condition", "dial_setting", "label_bpm", "label_source", "est", "reason",
            "octave_error", "at_band_edge", "peak_fraction", "mp_hit", "weak_face", "usable_s", "n_freeze", "fs", "lut",
            "sheet_hand_count"]
    with open(os.path.join(out_dir, "per_clip.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(keys)
        for r in rows:
            w.writerow([round(r[k], 3) if isinstance(r[k], float) else r[k] for k in keys])
    plots(rows, out_dir, label.split(" ")[0])
    return res


def plots(rows, out_dir, tag):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    s = [r for r in rows if r["est"] is not None and r["label_bpm"] is not None]
    col = {"normal": "#d9822b", "paced": "#2b6cb0"}
    fig, ax = plt.subplots(figsize=(6, 6))
    for c in ("normal", "paced"):
        q = [r for r in s if r["condition"] == c]
        ax.scatter([r["label_bpm"] for r in q], [r["est"] for r in q], c=col[c], label=c, s=40)
    ax.plot([5, 32], [5, 32], "k--", lw=1); ax.set_xlim(5, 32); ax.set_ylim(5, 32)
    ax.set_xlabel("label (breaths/min)"); ax.set_ylabel("primary estimate (breaths/min)")
    ax.set_title(f"{tag}: estimate vs label"); ax.legend()
    fig.tight_layout(); fig.savefig(os.path.join(out_dir, "estimate_vs_label.png"), dpi=110); plt.close(fig)
    if len(s) > 2:
        e = np.array([r["est"] for r in s]); l = np.array([r["label_bpm"] for r in s]); d = e - l
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.scatter((e + l) / 2, d, c=[col[r["condition"]] for r in s], s=40)
        for y, ls in ((d.mean(), "-"), (d.mean() + 1.96 * d.std(ddof=1), "--"), (d.mean() - 1.96 * d.std(ddof=1), "--")):
            ax.axhline(y, color="k", ls=ls, lw=1)
        ax.set_xlabel("mean of estimate and label"); ax.set_ylabel("estimate - label")
        ax.set_title(f"{tag}: Bland-Altman (blue paced, orange normal)")
        fig.tight_layout(); fig.savefig(os.path.join(out_dir, "bland_altman.png"), dpi=110); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--criteria", required=True)
    ap.add_argument("--dry-run-exploratory", default="")
    a = ap.parse_args()
    C = json.load(open(a.criteria))
    mpath = os.path.join(HERE, "dataset_manifest.csv")
    commit = subprocess.run(["git", "-C", PROJ, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    man = list(csv.DictReader(open(mpath, encoding="utf-8")))

    if a.dry_run_exploratory:                         # code check on EXPLORATORY series only
        od = a.dry_run_exploratory; os.makedirs(od, exist_ok=True)
        rows = [clip_row(m, np.load(os.path.join(EXPL_SER, m["clip_id"].replace("_paced", "_pacer") + ".npz")))
                for m in man if m["set"] == "exploratory"]
        res = analyse(rows, C, od, "DRY-RUN on EXPLORATORY series (code check only, not a result)", commit)
        print(json.dumps(res["verdict"], indent=1)); return

    if C.get("status") != "APPROVED":
        sys.exit("criteria not APPROVED -- refusing to run")
    if sha(mpath) != prereg_manifest_sha():
        sys.exit("manifest hash differs from the preregistered one -- refusing to run")
    os.makedirs(OUT, exist_ok=True)
    lock = os.path.join(OUT, "RUN_LOCK")
    if os.path.exists(lock):
        sys.exit("confirmatory run already done (RUN_LOCK) -- refusing to re-run")
    _argv = sys.argv; sys.argv = ["x", PROJ, "", "", ""]
    sys.path.insert(0, os.path.join(PROJ, "validation", "flir_rr"))
    import diag_extract as de
    sys.argv = _argv
    open(lock, "w").write(json.dumps({"started": datetime.datetime.now().isoformat(), "code_commit": commit,
                                       "criteria_sha256": sha(a.criteria)}))
    ser = os.path.join(OUT, "series"); os.makedirs(ser, exist_ok=True)
    rows = []
    for m in [m for m in man if m["set"] == "confirmatory"]:
        path = os.path.join(DATA, m["file_path"])
        if sha(path) != m["file_sha256"]:
            sys.exit(f'{m["clip_id"]}: file hash differs from manifest -- stopping')
        A = de.process(path)
        np.savez_compressed(os.path.join(ser, m["clip_id"] + ".npz"), **A)
        r = clip_row(m, A); rows.append(r)
        print(r["clip_id"], "label", r["label_bpm"], "est", r["est"], "mp_hit", round(r["mp_hit"], 3), flush=True)
    res = analyse(rows, C, OUT, "CONFIRMATORY -- single run of the frozen estimator", commit)
    print(json.dumps(res, indent=1, default=lambda o: o.item()))


if __name__ == "__main__":
    main()
