"""
diag_analyze.py -- offline RR diagnosis experiments on the per-clip series from
diag_extract.py. No pipeline changes: every metric goes through the same
z-score -> 0.1-0.5 Hz Butterworth -> find_peaks RR path and the same
periodicity metric used for the v2 noise-floor gate (copied verbatim from
finalize.py so the numbers are comparable).

Pre-declared choices (fixed before looking at results):
  * Primary control ROI = forehead (landmark 151), same box size as the nostril
    ROI; cheek (landmark 117) is secondary because it can overlap the wide
    nostril box.
  * Surrogates per clip per signal: 200 FT phase-randomised (as requested) and
    200 smoothed-spectrum (narrow peaks removed by a +-0.1 Hz running median of
    the periodogram; keeps drift / spectral shape, destroys narrow rhythms).
  * "Beats own null" = real periodicity > 95th percentile of that null.
  * "Nostril clearly above control" = nostril beats its smoothed null AND the
    forehead control does not.
  * Positive control: a 15 bpm sinusoid with RMS equal to the clip's in-band
    (0.1-0.5 Hz) RMS, added to the clip's raw nostril signal.

Usage: python diag_analyze.py <project_dir> <diag_dir> <v2_dir>
"""
import sys, os, json, csv
import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import median_filter
from scipy.stats import spearmanr
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJ, DIAG, V2 = sys.argv[1:4]
sys.path.insert(0, PROJ)
import respiratory_rate as rr

LOW, HIGH = 0.1, 0.5
N_SURR = 200
RNG = np.random.default_rng(12345)
ROI_MP = {
    "112443": "ON", "030212": "ON", "030512": "OFF", "030810": "ON", "031006": "OFF", "031046": "OFF",
    "031350": "ON", "031632": "ON", "031853": "PARTIAL", "032135": "OFF", "032400": "ON", "032628": "ON",
    "032914": "ON", "033127": "ON", "033343": "ON", "033609": "ON", "033847": "ON", "034158": "ON",
    "034415": "ON", "034623": "ON", "034845": "ON", "035055": "ON", "035305": "ON", "035505": "PARTIAL",
}


# ---- identical to finalize.py ------------------------------------------------
def spectral_metrics(filtered, fps):
    x = np.asarray(filtered, float)
    n = len(x)
    nfft = max(4096, 1 << int(np.ceil(np.log2(n))))
    p = np.abs(np.fft.rfft(x * np.hanning(n), nfft)) ** 2
    f = np.fft.rfftfreq(nfft, 1.0 / fps)
    band = (f >= LOW) & (f <= HIGH)
    fb, pb = f[band], p[band]
    k = int(np.argmax(pb))
    near = np.abs(fb - fb[k]) <= 0.02
    return float(fb[k] * 60), float(pb[near].sum() / pb.sum())


def peak_rr(sig, fps):
    z = (sig - sig.mean()) / sig.std()
    filt = rr._bandpass_filter(z, fps, low_hz=LOW, high_hz=HIGH, order=3)
    prom = 0.3 * np.std(filt) if np.std(filt) > 0 else 0.1
    pk, _ = find_peaks(filt, distance=max(int(fps * 1.0), 1), prominence=max(prom, 0.05))
    if len(pk) < 3:
        return None, filt
    span = (pk[-1] - pk[0]) / fps
    return ((len(pk) - 1) / span * 60.0 if span > 0 else None), filt
# -----------------------------------------------------------------------------


def run(sig, fps):
    r, filt = peak_rr(sig, fps)
    fb, per = spectral_metrics(filt, fps)
    return r, fb, per


def ft_surrogate(x):
    m = x.mean(); X = np.fft.rfft(x - m); n = len(x)
    ph = RNG.uniform(0, 2 * np.pi, len(X)); ph[0] = 0
    if n % 2 == 0:
        ph[-1] = 0
    return np.fft.irfft(np.abs(X) * np.exp(1j * ph), n) + m


def smooth_amp(x, fps):
    """sqrt of the periodogram after a +-0.1 Hz running median (removes narrow peaks)."""
    n = len(x); X = np.fft.rfft(x - x.mean())
    df = fps / n; w = max(3, int(round(0.2 / df)) | 1)
    P = np.abs(X) ** 2
    Ps = np.exp(median_filter(np.log(P[1:] + 1e-12), size=w, mode="nearest"))
    return np.r_[0.0, np.sqrt(Ps)]


