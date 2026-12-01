"""
diagnose.py -- Stage 1 of RR v2: WHY is the v1 estimator wrong at >= 20 bpm?

Diagnosis only: no candidate estimator is run. Uses the saved per-clip series of all 70
development clips (one decode pass each, made earlier). The v1 estimator is imported unchanged.

  python validation/rr_v2/diagnose.py
Outputs: result/rr_v2_diag/ (figures, per_clip_diag.csv, summary.json)
"""
import os, sys, csv, json
import numpy as np
from scipy.signal import welch, butter, filtfilt, sosfreqz, butter as _b

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(PROJ, "result", "rr_v2_diag")
sys.path.insert(0, PROJ)
import rr_primary as P
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

SER = {"exploratory": os.path.join(PROJ, "result", "dataset2_eval", "series"),
       "confirmatory": os.path.join(PROJ, "result", "rr_final_confirmatory", "series")}
LF = (0.10, 0.20)            # "slow" part of the band (6-12 bpm)
HALF = 0.02                  # +-0.02 Hz (+-1.2 bpm) window around a frequency


def load(m):
    name = m["clip_id"].replace("_paced", "_pacer") if m["set"] == "exploratory" else m["clip_id"]
    return np.load(os.path.join(SER[m["set"]], name + ".npz"))


def resample(A, key, ts=None):
    """Same freeze handling + uniform grid as v1 for any per-frame series."""
    return P.clean_uniform_signal(A["ts"], A[key].astype(float), A["maxdiff"][1:])


def v1_psd(x, fs, prefilter=True):
    y = (x - x.mean()) / (x.std() or 1)
    if prefilter:
        y = P._bandpass(y, fs)
    nper = min(len(y), int(round(P.WELCH_SEGMENT_S * fs)))
    return welch(y, fs=fs, window="hann", nperseg=nper, noverlap=int(nper * 0.5),
                 nfft=max(P.WELCH_NFFT, nper), detrend="constant")


def raw_psd(x, fs):
    """No band-pass: linear detrend only, to see what sits below 0.1 Hz and above 0.5 Hz."""
    y = (x - x.mean()) / (x.std() or 1)
    nper = min(len(y), int(round(P.WELCH_SEGMENT_S * fs)))
    return welch(y, fs=fs, window="hann", nperseg=nper, noverlap=int(nper * 0.5),
                 nfft=max(P.WELCH_NFFT, nper), detrend="linear")


def near(f, p, f0, half=HALF):
    s = np.abs(f - f0) <= half
    return float(p[s].max()) if s.any() else 0.0


def local_peaks(f, p, lo=0.1, hi=0.5):
    b = (f >= lo) & (f <= hi); fb, pb = f[b], p[b]
    k = np.where((pb[1:-1] > pb[:-2]) & (pb[1:-1] >= pb[2:]))[0] + 1
    return fb[k], pb[k]


def narrow_sd(x, fs, f0, half=0.03):
    lo, hi = max(0.05, f0 - half), min(0.95 * fs / 2, f0 + half)
    b, a = butter(2, [lo / (fs / 2), hi / (fs / 2)], btype="band")
    return float(np.std(filtfilt(b, a, x - x.mean())))


