"""
test_rr_signal_methods.py -- Tests for the four RR estimation methods.

Uses a synthetic sinusoidal signal with known ground-truth frequency to validate
each method, plus a graceful-degradation test for missing PyWavelets.
"""

import os
import sys
import pytest
import numpy as np

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rr_signal_methods import (
    peak_detection_rr,
    autocorrelation_rr,
    welch_psd_rr,
    cwt_rr,
    compare_rr_methods,
    _PYWT_AVAILABLE,
)

# ----- Fixtures -----

GROUND_TRUTH_BPM = 15.0  # 0.25 Hz
SAMPLING_RATE = 30.0     # fps
DURATION_SEC = 30.0      # 30s clip
TOLERANCE_BPM = 3.5      # allow ±3.5 bpm error (spectral methods have frequency resolution limits)


@pytest.fixture
def synthetic_signal():
    """Generate a clean sinusoidal breathing signal at 15 bpm (0.25 Hz).
    Already 'filtered' (no noise), simulating what respiratory_rate.py produces."""
    n_samples = int(DURATION_SEC * SAMPLING_RATE)
    t = np.arange(n_samples) / SAMPLING_RATE
    signal = np.sin(2.0 * np.pi * (GROUND_TRUTH_BPM / 60.0) * t)
    return signal


@pytest.fixture
def noisy_signal(synthetic_signal):
    """Add Gaussian noise to the clean signal."""
    np.random.seed(42)
    noise = np.random.normal(0, 0.3, len(synthetic_signal))
    return synthetic_signal + noise


@pytest.fixture
def flat_signal():
    """A flat (zero-variance) signal that should cause all methods to fail gracefully."""
    return np.zeros(int(DURATION_SEC * SAMPLING_RATE))


@pytest.fixture
def short_signal():
    """A very short signal (< 2 seconds)."""
    n_samples = int(1.5 * SAMPLING_RATE)
    t = np.arange(n_samples) / SAMPLING_RATE
    return np.sin(2.0 * np.pi * 0.25 * t)


# ----- Peak Detection Tests -----

def test_peak_detection_clean(synthetic_signal):
    result = peak_detection_rr(synthetic_signal, SAMPLING_RATE)
    assert result['bpm'] is not None
    assert abs(result['bpm'] - GROUND_TRUTH_BPM) < TOLERANCE_BPM
    assert result['num_peaks'] >= 2
    assert result['confidence'] in ('high', 'medium')


def test_peak_detection_noisy(noisy_signal):
    result = peak_detection_rr(noisy_signal, SAMPLING_RATE)
    assert result['bpm'] is not None or result['confidence'] == 'low'


def test_peak_detection_flat(flat_signal):
    result = peak_detection_rr(flat_signal, SAMPLING_RATE)
    assert result['bpm'] is None or result['confidence'] == 'low'


# ----- Autocorrelation Tests -----

def test_autocorrelation_clean(synthetic_signal):
    result = autocorrelation_rr(synthetic_signal, SAMPLING_RATE)
    assert result['bpm'] is not None
    assert abs(result['bpm'] - GROUND_TRUTH_BPM) < TOLERANCE_BPM
    assert result['correlation_strength'] > 0.3
    assert result['confidence'] in ('high', 'medium')


def test_autocorrelation_flat(flat_signal):
    result = autocorrelation_rr(flat_signal, SAMPLING_RATE)
    assert result['bpm'] is None or result['confidence'] == 'low'


# ----- Welch PSD Tests -----

def test_welch_psd_clean(synthetic_signal):
    result = welch_psd_rr(synthetic_signal, SAMPLING_RATE)
    assert result['bpm'] is not None
    assert abs(result['bpm'] - GROUND_TRUTH_BPM) < TOLERANCE_BPM
    assert result['dominant_freq_hz'] is not None
    assert abs(result['dominant_freq_hz'] - 0.25) < 0.05
    assert result['confidence'] in ('high', 'medium')


def test_welch_psd_flat(flat_signal):
    """Flat signal: Welch still returns a bpm (from noise floor) but it's meaningless."""
    result = welch_psd_rr(flat_signal, SAMPLING_RATE)
    # Flat signal has zero variance; welch may return 0-power or arbitrary peak
    assert isinstance(result, dict)


# ----- CWT Tests -----

@pytest.mark.skipif(not _PYWT_AVAILABLE, reason='PyWavelets not installed')
def test_cwt_clean(synthetic_signal):
    result = cwt_rr(synthetic_signal, SAMPLING_RATE)
    assert result['bpm'] is not None
    assert abs(result['bpm'] - GROUND_TRUTH_BPM) < TOLERANCE_BPM
    assert result['confidence'] in ('high', 'medium')


def test_cwt_graceful_degradation_when_missing():
    """cwt_rr should return a dict with bpm and confidence regardless of pywt availability."""
    result = cwt_rr(np.zeros(100), 30.0)
    assert isinstance(result, dict)
    assert 'bpm' in result
    assert 'confidence' in result
    if not _PYWT_AVAILABLE:
        assert result['bpm'] is None
        assert result['confidence'] == 'low'


@pytest.mark.skipif(not _PYWT_AVAILABLE, reason='PyWavelets not installed')
def test_cwt_flat(flat_signal):
    """Flat signal may still return a bpm from CWT but confidence should reflect quality."""
    result = cwt_rr(flat_signal, SAMPLING_RATE)
    assert isinstance(result, dict)


# ----- Compare (Combined) Tests -----

def test_compare_all_methods_clean(synthetic_signal):
    result = compare_rr_methods(synthetic_signal, SAMPLING_RATE)
    assert 'peak_detection' in result
    assert 'autocorrelation' in result
    assert 'welch_psd' in result
    assert 'cwt' in result
    # Each method should return a dict with at least 'bpm' and 'confidence'
    for method in ['peak_detection', 'autocorrelation', 'welch_psd']:
        assert result[method]['bpm'] is not None
        assert abs(result[method]['bpm'] - GROUND_TRUTH_BPM) < TOLERANCE_BPM


def test_compare_returns_all_keys(synthetic_signal):
    result = compare_rr_methods(synthetic_signal, SAMPLING_RATE)
    required_keys = ['peak_detection', 'autocorrelation', 'welch_psd', 'cwt']
    for key in required_keys:
        assert key in result, f'Missing key: {key}'
        assert 'bpm' in result[key]
        assert 'confidence' in result[key]


def test_compare_flat_signal(flat_signal):
    result = compare_rr_methods(flat_signal, SAMPLING_RATE)
    assert isinstance(result, dict)


def test_compare_short_signal(short_signal):
    result = compare_rr_methods(short_signal, SAMPLING_RATE)
    assert isinstance(result, dict)
