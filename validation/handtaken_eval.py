"""
handtaken_eval.py -- RR pipeline (branch, unchanged) on the two hand-held FLIR
clips with hand-counted breaths, plus the diagnosis checks (own surrogate nulls,
forehead control ROI, background patch for auto-ranging). One run per clip.

Usage: python validation/handtaken_eval.py
"""
import sys, os, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(PROJ, "result", "handtaken_eval")
DATA = os.path.join(os.path.expanduser("~"), 'Downloads', 'handtaken datset')
# File names contain a participant's name, so they live in the git-ignored local key
# (private/participant_key.json -> "handtaken_eval_files": {"normal": ..., "pacer12": ...}).
# These two files are byte-identical to S02's dataset-2 clips (see validation/rr_final/MANIFEST.md).
_KEY = os.path.join(PROJ, "private", "participant_key.json")
_FILES = json.load(open(_KEY, encoding="utf-8"))["handtaken_eval_files"] if os.path.exists(_KEY) else {}
CLIPS = [  # (file, short tag, hand-counted breaths over the ~60 s clip, condition)
    (_FILES.get("normal"), "normal", 11, "natural breathing"),
    (_FILES.get("pacer12"), "pacer12", 12, "paced at 12 bpm"),
]
sys.path.insert(0, PROJ)
import respiratory_rate as rr
_argv = sys.argv; sys.argv = ["x", PROJ, "", "", ""]   # both diag modules parse argv at import
sys.path.insert(0, os.path.join(PROJ, "validation", "flir_rr"))
import diag_analyze as dg
import diag_extract as de
sys.argv = _argv


def main():
    os.makedirs(OUT, exist_ok=True)
    res = {}
    fig, ax = plt.subplots(len(CLIPS), 2, figsize=(16, 4.2 * len(CLIPS)), gridspec_kw={"width_ratios": [3, 1.3]})
    for i, (fn, tag, count, cond) in enumerate(CLIPS):
        path = os.path.join(DATA, fn)
        r = rr.estimate_respiratory_rate(path, debug=True)
        d = r.pop("debug", {})
        fps = r["analysis_fps_resampled"]
        raw = np.array(d["raw_signal"], float)
        filt = np.array(d["filtered_signal"]); pk = np.array(d["peaks_indices"], int)
        fft_bpm, per = dg.spectral_metrics(filt, fps)
        N = dg.null_test(raw, fps)
        # diagnosis series (same nostril ROI logic; adds forehead + background)
        A = de.process(path)
        ts = A["ts"]; spans, br = rr._find_freeze_spans(ts, A["maxdiff"][1:]); a, b = rr._longest_clean_segment(ts, br)
        seg = ts[a:b + 1]; grid = np.arange(seg[0], seg[-1], 1 / fps)
        S = {k: np.interp(grid, seg, dg.ffill(A[k])[a:b + 1]) for k in ("nose", "forehead", "bg", "whole")}
        F = dg.null_test(S["forehead"], fps)
        bn = dg.bandpass_z(S["nose"], fps)
        nose_sd = float(np.std(rr._bandpass_filter(S["nose"] - S["nose"].mean(), fps, 0.1, 0.5, 3)))
        bg_sd = float(np.std(rr._bandpass_filter(S["bg"] - S["bg"].mean(), fps, 0.1, 0.5, 3)))
        dur_total = float(r["duration_seconds"]); eff = float(r["effective_duration_seconds"])
        label_bpm = count / dur_total * 60.0
        res[tag] = {
            "file": fn, "condition": cond, "hand_count_breaths": count,
            "label_bpm_count_over_clip": round(label_bpm, 2),
            "expected_breaths_in_analysed_window": round(label_bpm * eff / 60, 1),
            "rr_bpm": r["respiratory_rate_bpm"], "error_bpm": None if r["respiratory_rate_bpm"] is None else round(r["respiratory_rate_bpm"] - label_bpm, 2),
            "peaks_detected": r["total_breaths"], "confidence": r["confidence"], "roi_method": r["roi_method"],
            "mediapipe_detection_rate": r["mediapipe_detection_rate"], "intensity_mode": r["intensity_mode"],
            "freeze_spans": r["freeze_spans"], "analysis_window_s": r["analysis_window_s"], "effective_s": eff, "fps": fps,
            "fft_peak_bpm": round(fft_bpm, 2), "periodicity": round(per, 3),
            "nose_FT_null_pct": N["ft_per_pct"], "nose_beats_FT": N["ft_beats"],
            "nose_smoothed_null_pct": N["sm_per_pct"], "nose_beats_smoothed": N["sm_beats"],
            "forehead_periodicity": round(F["per"], 3), "forehead_fft_bpm": round(F["fft_bpm"], 2), "forehead_beats_smoothed": F["sm_beats"],
            "corr_nose_forehead": round(float(np.corrcoef(dg.bandpass_z(S["forehead"], fps), bn)[0, 1]), 3),
            "corr_nose_background": round(float(np.corrcoef(dg.bandpass_z(S["bg"], fps), bn)[0, 1]), 3),
            "background_inband_sd_over_nose": round(bg_sd / nose_sd, 3),
            "warning": r.get("error"),
        }
        t = grid[0] + np.arange(len(filt)) / fps
        ax[i, 0].plot(t, filt, color="tab:red", label="nostril ROI, band-passed")
        ax[i, 0].plot(t[pk], filt[pk], "kx", label=f"detected breaths ({len(pk)})")
        ax[i, 0].plot(grid, dg.bandpass_z(S["forehead"], fps) * np.std(filt), color="tab:blue", alpha=.45, lw=1, label="forehead control (scaled)")
        ax[i, 0].set_title(f"{tag} ({cond}): hand count {count} → {label_bpm:.1f} bpm | pipeline {r['respiratory_rate_bpm']} bpm, FFT {fft_bpm:.1f} bpm")
        ax[i, 0].legend(loc="upper right", fontsize=8); ax[i, 0].set_xlabel("time (s)")
        nf = 4096; f = np.fft.rfftfreq(nf, 1 / fps)
        m = (f >= 0.03) & (f <= 0.7)
        for x, c, lab in ((filt, "tab:red", "nostril"), (dg.bandpass_z(S["forehead"], fps), "tab:blue", "forehead"), (dg.bandpass_z(S["bg"], fps), "grey", "background")):
            p = np.abs(np.fft.rfft(x * np.hanning(len(x)), nf)) ** 2
            ax[i, 1].plot(f[m] * 60, p[m] / p[m].max(), color=c, label=lab, alpha=.9 if c == "tab:red" else .6)
        ax[i, 1].axvline(label_bpm, color="k", ls="--", lw=1, label="hand count")
        ax[i, 1].set_xlabel("cycles/min"); ax[i, 1].legend(fontsize=8); ax[i, 1].set_title(f"spectrum (periodicity {per:.2f})")
        print(tag, json.dumps(res[tag]), flush=True)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "signals_and_spectra.png"), dpi=105); plt.close(fig)
    json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))


if __name__ == "__main__":
    main()
