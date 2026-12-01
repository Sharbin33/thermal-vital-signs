"""
thermal_videos_eval.py -- evaluate RR pipelines on the labelled "Thermal Videos"
set (32 videos, first 32 NOTEBOOK_LABELS; alignment ASSUMED). Settings are
fixed in result/thermal_videos_eval/PREREGISTRATION.md; each pipeline runs
once per video and nothing is tuned against the labels.

Usage: python validation/thermal_videos_eval.py <old_module_dir>
"""
import sys, os, glob, json, csv, re, ast, importlib.util
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # project folder (no user path in the file)
import numpy as np
from scipy.stats import spearmanr, pearsonr
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_DIR = sys.argv[1]
OUT = os.path.join(PROJ, "result", "thermal_videos_eval")
DATA = os.path.join(os.path.dirname(_PROJECT_ROOT), 'final year proj', 'Thermal Videos -20260919T194040Z-1-001', 'Thermal Videos')
sys.path.insert(0, PROJ)
import respiratory_rate as rr_new

# reuse the diagnosis' periodicity metric + surrogate nulls verbatim
_argv = sys.argv; sys.argv = ["x", PROJ, "", ""]
sys.path.insert(0, os.path.join(PROJ, "validation", "flir_rr"))
import diag_analyze as dg
sys.argv = _argv

spec = importlib.util.spec_from_file_location("rr_main", os.path.join(OLD_DIR, "respiratory_rate_main.py"))
rr_old = importlib.util.module_from_spec(spec); spec.loader.exec_module(rr_old)

src = open(os.path.join(PROJ, "rr_model.py"), encoding="utf-8").read()
LABELS = ast.literal_eval(re.search(r"NOTEBOOK_LABELS = (\[.*?\])", src, re.S).group(1))
nk = lambda n: [int(p) if p.isdigit() else p for p in n.replace(".mp4", "").split(".")]
FILES = sorted((os.path.basename(p) for p in glob.glob(os.path.join(DATA, "*.mp4"))), key=nk)


def periodicity(res, fps):
    d = res.get("debug") or {}
    if "filtered_signal" not in d or fps is None:
        return None, None
    fb, per = dg.spectral_metrics(np.array(d["filtered_signal"]), fps)
    return per, fb


def run_all():
    rows = []
    for i, f in enumerate(FILES):
        path = os.path.join(DATA, f)
        row = {"video": f, "label_ASSUMED": LABELS[i]}
        # NEW pipeline (branch)
        r = rr_new.estimate_respiratory_rate(path, debug=True)
        fps = r.get("analysis_fps_resampled")
        per, fb = periodicity(r, fps)
        row.update(new_rr=r.get("respiratory_rate_bpm"), new_conf=r.get("confidence"), new_roi=r.get("roi_method"),
                   new_mp_rate=r.get("mediapipe_detection_rate"), new_mode=r.get("intensity_mode"),
                   new_usable_s=r.get("effective_duration_seconds"), new_n_freeze=len(r.get("freeze_spans") or []),
                   new_fps=fps, new_per=per, new_fft_bpm=fb, new_error=r.get("error"))
        raw = (r.get("debug") or {}).get("raw_signal")
        if raw is not None and fps:
            N = dg.null_test(np.array(raw, float), fps)
            row.update(new_ft_pct=N["ft_per_pct"], new_ft_beats=N["ft_beats"], new_sm_pct=N["sm_per_pct"], new_sm_beats=N["sm_beats"])
        # OLD pipeline (main), variant a: MediaPipe disabled (as it ran before install)
        for tag, mp_on in (("olda", False), ("oldb", True)):
            rr_old.HAS_MEDIAPIPE = mp_on and rr_new.HAS_MEDIAPIPE
            o = rr_old.estimate_respiratory_rate(path, debug=True)
            ofps = o.get("fps")
            oper, _ = periodicity(o, ofps)
            row.update({f"{tag}_rr": o.get("respiratory_rate_bpm"), f"{tag}_conf": o.get("confidence"),
                        f"{tag}_roi": o.get("roi_method"), f"{tag}_per": oper, f"{tag}_error": o.get("error")})
        rows.append(row)
        print(f, LABELS[i], "| new", row["new_rr"], row["new_conf"], "| old-a", row["olda_rr"], "| old-b", row["oldb_rr"], flush=True)
    return rows