def smooth_surrogate(x, amp):
    n = len(x)
    Z = (RNG.standard_normal(len(amp)) + 1j * RNG.standard_normal(len(amp))) / np.sqrt(2)
    Z[0] = 0
    if n % 2 == 0:
        Z[-1] = Z[-1].real * np.sqrt(2)
    return np.fft.irfft(amp * Z, n) + x.mean()


def null_test(x, fps):
    """Real metrics + percentile of real inside FT and smoothed-spectrum nulls."""
    r0, f0, p0 = run(x, fps)
    out = {"rr": r0, "fft_bpm": f0, "per": p0}
    amp = smooth_amp(x, fps)
    for tag, gen in (("ft", lambda: ft_surrogate(x)), ("sm", lambda: smooth_surrogate(x, amp))):
        rs, ps = [], []
        for _ in range(N_SURR):
            r, _, p = run(gen(), fps)
            ps.append(p)
            if r is not None:
                rs.append(r)
        ps = np.array(ps); rs = np.array(rs)
        out[f"{tag}_per_p95"] = float(np.percentile(ps, 95))
        out[f"{tag}_per_pct"] = float(100 * np.mean(ps < p0))
        out[f"{tag}_rr_pct"] = float(100 * np.mean(rs < r0)) if (r0 is not None and len(rs)) else None
        out[f"{tag}_beats"] = bool(p0 > out[f"{tag}_per_p95"])
    return out


def ffill(a):
    a = np.array(a, float)
    if np.all(np.isnan(a)):
        return a
    idx = np.where(np.isfinite(a), np.arange(len(a)), 0)
    np.maximum.accumulate(idx, out=idx)
    a = a[idx]
    first = np.argmax(np.isfinite(a)); a[:first] = a[first]
    return a


def zs(x):
    return (x - x.mean()) / x.std()


def bandpass_z(x, fps):
    return rr._bandpass_filter(zs(x), fps, LOW, HIGH, 3)


