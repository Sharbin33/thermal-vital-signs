"""Tests for the frozen primary RR estimator (rr_primary.py) and its API glue."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rr_primary as P  # noqa: E402
import rr_primary_status as S  # noqa: E402

FS = 8.7          # typical FLIR-phone analysis rate
DUR = 58.0        # typical clean segment


def sine(bpm, fs=FS, dur=DUR, noise=0.0, seed=0):
    t = np.arange(0, dur, 1.0 / fs)
    x = 100 + 2 * np.sin(2 * np.pi * bpm / 60.0 * t)
    if noise:
        x = x + np.random.default_rng(seed).normal(0, noise, len(t))
    return t, x


@pytest.mark.parametrize("bpm", [8, 12, 15, 20, 25])
def test_known_sine_rates(bpm):
    _, x = sine(bpm)
    r = P.spectral_peak_rr(x, FS)
    assert r["reason"] is None
    assert abs(r["rr_bpm"] - bpm) <= 0.5


@pytest.mark.parametrize("bpm", [10, 18])
def test_sine_with_noise(bpm):
    _, x = sine(bpm, noise=1.0, seed=bpm)
    assert abs(P.spectral_peak_rr(x, FS)["rr_bpm"] - bpm) <= 1.0


def test_parameters_are_frozen():
    assert P.PARAMS == dict(band_hz=(0.1, 0.5), filter_order=3, welch_window="hann", welch_segment_s=30.0,
                            welch_overlap=0.5, welch_nfft=8192, welch_detrend="constant", min_duration_s=10.0)


def test_too_short_and_flat():
    _, x = sine(15, dur=8.0)
    assert P.spectral_peak_rr(x, FS)["rr_bpm"] is None
    assert P.spectral_peak_rr(x, FS)["reason"] == "too_short"
    assert P.spectral_peak_rr(np.ones(600), FS)["reason"] == "flat_signal"
    assert P.spectral_peak_rr(np.array([1.0, np.nan] * 300), FS)["reason"] == "invalid_input"


def test_freeze_gap_uses_longest_clean_segment():
    # 10 s at 12 bpm, a 1.5 s timestamp gap (missing frames), then 45 s at 20 bpm:
    # only the longest clean segment (the 20 bpm part) may be analysed.
    t1 = np.arange(0, 10, 1 / FS)
    t2 = np.arange(t1[-1] + 1.5, t1[-1] + 1.5 + 45, 1 / FS)
    ts = np.concatenate([t1, t2])
    v = np.concatenate([100 + 2 * np.sin(2 * np.pi * 12 / 60 * t1), 100 + 2 * np.sin(2 * np.pi * 20 / 60 * t2)])
    maxdiff = np.full(len(ts) - 1, 50.0)
    sig, fs, info = P.clean_uniform_signal(ts, v, maxdiff)
    assert info["n_freeze"] == 1
    assert info["usable_s"] == pytest.approx(t2[-1] - t2[0], abs=1e-6)
    assert abs(P.spectral_peak_rr(sig, fs)["rr_bpm"] - 20) <= 0.5


def test_duplicate_frame_freeze_detected():
    t, v = sine(15, dur=50)
    maxdiff = np.full(len(t) - 1, 50.0)
    maxdiff[100:110] = 0.0          # ~1.15 s of duplicated frames -> freeze
    sig, fs, info = P.clean_uniform_signal(t, v, maxdiff)
    assert info["n_freeze"] == 1
    assert abs(P.spectral_peak_rr(sig, fs)["rr_bpm"] - 15) <= 0.7


def test_bad_face_stretch_forward_filled():
    # 3 s with no valid ROI (NaN) in the middle -> forward-filled, estimate still correct
    t, v = sine(12)
    v = v.copy(); v[200:226] = np.nan
    sig, fs, _ = P.clean_uniform_signal(t, v, np.full(len(t) - 1, 50.0))
    assert np.all(np.isfinite(sig))
    assert abs(P.spectral_peak_rr(sig, fs)["rr_bpm"] - 12) <= 0.7


def test_leading_nan_filled():
    t, v = sine(16)
    v = v.copy(); v[:5] = np.nan
    sig, fs, _ = P.clean_uniform_signal(t, v, np.full(len(t) - 1, 50.0))
    assert np.all(np.isfinite(sig))


def test_octave_error_rule():
    assert P.is_octave_error(24.0, 12.0) and P.is_octave_error(6.1, 12.0)
    assert not P.is_octave_error(14.0, 12.0) and not P.is_octave_error(None, 12.0)


def test_primary_block_from_pipeline_result():
    _, x = sine(14)
    rr_result = {"analysis_fps_resampled": round(FS, 3), "debug": {"raw_signal": x.tolist(), "analysis_fps_exact": FS}}
    b = S.primary_block(rr_result)
    assert abs(b["bpm"] - 14) <= 0.5
    assert b["method"] == P.METHOD_NAME and "Not a clinical device" in b["intended_use"]
    assert b["status_label"]
    nob = S.primary_block({"error": "Insufficient ROI detections"})
    assert nob["bpm"] is None and "Insufficient" in nob["reason"]


def test_approved_rr_wording_and_badge():
    st = S.load_status()
    assert st["badge"] == "Validated for paced breathing only"
    assert st["status_label"] == (
        "Passed a preregistered test on 55 paced-breathing clips from 11 adults (8-24 breaths/min): mean error 1.9 bpm, "
        "42/55 within 2 bpm. Spontaneous breathing is not validated and tends to read low. An earlier preregistered "
        "test (20 clips, 10 adults) failed. For research use only. Not a medical device.")
    assert [t["verdict"] for t in st["tests"]] == ["FAIL", "PASS"]       # both preregistered tests kept
    assert S.INTENDED_USE.endswith("Validated only for paced breathing at 8-24 breaths/min under the recorded "
                                   "conditions (camera below the face, angled up at the nostrils).")
    _, x = sine(16)
    b = S.primary_block({"analysis_fps_resampled": FS, "debug": {"raw_signal": x.tolist(), "analysis_fps_exact": FS}})
    assert b["badge"] == st["badge"] and b["status_label"] == st["status_label"]
