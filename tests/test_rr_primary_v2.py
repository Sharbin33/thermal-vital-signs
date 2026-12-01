"""Tests for the RR v2 candidate variants (rr_primary_v2.py). Synthetic signals only."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rr_primary as P1  # noqa: E402
import rr_primary_v2 as V  # noqa: E402

FS = 8.7
DUR = 58.0
ALL = [(v, i) for v in V.VARIANTS for i in range(len(V.CONFIGS[v]))]


def t_axis(dur=DUR, fs=FS):
    return np.arange(0, dur, 1.0 / fs)


def make(nose, seed=0, extra=None):
    """Prepared-signal dict: nostril signal + independent small-noise regressors."""
    rng = np.random.default_rng(seed); n = len(nose)
    sig = {k: rng.normal(0, 1, n) for k in ("bg", "p1", "p99", "cx", "cy", "area")}
    sig["nose"] = np.asarray(nose, float)
    if extra:
        sig.update(extra)
    return sig


@pytest.mark.parametrize("variant,ci", ALL)
@pytest.mark.parametrize("bpm", [6, 12, 20, 28])
def test_sine_rates_every_config(variant, ci, bpm):
    t = t_axis(); x = 100 + 2 * np.sin(2 * np.pi * bpm / 60 * t)
    r = V.estimate(variant, V.CONFIGS[variant][ci], make(x, seed=bpm), FS)
    assert r["reason"] is None
    assert abs(r["rr_bpm"] - bpm) <= 1.0, (variant, V.CONFIGS[variant][ci], bpm, r["rr_bpm"])


@pytest.mark.parametrize("variant", V.VARIANTS)
def test_freeze_gap_longest_segment(variant):
    # 10 s at 12 bpm, 1.5 s timestamp gap, then 45 s at 20 bpm -> only the 20 bpm segment counts
    t1 = np.arange(0, 10, 1 / FS); t2 = np.arange(t1[-1] + 1.5, t1[-1] + 46.5, 1 / FS)
    ts = np.concatenate([t1, t2])
    nose = np.concatenate([np.sin(2 * np.pi * 12 / 60 * t1), np.sin(2 * np.pi * 20 / 60 * t2)])
    rng = np.random.default_rng(3)
    series = {"nose": nose, **{k: rng.normal(0, 1, len(ts)) for k in ("bg", "p1", "p99", "cx", "cy", "hw", "hh")}}
    sig, fs, info = V.prepare(ts, series, np.full(len(ts) - 1, 50.0))
    assert info["n_freeze"] == 1 and len(sig["nose"]) == len(sig["bg"]) == len(sig["area"])
    r = V.estimate(variant, V.CONFIGS[variant][-1], sig, fs)
    assert abs(r["rr_bpm"] - 20) <= 1.0


@pytest.mark.parametrize("variant", V.VARIANTS)
def test_weak_sine_with_slow_drift(variant):
    # weak 20 bpm sine + random-walk drift: every variant must still find 20
    t = t_axis(); rng = np.random.default_rng(7)
    x = 0.5 * np.sin(2 * np.pi * 20 / 60 * t) + 0.1 * np.cumsum(rng.normal(0, 1, len(t)))
    r = V.estimate(variant, V.CONFIGS[variant][-1], make(x, seed=7), FS)
    assert abs(r["rr_bpm"] - 20) <= 1.0, r


def _shared_slow_case(key):
    t = t_axis(); rng = np.random.default_rng(11)
    slow = np.sin(2 * np.pi * 8 / 60 * t + 0.4)
    nose = 0.5 * np.sin(2 * np.pi * 20 / 60 * t) + 1.0 * slow + 0.05 * rng.normal(0, 1, len(t))
    return nose, {key: slow + 0.05 * rng.normal(0, 1, len(t))}


def test_global_regression_removes_shared_slow_component():
    nose, extra = _shared_slow_case("bg")
    assert abs(P1.spectral_peak_rr(nose, FS)["rr_bpm"] - 8) <= 1.0          # v1 is fooled
    for v in ("V1_global_regress", "V12_global_window", "V14_global_motion"):
        cfg = next(c for c in V.CONFIGS[v] if "bg" in c["regs"])
        assert abs(V.estimate(v, cfg, make(nose, extra=extra), FS)["rr_bpm"] - 20) <= 1.0, v


def test_motion_regression_removes_shared_slow_component():
    nose, extra = _shared_slow_case("cy")
    for v in ("V4_motion_regress", "V14_global_motion"):
        cfg = next(c for c in V.CONFIGS[v] if "cy" in c["regs"])
        assert abs(V.estimate(v, cfg, make(nose, extra=extra), FS)["rr_bpm"] - 20) <= 1.0, v


def test_window_median_ignores_transient_slow_burst():
    t = t_axis(); x = 0.6 * np.sin(2 * np.pi * 20 / 60 * t)
    burst = (t < 18).astype(float) * 3.0 * np.sin(2 * np.pi * 8 / 60 * t)  # slow burst, first 18 s only
    sig = make(x + burst, seed=5)
    assert abs(V.estimate("V2_window_median", {"win_s": 15.0}, sig, FS)["rr_bpm"] - 20) <= 1.0


def test_too_short_and_flat():
    t = t_axis(dur=8.0)
    for v in V.VARIANTS:
        assert V.estimate(v, V.CONFIGS[v][0], make(np.sin(t)), FS)["reason"] == "too_short"
        assert V.estimate(v, V.CONFIGS[v][0], make(np.ones(600)), FS)["reason"] == "flat_signal"


def test_v1_unchanged():
    assert P1.PARAMS == dict(band_hz=(0.1, 0.5), filter_order=3, welch_window="hann", welch_segment_s=30.0,
                             welch_overlap=0.5, welch_nfft=8192, welch_detrend="constant", min_duration_s=10.0)


def test_exactly_six_variants():
    assert V.VARIANTS == ["V1_global_regress", "V2_window_median", "V3_whiten", "V4_motion_regress",
                          "V12_global_window", "V14_global_motion"]