def main():
    files = sorted(f for f in os.listdir(DIAG) if f.endswith(".npz"))
    v2 = json.load(open(os.path.join(V2, "rr_results_v2.json")))
    rows, spectra = [], {}
    for fn in files:
        name = fn[:-4] + ".mp4"; key = fn[14:20]
        A = np.load(os.path.join(DIAG, fn))
        ts = A["ts"]
        spans, br = rr._find_freeze_spans(ts, A["maxdiff"][1:])
        a, b = rr._longest_clean_segment(ts, br)
        seg = ts[a:b + 1]; fps = 1.0 / float(np.median(np.diff(seg)))
        grid = np.arange(seg[0], seg[-1], 1.0 / fps)
        R = {k: np.interp(grid, seg, ffill(A[k])[a:b + 1]) for k in
             ("nose", "forehead", "cheek", "whole", "bg", "p1", "p99", "cx", "cy", "hw")}
        nose = R["nose"]
        # sanity: must reproduce the v2 gate's RR for the nostril signal
        r_chk, _, _ = run(nose, fps)
        v2rr = v2[name]["respiratory_rate_bpm"]

        res = {"clip": name, "roi_class": ROI_MP.get(key, "?"), "fps": round(fps, 3),
               "usable_s": round(float(seg[-1] - seg[0]), 1), "rr_v2": v2rr,
               "rr_reproduced": None if r_chk is None else round(r_chk, 1)}
        N = null_test(nose, fps)
        res.update({f"nose_{k}": v for k, v in N.items()})
        F = null_test(R["forehead"], fps)
        res.update({f"fore_{k}": v for k, v in F.items()})
        C = null_test(R["cheek"], fps)
        res.update({f"cheek_{k}": v for k, v in C.items()})
        D = null_test(zs(nose) - zs(R["forehead"]), fps)
        res.update({f"diff_{k}": v for k, v in D.items()})
        # positive control: inject 15 bpm sine with RMS = in-band RMS of the raw nostril signal
        inband_rms = float(np.std(rr._bandpass_filter(nose - nose.mean(), fps, LOW, HIGH, 3)))
        t = np.arange(len(nose)) / fps
        P = null_test(nose + np.sqrt(2) * inband_rms * np.sin(2 * np.pi * 0.25 * t + RNG.uniform(0, 6.28)), fps)
        res.update({f"pos_{k}": v for k, v in P.items()})
        # auto-ranging / global signals
        bn = bandpass_z(nose, fps)
        for g in ("whole", "bg", "p99", "p1"):
            sig = R[g]
            if np.std(sig) < 1e-9:
                res[f"{g}_corr_nose"] = None; res[f"{g}_inband_frac"] = 0.0; continue
            bg_ = bandpass_z(sig, fps)
            res[f"{g}_corr_nose"] = round(float(np.corrcoef(bg_, bn)[0, 1]), 3)
            P_ = np.abs(np.fft.rfft(sig - sig.mean())) ** 2; f_ = np.fft.rfftfreq(len(sig), 1 / fps)
            res[f"{g}_inband_frac"] = round(float(P_[(f_ >= LOW) & (f_ <= HIGH)].sum() / P_[1:].sum()), 3)
        res["whole_per"] = round(run(R["whole"], fps)[2], 3)
        res["bg_sd_lut"] = round(float(np.std(R["bg"])), 2)
        res["bg_inband_sd_lut"] = round(float(np.std(rr._bandpass_filter(R["bg"] - R["bg"].mean(), fps, LOW, HIGH, 3))), 3)
        res["nose_inband_sd_lut"] = round(inband_rms, 3)
        res["p1_median"] = round(float(np.median(R["p1"])), 1); res["p99_median"] = round(float(np.median(R["p99"])), 1)
        res["p99_sd"] = round(float(np.std(R["p99"])), 2)
        res["fore_corr_nose"] = round(float(np.corrcoef(bandpass_z(R["forehead"], fps), bn)[0, 1]), 3)
        res["fore_nose_same_peak"] = bool(abs(F["fft_bpm"] - N["fft_bpm"]) <= 1.0)
        # motion proxy: RMS displacement of ROI centre from its median, in px and as fraction of ROI half-width
        disp = np.hypot(R["cx"] - np.median(R["cx"]), R["cy"] - np.median(R["cy"]))
        res["roi_disp_rms_px"] = round(float(np.sqrt(np.mean(disp ** 2))), 1)
        res["roi_disp_rel"] = round(float(np.sqrt(np.mean(disp ** 2)) / np.median(R["hw"])), 3)
        res["mp_hit"] = round(float(np.mean(A["mp_hit"])), 3)
        res["cheek_overlap_med"] = round(float(np.nanmedian(A["cheek_overlap"])), 3)
        rows.append(res)
        # spectra for plotting
        def psd(x):
            fz = bandpass_z(x, fps); nfft = 4096
            p = np.abs(np.fft.rfft(fz * np.hanning(len(fz)), nfft)) ** 2; f = np.fft.rfftfreq(nfft, 1 / fps)
            m = (f >= 0.03) & (f <= 0.7); return f[m] * 60, p[m] / p[m].max()
        spectra[name] = {"nose": psd(nose), "fore": psd(R["forehead"]), "whole": psd(R["whole"])}
        print(name, "per", round(N["per"], 3), "ft_pct", round(N["ft_per_pct"]), "sm_pct", round(N["sm_per_pct"]),
              "fore_per", round(F["per"], 3), "diff_sm_beats", D["sm_beats"], flush=True)

    json.dump(rows, open(os.path.join(DIAG, "diag_results.json"), "w"), indent=1, default=lambda o: o.item())

    # ---- summary counts ----
    n = len(rows)
    def cnt(k): return sum(bool(r[k]) for r in rows)
    S = {
        "n_clips": n,
        "rr_reproduced_matches_v2": sum(r["rr_reproduced"] == r["rr_v2"] for r in rows),
        "nose_beats_ft": cnt("nose_ft_beats"), "nose_beats_sm": cnt("nose_sm_beats"),
        "pos_beats_ft": cnt("pos_ft_beats"), "pos_beats_sm": cnt("pos_sm_beats"),
        "fore_beats_sm": cnt("fore_sm_beats"), "cheek_beats_sm": cnt("cheek_sm_beats"),
        "diff_beats_ft": cnt("diff_ft_beats"), "diff_beats_sm": cnt("diff_sm_beats"),
        "nose_per_gt_fore": sum(r["nose_per"] > r["fore_per"] for r in rows),
        "nose_clearly_above_fore": sum(r["nose_sm_beats"] and not r["fore_sm_beats"] for r in rows),
        "fore_nose_same_peak": cnt("fore_nose_same_peak"),
        "median_nose_ft_pct": float(np.median([r["nose_ft_per_pct"] for r in rows])),
        "median_pos_ft_pct": float(np.median([r["pos_ft_per_pct"] for r in rows])),
        "median_nose_sm_pct": float(np.median([r["nose_sm_per_pct"] for r in rows])),
        "median_pos_sm_pct": float(np.median([r["pos_sm_per_pct"] for r in rows])),
        "median_nose_per": float(np.median([r["nose_per"] for r in rows])),
        "median_fore_per": float(np.median([r["fore_per"] for r in rows])),
        "median_diff_per": float(np.median([r["diff_per"] for r in rows])),
        "median_fore_corr_nose": float(np.median([r["fore_corr_nose"] for r in rows])),
        "median_whole_corr_nose": float(np.median([r["whole_corr_nose"] for r in rows if r["whole_corr_nose"] is not None])),
        "median_bg_corr_nose": float(np.median([r["bg_corr_nose"] for r in rows if r["bg_corr_nose"] is not None])),
        "median_whole_inband_frac": float(np.median([r["whole_inband_frac"] for r in rows])),
        "median_nose_inband_frac": None,
        "median_bg_inband_sd_lut": float(np.median([r["bg_inband_sd_lut"] for r in rows])),
        "median_nose_inband_sd_lut": float(np.median([r["nose_inband_sd_lut"] for r in rows])),
        "median_p1": float(np.median([r["p1_median"] for r in rows])),
        "median_p99": float(np.median([r["p99_median"] for r in rows])),
    }
    per = np.array([r["nose_per"] for r in rows])
    for k in ("roi_disp_rel", "usable_s", "fps", "mp_hit"):
        rho, p = spearmanr(per, [r[k] for r in rows]); S[f"spearman_per_vs_{k}"] = [round(float(rho), 3), round(float(p), 4)]
    for cls in ("ON", "PARTIAL", "OFF"):
        v = [r["nose_per"] for r in rows if r["roi_class"] == cls]
        S[f"per_median_{cls}"] = [round(float(np.median(v)), 3) if v else None, len(v)]
        S[f"beats_sm_{cls}"] = sum(r["nose_sm_beats"] for r in rows if r["roi_class"] == cls)
    json.dump(S, open(os.path.join(DIAG, "diag_summary.json"), "w"), indent=1, default=lambda o: o.item())

    # ---- per-clip table ----
    cols = ["clip", "roi_class", "nose_per", "nose_ft_per_pct", "nose_sm_per_pct", "nose_sm_beats",
            "fore_per", "fore_sm_beats", "diff_per", "diff_sm_beats", "nose_rr", "fore_rr", "diff_rr",
            "nose_fft_bpm", "fore_fft_bpm", "fore_corr_nose", "whole_corr_nose", "bg_corr_nose",
            "roi_disp_rms_px", "roi_disp_rel", "usable_s", "fps", "mp_hit", "pos_sm_beats", "pos_ft_beats"]
    with open(os.path.join(DIAG, "per_clip_diagnostics.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in rows:
            w.writerow([round(r[c], 3) if isinstance(r[c], float) else r[c] for c in cols])

    # ---- spectra plot: 5 highest / 5 lowest nostril periodicity ----
    order = sorted(rows, key=lambda r: r["nose_per"])
    pick = order[-5:][::-1] + order[:5]
    fig, ax = plt.subplots(2, 5, figsize=(20, 7), sharex=True, sharey=True)
    for i, r in enumerate(pick):
        a_ = ax[i // 5, i % 5]; sp = spectra[r["clip"]]
        a_.plot(*sp["nose"], color="tab:red", label="nostril ROI")
        a_.plot(*sp["fore"], color="tab:blue", alpha=.7, label="forehead control")
        a_.plot(*sp["whole"], color="grey", alpha=.6, ls="--", label="whole frame")
        a_.axvspan(6, 30, color="y", alpha=.08)
        a_.set_title(f'{r["clip"][14:20]} [{r["roi_class"]}] per={r["nose_per"]:.2f} sm%={r["nose_sm_per_pct"]:.0f}', fontsize=10)
        if i == 0: a_.legend(fontsize=8)
    for a_ in ax[1]: a_.set_xlabel("frequency (cycles/min)")
    ax[0, 0].set_ylabel("TOP 5 periodicity\nnorm. power (after 0.1-0.5 Hz filter)")
    ax[1, 0].set_ylabel("BOTTOM 5 periodicity\nnorm. power")
    fig.tight_layout(); fig.savefig(os.path.join(DIAG, "spectra_top5_bottom5.png"), dpi=100); plt.close(fig)
    print(json.dumps(S, indent=1, default=lambda o: o.item()))


if __name__ == "__main__":
    main()
