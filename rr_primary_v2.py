"""
rr_primary_v2.py -- RR v2 candidate variants (development work, branch rr-v2-cv).

v1 (rr_primary.py) is NOT changed; every variant reuses its freeze handling, resampling,
band-pass and Welch settings, and changes exactly one thing (or two, for the combinations).
Candidates come from DIAGNOSIS_V2.md (approved 2026-11-28):

  V1_global_regress   regress global intensity signals (frame p1/p99 percentiles, background
                      patch) out of the nostril signal, then the v1 spectral peak
  V2_window_median    median of per-window spectral peaks over overlapping shorter windows
  V3_whiten           largest peak of the PSD divided by its running-median noise floor
  V4_motion_regress   regress ROI motion signals (centre x/y, box area) out, then the v1 peak
  V12_global_window   V1 then V2
  V14_global_motion   V1 and V4 regressors together

Each variant has a small, fixed grid of configurations (CONFIGS). Which configuration is used
is chosen INSIDE the training folds of a leave-one-subject-out evaluation, never from pooled
results. No variant uses a prior toward a mean rate or any label information; every variant can
output any rate in 6-30 breaths/min.
"""
import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import welch

import rr_primary as v1

BAND = v1.BAND_HZ
WINDOW_STEP_S = 5.0
WHITEN_FMAX_HZ = 1.0

CONFIGS = {
    "V1_global_regress": [{"regs": ("bg",)}, {"regs": ("p1", "p99")}, {"regs": ("p1", "p99", "bg")}],
    "V2_window_median": [{"win_s": 15.0}, {"win_s": 20.0}, {"win_s": 30.0}],
    "V3_whiten": [{"k_bpm": 6.0}, {"k_bpm": 8.0}, {"k_bpm": 12.0}],   # > Hann main-lobe half-width (4 bpm)
    "V4_motion_regress": [{"regs": ("cy",)}, {"regs": ("cx", "cy")}, {"regs": ("cx", "cy", "area")}],
    "V12_global_window": [{"regs": g, "win_s": w} for g in (("bg",), ("p1", "p99"), ("p1", "p99", "bg"))
                          for w in (15.0, 20.0, 30.0)],
    "V14_global_motion": [{"regs": g + m} for g in (("bg",), ("p1", "p99"), ("p1", "p99", "bg"))
                          for m in (("cy",), ("cx", "cy"), ("cx", "cy", "area"))],
}
VARIANTS = list(CONFIGS)
SIGNAL_KEYS = ("nose", "bg", "p1", "p99", "cx", "cy", "area")


# ------------------------------------------------------------------ shared pieces
def prepare(ts, series, frame_maxdiff):
    """Same freeze handling + uniform grid as v1, applied to every per-frame series.
    series: dict with 'nose' (required) and any of bg, p1, p99, cx, cy, hw, hh / area."""
    s = dict(series)
    if "area" not in s and "hw" in s and "hh" in s:
        s["area"] = np.asarray(s["hw"], float) * np.asarray(s["hh"], float)
    out, fs, info = {}, None, None
    for k in SIGNAL_KEYS:
        if k in s and s[k] is not None:
            out[k], fs_k, info_k = v1.clean_uniform_signal(ts, np.asarray(s[k], float), frame_maxdiff)
            if k == "nose":
                fs, info = fs_k, info_k
    return out, fs, info


def _z(x):
    sd = np.std(x)
    return (x - np.mean(x)) / sd if sd > 0 else None


def _bp(x, fs):
    z = _z(x)
    return None if z is None else v1._bandpass(z, fs)


def _check(sig, fs):
    x = sig.get("nose")
    if x is None or not fs or fs <= 2 * BAND[0] or len(x) == 0 or not np.all(np.isfinite(x)):
        return "invalid_input"
    if len(x) / fs < v1.MIN_DURATION_S:
        return "too_short"
    if np.std(x) == 0:
        return "flat_signal"
    return None


def _peak(f, p):
    b = (f >= BAND[0]) & (f <= BAND[1])
    if not b.any() or not np.isfinite(p[b]).any() or p[b].max() <= 0:
        return None
    return float(f[b][int(np.argmax(p[b]))])


def _welch(y, fs, seg_s=v1.WELCH_SEGMENT_S, detrend=v1.WELCH_DETREND):
    nper = min(len(y), int(round(seg_s * fs)))
    return welch(y, fs=fs, window=v1.WELCH_WINDOW, nperseg=nper, noverlap=int(nper * v1.WELCH_OVERLAP),
                 nfft=max(v1.WELCH_NFFT, nper), detrend=detrend)


def _regress(y, sig, fs, regs):
    """Least-squares removal of band-passed regressors from band-passed nostril signal y."""
    R = [r for r in (_bp(sig[k], fs) for k in regs if k in sig and sig[k] is not None) if r is not None]
    if not R:
        return y, 0
    X = np.column_stack(R + [np.ones_like(y)])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return y - X @ beta, len(R)


def _window_median(y, fs, win_s):
    n = len(y); L = int(round(win_s * fs)); step = int(round(WINDOW_STEP_S * fs))
    starts = [0] if n <= L else list(range(0, n - L + 1, step))
    peaks = []
    for s0 in starts:
        seg = y[s0:s0 + min(L, n)]
        f, p = welch(seg, fs=fs, window=v1.WELCH_WINDOW, nperseg=len(seg), noverlap=0,
                     nfft=max(v1.WELCH_NFFT, len(seg)), detrend="constant")
        pk = _peak(f, p)
        if pk is not None:
            peaks.append(pk)
    return (float(np.median(peaks)) if peaks else None), len(starts)


def _whiten_peak(x, fs, k_bpm):
    z = _z(x)
    f, p = _welch(z, fs, detrend="linear")                       # no band-pass: avoids filter-edge artefacts
    keep = f <= min(WHITEN_FMAX_HZ, fs / 2)
    f, p = f[keep], p[keep]
    df = f[1] - f[0]
    size = 2 * max(1, int(round((k_bpm / 60.0) / df))) + 1
    floor = median_filter(p, size=size, mode="nearest")
    return _peak(f, p / np.maximum(floor, 1e-12 * p.max()))


# ------------------------------------------------------------------ public API
def estimate(variant, config, sig, fs):
    """Run one variant/config on prepared signals (see prepare). Returns dict(rr_bpm, reason, ...)."""
    out = {"variant": variant, "config": config, "rr_bpm": None, "reason": None}
    if variant not in CONFIGS:
        raise ValueError(f"unknown variant {variant}")
    bad = _check(sig, fs)
    if bad:
        out["reason"] = bad; return out
    y = _bp(sig["nose"], fs)
    if variant == "V3_whiten":
        fpk = _whiten_peak(sig["nose"], fs, config["k_bpm"])
    else:
        if variant in ("V1_global_regress", "V4_motion_regress", "V12_global_window", "V14_global_motion"):
            y, n_used = _regress(y, sig, fs, config["regs"]); out["n_regressors_used"] = n_used
        if variant in ("V2_window_median", "V12_global_window"):
            fpk, out["n_windows"] = _window_median(y, fs, config["win_s"])
        else:
            f, p = _welch(y, fs); fpk = _peak(f, p)
    if fpk is None:
        out["reason"] = "no_band_power"; return out
    out["rr_bpm"] = round(fpk * 60.0, 2)
    return out
