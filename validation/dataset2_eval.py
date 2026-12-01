"""
dataset2_eval.py -- evaluate the branch RR pipeline on hand-counted dataset 2
(25 people x {normal, paced}). Settings: result/dataset2_eval/PREREGISTRATION.md.

  python validation/dataset2_eval.py extract   # one decode pass per clip (resumable)
  python validation/dataset2_eval.py analyze   # metrics from saved series (deterministic)
"""
import sys, os, json, zipfile, shutil, csv
import numpy as np

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(PROJ, "result", "dataset2_eval")
SER = os.path.join(OUT, "series")
WORK = os.path.join(os.environ.get("TEMP", OUT), "dataset2_work")
DL = os.path.join(os.path.expanduser("~"), 'Downloads')
sys.path.insert(0, PROJ)
import respiratory_rate as rr
_argv = sys.argv; sys.argv = ["x", PROJ, "", "", ""]
sys.path.insert(0, os.path.join(PROJ, "validation", "flir_rr"))
import diag_analyze as dg
import diag_extract as de
sys.argv = _argv


def load_mapping():
    M = json.load(open(os.path.join(OUT, "mapping_raw.json")))
    order = [s["name"] for s in M["sheet"]]
    people = sorted({v["sheet_name"] for v in M["videos"]}, key=order.index)
    code = {p: f"S{i + 1:02d}" for i, p in enumerate(people)}
    json.dump({c: p for p, c in code.items()}, open(os.path.join(OUT, "subject_key.json"), "w"), indent=1)
    for v in M["videos"]:
        v["code"] = code[v["sheet_name"]]; v["id"] = f'{v["code"]}_{v["cond"]}'
    return M["videos"]


def zip_path(name):
    p = os.path.join(DL, "Handtaken dataset 2", name)
    return p if os.path.exists(p) else os.path.join(DL, name)


def extract():
    os.makedirs(SER, exist_ok=True); os.makedirs(WORK, exist_ok=True)
    for v in load_mapping():
        dst_npz = os.path.join(SER, v["id"] + ".npz")
        if os.path.exists(dst_npz):
            continue
        with zipfile.ZipFile(zip_path(v["zip"])) as zf:
            member = next(n for n in zf.namelist() if n.endswith("/" + v["file"]) or n == v["file"])
            dst = os.path.join(WORK, "clip.mp4")
            with zf.open(member) as s, open(dst, "wb") as d:
                shutil.copyfileobj(s, d, 1 << 22)
        A = de.process(dst)
        os.remove(dst)
        np.savez_compressed(dst_npz, **A)
        print(v["id"], "frames", len(A["ts"]), "dur", round(float(A["ts"][-1] - A["ts"][0]), 1),
              "mp_hit", round(float(A["mp_hit"].mean()), 3), "lut", bool(A["use_lut"]), flush=True)


def clip_metrics(A):
    ts = A["ts"]
    spans, br = rr._find_freeze_spans(ts, A["maxdiff"][1:])
    a, b = rr._longest_clean_segment(ts, br)
    seg = ts[a:b + 1]; fps = 1.0 / float(np.median(np.diff(seg)))
    grid = np.arange(seg[0], seg[-1], 1.0 / fps)
    S = {k: np.interp(grid, seg, dg.ffill(A[k])[a:b + 1]) for k in ("nose", "forehead", "bg")}
    N = dg.null_test(S["nose"], fps)
    F = dg.null_test(S["forehead"], fps)
    nsd = float(np.std(rr._bandpass_filter(S["nose"] - S["nose"].mean(), fps, 0.1, 0.5, 3)))
    bsd = float(np.std(rr._bandpass_filter(S["bg"] - S["bg"].mean(), fps, 0.1, 0.5, 3)))
    return {
        "duration_s": float(ts[-1] - ts[0]), "usable_s": float(seg[-1] - seg[0]), "fps": fps,
        "n_freeze": len(spans), "mp_hit": float(np.mean(A["mp_hit"])), "lut": bool(A["use_lut"]),
        "rr_peak": N["rr"], "rr_fft": N["fft_bpm"], "periodicity": N["per"],
        "ft_pct": N["ft_per_pct"], "ft_beats": N["ft_beats"], "sm_pct": N["sm_per_pct"], "sm_beats": N["sm_beats"],
        "fore_per": F["per"], "fore_fft": F["fft_bpm"], "fore_sm_beats": F["sm_beats"],
        "corr_nose_fore": float(np.corrcoef(dg.bandpass_z(S["forehead"], fps), dg.bandpass_z(S["nose"], fps))[0, 1]),
        "bg_over_nose_sd": bsd / nsd,
    }


def stats(est, lab, rng):
    from scipy.stats import spearmanr, pearsonr
    est = np.asarray(est, float); lab = np.asarray(lab, float); e = est - lab
    loo = np.array([np.mean(np.delete(lab, i)) for i in range(len(lab))])
    out = {"n": int(len(est)), "MAE": float(np.mean(np.abs(e))), "RMSE": float(np.sqrt(np.mean(e ** 2))),
           "bias": float(e.mean()), "baseline_LOO_MAE": float(np.mean(np.abs(lab - loo))),
           "within_2bpm": int(np.sum(np.abs(e) <= 2)), "LoA": [float(e.mean() - 1.96 * e.std(ddof=1)), float(e.mean() + 1.96 * e.std(ddof=1))]}
    if np.std(lab) > 0 and np.std(est) > 0:
        rho, p = spearmanr(est, lab); r, pr = pearsonr(est, lab)
        perm = np.array([spearmanr(est, rng.permutation(lab))[0] for _ in range(2000)])
        out.update(spearman=float(rho), spearman_p=float(p), pearson=float(r), pearson_p=float(pr),
                   perm_p_two_sided=float(np.mean(np.abs(perm) >= abs(rho))))
    return out


