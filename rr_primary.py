"""
rr_primary.py -- the PRIMARY respiratory-rate estimator (fixed signal processing, no training).

Dominant spectral peak (Welch PSD) of the nostril-ROI thermal signal in 6-30 breaths/min.

Status: EXPERIMENTAL. Every parameter below is FIXED for the preregistered confirmatory test
(PREREGISTRATION_RR_FINAL.md, git tag rr-final-frozen). Do not change any of them without a new
preregistration.

What it measures: the dominant slow (0.1-0.5 Hz) rhythm of the mean pseudo-intensity in the
nostril ROI. Earlier diagnostics showed this rhythm is largely FACE-WIDE (the forehead shows it
too), so it is a face-wide thermal/motion rhythm linked to breathing, NOT a nostril-airflow-
specific measurement. Intended use: resting adults, controlled conditions. Not a clinical device.

Signal input (produced upstream by respiratory_rate.py / validation/flir_rr/diag_extract.py, unchanged):
  * ROI: MediaPipe Face Mesh nostril box (landmarks 4 and 13); rainbow-palette LUT pseudo-intensity
    when the frame is a rainbow palette, else grayscale.
  * Bad-face frames: when MediaPipe misses a face, the last detected ROI is held (pipeline behaviour);
    frames whose ROI mean is invalid (NaN) are forward-filled.
  * Freezes: timestamp gaps > 0.5 s or duplicate-frame runs > 0.5 s split the clip; only the longest
    clean segment is used, resampled to a uniform grid at the segment's median frame rate (np.interp).
"""
import numpy as np
from scipy.signal import butter, filtfilt, welch

# ---------------------------------------------------------------- FIXED PARAMETERS
BAND_HZ = (0.1, 0.5)            # 6-30 breaths/min (search band and filter band)
FILTER_ORDER = 3                # Butterworth band-pass, zero-phase (filtfilt), same as the pipeline
WELCH_WINDOW = "hann"
WELCH_SEGMENT_S = 30.0          # segment length; if the signal is shorter, one segment = whole signal
WELCH_OVERLAP = 0.5             # 50 % overlap
WELCH_NFFT = 8192               # zero-padding -> ~0.001 Hz grid at 8-9 fps
WELCH_DETREND = "constant"
MIN_DURATION_S = 10.0           # one full cycle at 6 breaths/min; shorter -> no reading
OCTAVE_TOL = 0.10               # octave error: estimate/label within +-10 % of 2 or of 0.5
PARAMS = dict(band_hz=BAND_HZ, filter_order=FILTER_ORDER, welch_window=WELCH_WINDOW,
              welch_segment_s=WELCH_SEGMENT_S, welch_overlap=WELCH_OVERLAP, welch_nfft=WELCH_NFFT,
              welch_detrend=WELCH_DETREND, min_duration_s=MIN_DURATION_S)
METHOD_NAME = "welch_spectral_peak_v1"


def _bandpass(x, fs):
    nyq = fs / 2.0
    hi = min(BAND_HZ[1], 0.99 * nyq)
    b, a = butter(FILTER_ORDER, [BAND_HZ[0] / nyq, hi / nyq], btype="band")
    return filtfilt(b, a, x)


def spectral_peak_rr(signal, fs):
    """Primary estimator on a uniformly sampled RR signal.

    Returns dict(rr_bpm, peak_hz, at_band_edge, peak_fraction, n_segments, duration_s, reason).
    rr_bpm is None when the signal is too short / flat / invalid (reason says why).
    peak_fraction = PSD power within +-0.02 Hz of the peak / in-band power (informational only).
    """
    x = np.asarray(signal, dtype=float)
    out = dict(rr_bpm=None, peak_hz=None, at_band_edge=None, peak_fraction=None, n_segments=0,
               duration_s=float(len(x) / fs) if fs and fs > 0 else 0.0, reason=None, method=METHOD_NAME)
    if not fs or fs <= 2 * BAND_HZ[0] or len(x) == 0 or not np.all(np.isfinite(x)):
        out["reason"] = "invalid_input"; return out
    if len(x) / fs < MIN_DURATION_S:
        out["reason"] = "too_short"; return out
    sd = np.std(x)
    if sd == 0:
        out["reason"] = "flat_signal"; return out
    y = _bandpass((x - np.mean(x)) / sd, fs)
    nper = min(len(y), int(round(WELCH_SEGMENT_S * fs)))
    nover = int(nper * WELCH_OVERLAP)
    f, p = welch(y, fs=fs, window=WELCH_WINDOW, nperseg=nper, noverlap=nover,
                 nfft=max(WELCH_NFFT, nper), detrend=WELCH_DETREND)
    band = (f >= BAND_HZ[0]) & (f <= BAND_HZ[1])
    if not band.any() or p[band].sum() <= 0:
        out["reason"] = "no_band_power"; return out
    fb, pb = f[band], p[band]
    k = int(np.argmax(pb)); fpk = float(fb[k])
    step = 1 + (len(y) - nper) // max(1, nper - nover)
    out.update(rr_bpm=round(fpk * 60.0, 2), peak_hz=fpk, at_band_edge=bool(k == 0 or k == len(fb) - 1),
               peak_fraction=float(pb[np.abs(fb - fpk) <= 0.02].sum() / pb.sum()), n_segments=int(step))
    return out


def clean_uniform_signal(ts, roi_values, frame_maxdiff):
    """Freeze handling + uniform resampling exactly as respiratory_rate.py does it.

    ts: per-frame timestamps (s); roi_values: per-frame ROI mean (NaN allowed -> forward-filled);
    frame_maxdiff: per-frame max |gray diff| to the previous frame (len(ts)-1 values).
    Returns (signal, fs, info).
    """
    import respiratory_rate as rr
    ts = np.asarray(ts, float); v = np.asarray(roi_values, float).copy()
    for i in range(1, len(v)):                    # forward-fill invalid ROI means
        if not np.isfinite(v[i]):
            v[i] = v[i - 1]
    if len(v) and not np.isfinite(v[0]):
        good = np.isfinite(v)
        v[:np.argmax(good)] = v[good][0] if good.any() else 0.0
    spans, breaks = rr._find_freeze_spans(ts, np.asarray(frame_maxdiff, float))
    a, b = rr._longest_clean_segment(ts, breaks)
    seg = ts[a:b + 1]
    fs = 1.0 / float(np.median(np.diff(seg)))
    grid = np.arange(seg[0], seg[-1], 1.0 / fs)
    return np.interp(grid, seg, v[a:b + 1]), fs, dict(n_freeze=len(spans), usable_s=float(seg[-1] - seg[0]))


def is_octave_error(est, label):
    if est is None or not label:
        return False
    r = est / label
    return abs(r - 2.0) <= 2.0 * OCTAVE_TOL or abs(r - 0.5) <= 0.5 * OCTAVE_TOL