def metrics(rows, key, rng):
    pairs = [(r[key], r["label_ASSUMED"]) for r in rows if r[key] is not None]
    n_fail = sum(r[key] is None for r in rows)
    est = np.array([p[0] for p in pairs], float); lab = np.array([p[1] for p in pairs], float)
    err = est - lab
    loo = np.array([np.mean(np.delete(lab, i)) for i in range(len(lab))])
    rho, prho = spearmanr(est, lab); r_, pr = pearsonr(est, lab)
    perm = np.array([spearmanr(est, rng.permutation(lab))[0] for _ in range(2000)])
    return {
        "n_with_rr": len(est), "n_failed": n_fail,
        "MAE": float(np.mean(np.abs(err))), "RMSE": float(np.sqrt(np.mean(err ** 2))), "bias": float(np.mean(err)),
        "baseline_LOO_mean_MAE": float(np.mean(np.abs(lab - loo))),
        "spearman_rho": float(rho), "spearman_p": float(prho), "pearson_r": float(r_), "pearson_p": float(pr),
        "perm_pct_of_real_rho": float(100 * np.mean(perm < rho)),
        "perm_p_two_sided": float(np.mean(np.abs(perm) >= abs(rho))),
        "perm_rho_p2_5_p97_5": [float(x) for x in np.percentile(perm, [2.5, 97.5])],
        "est_mean": float(est.mean()), "est_sd": float(est.std()), "label_mean": float(lab.mean()), "label_sd": float(lab.std()),
    }, est, lab


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = run_all()
    json.dump(rows, open(os.path.join(OUT, "per_video_results.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    with open(os.path.join(OUT, "per_video_results.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    rng = np.random.default_rng(2026)
    M, BA = {}, {}
    for key, name in (("new_rr", "new (branch)"), ("olda_rr", "old main, no MediaPipe"), ("oldb_rr", "old main, MediaPipe")):
        M[name], e, l = metrics(rows, key, rng); BA[name] = (e, l)
    labs = np.array([r["label_ASSUMED"] for r in rows], float)
    M["_baseline_all32_LOO_MAE"] = float(np.mean(np.abs(labs - np.array([np.mean(np.delete(labs, i)) for i in range(32)]))))
    M["_surrogate_new"] = {
        "n_tested": sum("new_ft_beats" in r for r in rows),
        "beats_FT": sum(bool(r.get("new_ft_beats")) for r in rows),
        "beats_smoothed": sum(bool(r.get("new_sm_beats")) for r in rows),
        "median_FT_pct": float(np.median([r["new_ft_pct"] for r in rows if "new_ft_pct" in r])),
    }
    for k in ("new_per", "olda_per", "oldb_per"):
        v = [r[k] for r in rows if r[k] is not None]; M[f"_median_{k}"] = float(np.median(v)) if v else None
    json.dump(M, open(os.path.join(OUT, "metrics.json"), "w"), indent=1)

    fig, ax = plt.subplots(1, 3, figsize=(17, 5), sharey=True)
    for a, (name, (e, l)) in zip(ax, BA.items()):
        mean = (e + l) / 2; diff = e - l; md, sd = diff.mean(), diff.std(ddof=1)
        a.scatter(mean, diff, s=28)
        for y, ls in ((md, "-"), (md + 1.96 * sd, "--"), (md - 1.96 * sd, "--")):
            a.axhline(y, color="k", ls=ls, lw=1)
        a.set_title(f"{name}  (n={len(e)})\nbias {md:+.2f}, LoA {md-1.96*sd:+.1f} to {md+1.96*sd:+.1f} bpm", fontsize=10)
        a.set_xlabel("mean of estimate and label (bpm)")
    ax[0].set_ylabel("estimate − label (bpm)")
    fig.suptitle("Bland–Altman vs hand-counted labels (label alignment ASSUMED: first 32 notebook labels)")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "bland_altman.png"), dpi=110); plt.close(fig)
    print(json.dumps(M, indent=1))


if __name__ == "__main__":
    main()
