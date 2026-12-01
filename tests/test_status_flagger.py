import pytest
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from status_flagger import evaluate_vitals_status

def test_temp_boundaries():
    # Exactly 34.9 C -> Hypothermia (critical)
    res_hypo = evaluate_vitals_status(34.9)
    assert res_hypo["temp_category"] == "Hypothermia"
    assert res_hypo["temp_flag"] == "critical"

    # Exactly 35.0 C -> Normal
    res_norm = evaluate_vitals_status(35.0)
    assert res_norm["temp_category"] == "Normal Temperature"
    assert res_norm["temp_flag"] == "normal"

    # Exactly 37.4 C -> Normal
    res_374 = evaluate_vitals_status(37.4)
    assert res_374["temp_category"] == "Normal Temperature"

    # Exactly 37.5 C -> Low-Grade Fever (warning)
    res_375 = evaluate_vitals_status(37.5)
    assert res_375["temp_category"] == "Low-Grade Fever"
    assert res_375["temp_flag"] == "warning"

    # Exactly 38.0 C -> Low-Grade Fever
    res_380 = evaluate_vitals_status(38.0)
    assert res_380["temp_category"] == "Low-Grade Fever"

    # Exactly 38.1 C -> Moderate Fever
    res_381 = evaluate_vitals_status(38.1)
    assert res_381["temp_category"] == "Moderate Fever"

    # Exactly 39.0 C -> Moderate Fever
    res_390 = evaluate_vitals_status(39.0)
    assert res_390["temp_category"] == "Moderate Fever"

    # Exactly 39.1 C -> High Fever (critical)
    res_high = evaluate_vitals_status(39.1)
    assert res_high["temp_category"] == "High Fever"
    assert res_high["temp_flag"] == "critical"

def test_rr_not_used_in_status():
    # RR failed its preregistered test: no RR value may change any flag or the overall status.
    for temp in (34.9, 36.6, 37.8, 39.2, None):
        ref = evaluate_vitals_status(temp, None)
        for rr in (None, 5.0, 11.9, 12.0, 16.0, 20.0, 20.1, 35.0):
            res = evaluate_vitals_status(temp, rr)
            assert res["overall_status"] == ref["overall_status"]
            assert res["action_recommendation"] == ref["action_recommendation"]
            assert res["temp_flag"] == ref["temp_flag"] and res["temp_category"] == ref["temp_category"]
            assert res["rr_flag"] == "not_used"
            assert "experimental" in res["rr_category"] and "not used in status" in res["rr_category"].lower()
            assert res["rr_bpm_reported"] == rr


def test_overall_status_follows_temperature_only():
    assert evaluate_vitals_status(36.6, 40.0)["overall_status"].startswith("NORMAL")
    assert evaluate_vitals_status(37.8, 16.0)["overall_status"].startswith("ELEVATED RISK")
    assert evaluate_vitals_status(39.2, 16.0)["overall_status"].startswith("CRITICAL")
    assert evaluate_vitals_status(34.0, 16.0)["overall_status"].startswith("CRITICAL")
    assert evaluate_vitals_status(None, 16.0)["temp_flag"] == "unknown"