def main():
    os.makedirs(OUT, exist_ok=True)
    man = list(csv.DictReader(open(os.path.join(PROJ, "validation", "rr_final", "dataset_manifest.csv"), encoding="utf-8")))
    rows, spectra = [], {}
    for m in man:
        A = load(m); lab = float(m["label_bpm"]); fL = lab / 60
        x, fs, info = resample(A, "nose")
        est = P.spectral_peak_rr(x, fs)["rr_bpm"]; fE = est / 60
        f, p = v1_psd(x, fs); fr, pr = raw_psd(x, fs)
        band = (f >= 0.1) & (f <= 0.5); pmax = p[band].max()
        pk_f, pk_p = local_peaks(f, p)
        order = np.argsort(-pk_p)
        lab_pk = [i for i in order if abs(pk_f[i] - fL) <= 0.025]
        rank = (list(order).index(lab_pk[0]) + 1) if lab_pk else None
        # other ROIs / position, same clean segment
        S = {k: resample(A, k)[0] for k in ("forehead", "bg", "cy", "cx", "p99", "p1")}
        fb_, pb_ = v1_psd(S["bg"], fs); ff_, pf_ = v1_psd(S["forehead"], fs)
        fy_, py_ = v1_psd(S["cy"], fs) if np.std(S["cy"]) > 0 else (f, np.zeros_like(p))
        pkbg = fb_[(fb_ >= .1) & (fb_ <= .5)][np.argmax(pb_[(fb_ >= .1) & (fb_ <= .5)])]
        pkcy = fy_[(fy_ >= .1) & (fy_ <= .5)][np.argmax(py_[(fy_ >= .1) & (fy_ <= .5)])] if py_.any() else np.nan
        pkfo = ff_[(ff_ >= .1) & (ff_ <= .5)][np.argmax(pf_[(ff_ >= .1) & (ff_ <= .5)])]
        bp = lambda z: P._bandpass((z - z.mean()) / (z.std() or 1), fs)
        lfmask = (f >= LF[0]) & (f < LF[1])
        r = dict(clip_id=m["clip_id"], subject_id=m["subject_id"], set=m["set"], condition=m["condition"], label=lab,
                 v1=est, err=est - lab, fps=fs, usable_s=info["usable_s"], n_freeze=info["n_freeze"],
                 mp_hit=float(np.mean(A["mp_hit"])),
                 ratio_label_to_max=near(f, p, fL) / pmax,
                 label_peak_rank=rank, n_local_peaks=len(pk_f),
                 lf_share=float(p[lfmask].sum() / p[band].sum()),
                 label_share=float(p[np.abs(f - fL) <= 0.03].sum() / p[band].sum()),
                 below_band_share_raw=float(pr[(fr > 0.01) & (fr < 0.1)].sum() / pr[(fr > 0.01) & (fr <= 0.5)].sum()),
                 amp_at_label=narrow_sd(x, fs, fL), amp_at_v1=narrow_sd(x, fs, fE),
                 amp_band=float(np.std(P._bandpass(x - x.mean(), fs))),
                 p_half_label=near(f, p, fL / 2) / pmax if fL / 2 >= 0.1 else None,
                 p_double_label=near(fr, pr, 2 * fL) / max(near(fr, pr, fL), 1e-12) if 2 * fL < fs / 2 else None,
                 bg_peak_matches_v1=bool(abs(pkbg - fE) <= HALF), fore_peak_matches_v1=bool(abs(pkfo - fE) <= HALF),
                 cy_peak_matches_v1=bool(abs(pkcy - fE) <= HALF) if np.isfinite(pkcy) else None,
                 corr_nose_cy=float(np.corrcoef(bp(x), bp(S["cy"]))[0, 1]) if np.std(S["cy"]) > 0 else None,
                 corr_nose_bg=float(np.corrcoef(bp(x), bp(S["bg"]))[0, 1]),
                 corr_nose_p99=float(np.corrcoef(bp(x), bp(S["p99"]))[0, 1]) if np.std(S["p99"]) > 0 else None,
                 cy_motion_px=float(np.std(bp(S["cy"]) * (S["cy"].std() or 0))),
                 roi_h_frac=float(np.median(A["hh"]) * 2 / float(A["H"])), roi_cy_frac=float(np.median(A["cy"]) / float(A["H"])))
        r["ok"] = abs(r["err"]) <= 2
        r["band"] = "<12" if lab < 12 else ("12-19" if lab < 20 else ">=20")
        rows.append(r); spectra[m["clip_id"]] = (f, p, fr, pr, fb_, pb_, ff_, pf_)
        print(r["clip_id"], lab, est, "rank", rank, "ratio", round(r["ratio_label_to_max"], 2), "lf", round(r["lf_share"], 2), flush=True)

    keys = list(rows[0].keys())
    with open(os.path.join(OUT, "per_clip_diag.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, keys); w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})

    # ---------------- summaries by band
    summ = {}
    for bnd in ("<12", "12-19", ">=20"):
        q = [r for r in rows if r["band"] == bnd]; bad = [r for r in q if not r["ok"]]
        med = lambda k, s: float(np.median([r[k] for r in s if r[k] is not None])) if [r for r in s if r[k] is not None] else None
        summ[bnd] = {
            "n": len(q), "n_ok": sum(r["ok"] for r in q), "n_under_read": sum(r["err"] < -2 for r in q), "n_over_read": sum(r["err"] > 2 for r in q),
            "fails_label_peak_present_rank2or3": sum(1 for r in bad if r["label_peak_rank"] in (2, 3)),
            "fails_label_peak_absent_or_rank>3": sum(1 for r in bad if r["label_peak_rank"] is None or r["label_peak_rank"] > 3),
            "median_ratio_label_to_max_fails": med("ratio_label_to_max", bad),
            "median_lf_share_all": med("lf_share", q), "median_lf_share_fails": med("lf_share", bad),
            "median_label_share_all": med("label_share", q),
            "median_amp_at_label": med("amp_at_label", q), "median_amp_band": med("amp_band", q),
            "fails_v1_peak_also_bg_peak": sum(r["bg_peak_matches_v1"] for r in bad),
            "fails_v1_peak_also_forehead_peak": sum(r["fore_peak_matches_v1"] for r in bad),
            "fails_v1_peak_also_cy_motion_peak": sum(bool(r["cy_peak_matches_v1"]) for r in bad),
            "fails_est_near_half_label": sum(abs(r["v1"] - r["label"] / 2) <= 2 for r in bad),
            "median_fps": med("fps", q), "median_usable_s": med("usable_s", q),
        }
    # frame-rate / freeze effects on error (all clips)
    from scipy.stats import spearmanr
    ae = np.abs([r["err"] for r in rows])
    summ["error_vs_fps_spearman"] = float(spearmanr([r["fps"] for r in rows], ae)[0])
    summ["error_vs_usable_s_spearman"] = float(spearmanr([r["usable_s"] for r in rows], ae)[0])
    summ["error_vs_n_freeze_spearman"] = float(spearmanr([r["n_freeze"] for r in rows], ae)[0])
    summ["amp_at_label_vs_label_spearman"] = float(spearmanr([r["label"] for r in rows], [r["amp_at_label"] for r in rows])[0])
    summ["lf_share_vs_label_spearman"] = float(spearmanr([r["label"] for r in rows], [r["lf_share"] for r in rows])[0])
    summ["fps_range"] = [float(min(r["fps"] for r in rows)), float(max(r["fps"] for r in rows))]
    summ["note_no_24bpm_paced"] = "There are no 24 bpm paced clips (groups are 8/12/20); >=20 band = 10 paced at 20 + normal clips labelled 20-29."
    summ["filter_window"] = filter_window_check()
    json.dump(summ, open(os.path.join(OUT, "summary.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    figures(rows, spectra)
    print(json.dumps(summ, indent=1, default=str))


def filter_window_check():
    """Effect of the v1 band-pass and the 30 s Welch window on a 0.333 Hz (20 bpm) peak at 8.7 fps."""
    fs = 8.7; out = {}
    b, a = butter(P.FILTER_ORDER, [0.1 / (fs / 2), 0.5 / (fs / 2)], btype="band")
    from scipy.signal import freqz
    for f0 in (0.1333, 0.2, 0.3333, 0.4, 0.4667):
        w, h = freqz(b, a, worN=[2 * np.pi * f0 / fs])
        out[f"filtfilt_gain_at_{f0 * 60:.0f}bpm"] = float(abs(h[0]) ** 2)
    # synthetic: 20 bpm sine (amp 1) + 10 bpm sine of amplitude A: which wins?
    t = np.arange(0, 58, 1 / fs); res = {}
    for A in (0.5, 0.8, 1.0, 1.2):
        x = np.sin(2 * np.pi * (20 / 60) * t) + A * np.sin(2 * np.pi * (10 / 60) * t + 1.0)
        res[f"amp10_{A}"] = P.spectral_peak_rr(x, fs)["rr_bpm"]
    out["sine20_plus_sine10_amplitude_A_estimate"] = res
    # synthetic: 20 bpm sine + random-walk drift of increasing size
    rng = np.random.default_rng(1); res = {}
    for d in (0.0, 0.05, 0.1, 0.2):
        x = np.sin(2 * np.pi * (20 / 60) * t) + d * np.cumsum(rng.normal(0, 1, len(t)))
        res[f"drift_{d}"] = P.spectral_peak_rr(x, fs)["rr_bpm"]
    out["sine20_plus_randomwalk_estimate"] = res
    # edge transient: how much in-band power comes from the first/last 3 s after filtfilt of a step-like drift
    x = np.sin(2 * np.pi * (20 / 60) * t) + np.linspace(0, 3, len(t))
    y = P._bandpass((x - x.mean()) / x.std(), fs); e = int(3 * fs)
    out["edge_power_share_first_last_3s_ramp"] = float((y[:e] ** 2).sum() + (y[-e:] ** 2).sum()) / float((y ** 2).sum())
    out["welch_bin_width_hz_30s_hann"] = round(2 / 30.0, 4)
    return out


def figures(rows, spectra):
    def stack(sel, idx):
        F = None; Ps = []
        for r in sel:
            f, p = spectra[r["clip_id"]][idx], spectra[r["clip_id"]][idx + 1]
            g = np.linspace(0.02, 0.6, 400); Ps.append(np.interp(g, f, p) / np.interp(g, f, p)[(g >= .1) & (g <= .5)].max()); F = g
        return F, np.array(Ps)
    groups = [("paced 8", lambda r: r["condition"] == "paced" and r["label"] == 8),
              ("paced 12", lambda r: r["condition"] == "paced" and r["label"] == 12),
              ("paced 20", lambda r: r["condition"] == "paced" and r["label"] == 20),
              ("normal 12-19", lambda r: r["condition"] == "normal" and 12 <= r["label"] < 20),
              ("normal >=20", lambda r: r["condition"] == "normal" and r["label"] >= 20)]
    fig, ax = plt.subplots(2, 1, figsize=(10, 8))
    for name, fn in groups:
        sel = [r for r in rows if fn(r)]
        for j, idx in enumerate((0, 2)):
            F, Ps = stack(sel, idx)
            ax[j].plot(F * 60, np.median(Ps, 0), label=f"{name} (n={len(sel)})")
    for j, t in enumerate(("v1 spectrum (band-passed, Welch 30 s), median per group, normalised",
                           "raw spectrum (no band-pass, linear detrend), median per group")):
        ax[j].set_title(t); ax[j].axvspan(6, 12, color="grey", alpha=.12); ax[j].set_xlabel("breaths/min"); ax[j].legend(fontsize=8)
        for v in (8, 12, 20): ax[j].axvline(v, color="k", ls=":", lw=.8)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "F1_group_spectra.png"), dpi=105); plt.close(fig)

    hi = sorted([r for r in rows if r["label"] >= 20], key=lambda r: (r["condition"], r["clip_id"]))
    n = len(hi); cols = 4; rws = int(np.ceil(n / cols))
    fig, ax = plt.subplots(rws, cols, figsize=(16, 2.6 * rws), squeeze=False)
    for i, r in enumerate(hi):
        f, p, fr, pr, fb, pb, ff, pf = spectra[r["clip_id"]]; a = ax[i // cols][i % cols]
        m = (f >= 0.05) & (f <= 0.6)
        a.plot(f[m] * 60, p[m] / p[(f >= .1) & (f <= .5)].max(), label="nostril")
        a.plot(ff[m] * 60, pf[m] / pf[(ff >= .1) & (ff <= .5)].max(), lw=.8, label="forehead")
        a.plot(fb[m] * 60, pb[m] / pb[(fb >= .1) & (fb <= .5)].max(), lw=.8, alpha=.7, label="background")
        a.axvline(r["label"], color="g", lw=1.5); a.axvline(r["v1"], color="r", ls="--", lw=1)
        a.set_title(f'{r["clip_id"]} label {r["label"]:g} v1 {r["v1"]:.1f}', fontsize=8); a.tick_params(labelsize=7)
    ax[0][0].legend(fontsize=6)
    for j in range(n, rws * cols): ax[j // cols][j % cols].axis("off")
    fig.suptitle("Clips labelled >= 20: green = label, red dashed = v1 estimate", fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "F2_spectra_label_ge20.png"), dpi=100); plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(16, 4.5))
    c = ["tab:green" if r["ok"] else "tab:red" for r in rows]
    ax[0].scatter([r["label"] for r in rows], [r["ratio_label_to_max"] for r in rows], c=c); ax[0].set_yscale("log")
    ax[0].set_xlabel("label"); ax[0].set_title("PSD at label / largest in-band PSD (1 = v1 picks label)")
    ax[1].scatter([r["label"] for r in rows], [r["lf_share"] for r in rows], c=c); ax[1].set_xlabel("label")
    ax[1].set_title("share of in-band power in 6-12 bpm")
    ax[2].scatter([r["label"] for r in rows], [r["amp_at_label"] for r in rows], c=c); ax[2].set_xlabel("label")
    ax[2].set_title("signal amplitude at label rate (narrow-band SD, intensity units)")
    fig.suptitle("green = v1 within 2 bpm, red = v1 wrong"); fig.tight_layout(); fig.savefig(os.path.join(OUT, "F3_ratio_lf_amplitude.png"), dpi=105); plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(15, 4))
    for a, k in zip(ax, ("fps", "usable_s", "n_freeze")):
        a.scatter([r[k] for r in rows], np.abs([r["err"] for r in rows]), c=c); a.set_xlabel(k); a.set_ylabel("|v1 error|")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "F4_error_vs_fps_freeze.png"), dpi=105); plt.close(fig)


if __name__ == "__main__":
    main()
