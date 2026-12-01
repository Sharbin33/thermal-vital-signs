"""
rr_primary_status.py -- glue between the frozen primary RR estimator and the API / dashboard.

Reads the preregistered confirmatory verdict from rr_primary_status.json (committed, written once
after the confirmatory run) and builds the `primary_respiratory_rate` block of an API response
from a respiratory_rate.estimate_respiratory_rate(debug=True) result. Does not change the estimator.
"""
import json
import os

import numpy as np

import rr_primary

STATUS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rr_primary_status.json")

INTENDED_USE = ("Experimental research tool. Intended use: resting adults, controlled conditions "
                "(tripod, still subject). Measures a face-wide thermal rhythm linked to breathing "
                "(nostril ROI, but the rhythm is not nostril-airflow-specific). Not a clinical device; "
                "not for diagnosis or monitoring. "
                "Validated only for paced breathing at 8-24 breaths/min under the recorded conditions (camera below the face, angled up at the nostrils).")
PEAK_COUNTER_LABEL = "Unvalidated (old peak counter; failed to follow the pacer in exploratory data)"


def load_status():
    try:
        with open(STATUS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"verdict": "NOT_TESTED", "n_clips": 0, "badge": "Experimental",
                "status_label": "Experimental: not yet tested against preregistered criteria"}


def primary_block(rr_result):
    """Primary estimate from the pipeline's resampled clean-segment nostril signal."""
    st = load_status()
    out = {"bpm": None, "method": rr_primary.METHOD_NAME, "params": rr_primary.PARAMS,
           "status_label": st.get("status_label"), "badge": st.get("badge", "Experimental"), "verdict": st.get("verdict"),
           "verdict_per_criterion": st.get("per_criterion"), "n_confirmatory_clips": st.get("n_clips"),
           "intended_use": INTENDED_USE, "reason": None, "at_band_edge": None}
    dbg = (rr_result or {}).get("debug") or {}
    sig = dbg.get("raw_signal"); fs = dbg.get("analysis_fps_exact") or (rr_result or {}).get("analysis_fps_resampled")
    if sig is None or not fs:
        out["reason"] = (rr_result or {}).get("error") or "no_signal"
        return out
    r = rr_primary.spectral_peak_rr(np.asarray(sig, dtype=float), float(fs))
    out.update(bpm=r["rr_bpm"], reason=r["reason"], at_band_edge=r["at_band_edge"], peak_fraction=r["peak_fraction"])
    return out