def analyze():
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    vids = load_mapping(); rows = []
    for v in vids:
        A = np.load(os.path.join(SER, v["id"] + ".npz"))
        m = clip_metrics(A)
        m.update(id=v["id"], code=v["code"], cond=v["cond"], group=v["group_pacer_bpm"], count=v["label_count"],
                 label_bpm=float(v["label_count"]))   # sheet values are breaths/min (see PREREGISTRATION amendment)
        rows.append(m)
        print(m["id"], f'label {m["label_bpm"]:.1f} peak {m["rr_peak"]} fft {m["rr_fft"]:.1f} per {m["periodicity"]:.2f}', flush=True)
    rng = np.random.default_rng(2026)
    R = {}
    for est_key in ("rr_peak", "rr_fft"):
        for subset, f in (("all", lambda r: True), ("paced", lambda r: r["cond"] == "pacer"), ("normal", lambda r: r["cond"] == "normal")):
            sel = [r for r in rows if f(r) and r[est_key] is not None]
            R[f"{est_key}|{subset}"] = stats([r[est_key] for r in sel], [r["label_bpm"] for r in sel], rng)
            R[f"{est_key}|{subset}"]["n_failed"] = sum(1 for r in rows if f(r) and r[est_key] is None)
        for g in (8, 12, 20):
            sel = [r for r in rows if r["cond"] == "pacer" and r["group"] == g and r[est_key] is not None]
            R[f"{est_key}|paced_group_{g}"] = {"n": len(sel), "mean_est": float(np.mean([r[est_key] for r in sel])) if sel else None,
                                               "sd_est": float(np.std([r[est_key] for r in sel])) if sel else None,
                                               "mean_label": float(np.mean([r["label_bpm"] for r in sel])) if sel else None}
    R["surrogate"] = {"beats_FT": sum(r["ft_beats"] for r in rows), "beats_smoothed": sum(r["sm_beats"] for r in rows), "n": len(rows),
                      "paced_beats_smoothed": sum(r["sm_beats"] for r in rows if r["cond"] == "pacer"),
                      "normal_beats_smoothed": sum(r["sm_beats"] for r in rows if r["cond"] == "normal")}
    R["controls"] = {"nose_per_gt_fore": sum(r["periodicity"] > r["fore_per"] for r in rows),
                     "fore_beats_smoothed": sum(r["fore_sm_beats"] for r in rows),
                     "median_corr_nose_fore": float(np.median([r["corr_nose_fore"] for r in rows])),
                     "median_bg_over_nose_sd": float(np.median([r["bg_over_nose_sd"] for r in rows])),
                     "median_mp_hit": float(np.median([r["mp_hit"] for r in rows])), "all_lut": all(r["lut"] for r in rows),
                     "median_usable_s": float(np.median([r["usable_s"] for r in rows])), "median_fps": float(np.median([r["fps"] for r in rows]))}
    json.dump(R, open(os.path.join(OUT, "metrics.json"), "w"), indent=1, default=lambda o: o.item())
    keys = ["id", "cond", "group", "count", "label_bpm", "rr_peak", "rr_fft", "periodicity", "ft_pct", "sm_pct", "sm_beats",
            "fore_per", "fore_fft", "corr_nose_fore", "bg_over_nose_sd", "mp_hit", "usable_s", "fps", "n_freeze", "duration_s"]
    with open(os.path.join(OUT, "per_clip.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(keys)
        for r in sorted(rows, key=lambda r: r["id"]):
            w.writerow([round(r[k], 3) if isinstance(r[k], float) else r[k] for k in keys])
    # plots: estimate vs label, Bland-Altman
    fig, ax = plt.subplots(2, 2, figsize=(13, 10))
    for j, k in enumerate(("rr_peak", "rr_fft")):
        a0 = ax[0, j]
        for cond, mk in (("pacer", "o"), ("normal", "^")):
            sel = [r for r in rows if r["cond"] == cond and r[k] is not None]
            a0.scatter([r["label_bpm"] for r in sel], [r[k] for r in sel], marker=mk, label=cond, alpha=.8)
        a0.plot([5, 32], [5, 32], "k--", lw=1); a0.set_xlabel("hand-count label (bpm)"); a0.set_ylabel(f"{k} (bpm)")
        s = R[f"{k}|all"]; a0.set_title(f"{k}: MAE {s['MAE']:.2f} (baseline {s['baseline_LOO_MAE']:.2f}), rho {s.get('spearman', float('nan')):.2f}"); a0.legend()
        a1 = ax[1, j]; sel = [r for r in rows if r[k] is not None]
        e = np.array([r[k] for r in sel]); l = np.array([r["label_bpm"] for r in sel]); d = e - l
        a1.scatter((e + l) / 2, d, c=["tab:blue" if r["cond"] == "pacer" else "tab:orange" for r in sel])
        for y, ls in ((d.mean(), "-"), (d.mean() + 1.96 * d.std(ddof=1), "--"), (d.mean() - 1.96 * d.std(ddof=1), "--")):
            a1.axhline(y, color="k", ls=ls, lw=1)
        a1.set_xlabel("mean of estimate and label"); a1.set_ylabel("estimate − label"); a1.set_title(f"Bland–Altman {k} (blue paced, orange normal)")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "estimate_vs_label.png"), dpi=105); plt.close(fig)
    print(json.dumps(R, indent=1, default=lambda o: o.item()))


if __name__ == "__main__":
    {"extract": extract, "analyze": analyze}[sys.argv[1]]()
