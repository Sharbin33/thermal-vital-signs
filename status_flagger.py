"""
status_flagger.py -- Rule-based status flagging from calibrated temperature.

Fever bands (oral/core equivalent):
  - < 35.0 °C (95.0 °F): Hypothermia
  - 35.0 - 37.4 °C (95.0 - 99.3 °F): Normal Body Temperature
  - 37.5 - 38.0 °C (99.5 - 100.4 °F): Low-Grade Fever
  - 38.1 - 39.0 °C (100.6 - 102.2 °F): Moderate Fever
  - > 39.0 °C (102.2 °F): High Fever

Respiratory rate is NOT used in the status classification (2026-11-27, kept 2026-11-29). The
contactless RR estimate failed its first preregistered test (REPORT_RR_FINAL.md) and later passed
an independent one for paced breathing only (REPORT_RR_V2_CONFIRM.md); spontaneous breathing is
not validated, so RR must not drive any flag. A supplied RR value is echoed back for display only.

Rule-based: produces a status summary string without diagnostic claims.
"""

RR_NOT_USED_CATEGORY = "Not used in status (experimental; validated for paced breathing only)"
RR_NOT_USED_FLAG = "not_used"


def evaluate_vitals_status(temp_c, rr_bpm=None):
    """Evaluate temperature against standard thresholds. rr_bpm is display-only.

    Args:
        temp_c: Calibrated oral/core temperature in Celsius (float or None)
        rr_bpm: Respiratory rate shown alongside (float or None). NOT used in any flag.

    Returns:
        dict with:
            - temp_category: str
            - temp_flag: str ("normal", "warning", "critical", "unknown")
            - rr_category: str (always RR_NOT_USED_CATEGORY)
            - rr_flag: str (always "not_used")
            - rr_bpm_reported: the supplied rr_bpm, unchanged (display only)
            - overall_status: str (human readable summary string, temperature-based)
            - action_recommendation: str
            - panel_label: "Rule-Based Status Flags (not a diagnosis)"
    """
    res = {
        "panel_label": "Rule-Based Status Flags (not a diagnosis)",
        "temp_category": "Unknown",
        "temp_flag": "unknown",
        "rr_category": RR_NOT_USED_CATEGORY,
        "rr_flag": RR_NOT_USED_FLAG,
        "rr_bpm_reported": rr_bpm,
        "overall_status": "Vitals evaluation incomplete.",
        "action_recommendation": "Perform complete vital sign measurement."
    }

    # 1. Temperature evaluation (unchanged)
    if temp_c is not None:
        if temp_c < 35.0:
            res["temp_category"] = "Hypothermia"
            res["temp_flag"] = "critical"
        elif temp_c < 37.5:
            res["temp_category"] = "Normal Temperature"
            res["temp_flag"] = "normal"
        elif temp_c <= 38.0:
            res["temp_category"] = "Low-Grade Fever"
            res["temp_flag"] = "warning"
        elif temp_c <= 39.0:
            res["temp_category"] = "Moderate Fever"
            res["temp_flag"] = "warning"
        else:
            res["temp_category"] = "High Fever"
            res["temp_flag"] = "critical"

    # 2. Overall status: temperature only
    t_flag = res["temp_flag"]
    rr_note = f"Respiration: {RR_NOT_USED_CATEGORY}"
    if t_flag == "critical":
        res["overall_status"] = f"CRITICAL: Temperature: {res['temp_category']} | {rr_note} -> Flagged for immediate clinical review"
        res["action_recommendation"] = "Seek immediate clinical evaluation."
    elif t_flag == "warning":
        res["overall_status"] = f"ELEVATED RISK: Temperature: {res['temp_category']} | {rr_note} -> Flagged for monitoring"
        res["action_recommendation"] = "Re-assess vitals in 15 minutes and monitor closely."
    elif t_flag == "normal":
        res["overall_status"] = f"NORMAL: Temperature: {res['temp_category']} | {rr_note}"
        res["action_recommendation"] = "Temperature is within the expected standard range."
    else:
        res["overall_status"] = f"Temperature: {res['temp_category']} | {rr_note}"
        res["action_recommendation"] = "Ensure clear thermal capture for accurate assessment."

    return res


if __name__ == "__main__":
    print(evaluate_vitals_status(37.8, 16.0))
    print(evaluate_vitals_status(39.2, 24.0))
    print(evaluate_vitals_status(36.6, None))
