"""The dashboard's Pipeline Debug panel must read only fields the API returns, for image AND video results."""
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import thermal_analysis as T  # noqa: E402

VIDEO = os.path.join(ROOT, "sample_thermal_video.mp4")
IMAGE = os.path.join(ROOT, "Contactless-Vital-Sign-Mearuremet-main", "Thermal Photos", "101_1_2_2_169_2_1.png")


def _page():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
        return f.read()


def _panel_reads():
    """(image keys, region fields) that renderDebugPanel reads from its argument `d`."""
    page = _page()
    body = page[page.index("function renderDebugPanel"):]
    body = body[:body.index("\n        }\n")]          # text mode: CRLF already read as \n
    fields = set(re.findall(r"\bd\.(\w+)", body)) - {"images"}
    block = page[page.index("const DEBUG_IMAGES"):page.index("];", page.index("const DEBUG_IMAGES"))]
    images = set(re.findall(r"\['dbg\w+', '(\w+)'\]", block))
    return images, fields


def test_panel_reads_are_parsed():
    images, fields = _panel_reads()
    assert len(images) == 7 and "original_thermal" in images and "inner_canthus_mask" in images
    assert {"face_mask_pixels", "forehead_mask_pixels", "inner_mask_pixels", "canthus_stage"} <= fields


@pytest.mark.skipif(not os.path.exists(IMAGE), reason="sample image missing")
def test_image_debug_response_matches_page():
    images, fields = _panel_reads()
    res = T.analyze_single_image(IMAGE, debug=True)
    assert "error" not in res
    assert images <= set(res["images"]), images - set(res["images"])
    assert fields <= set(res), fields - set(res)


@pytest.mark.skipif(not os.path.exists(VIDEO), reason="sample video missing")
def test_video_debug_frame_matches_page_and_leaves_temperatures_unchanged():
    images, fields = _panel_reads()
    plain = T.analyze_video_temperature(VIDEO, num_samples=5, debug=False)
    dbg = T.analyze_video_temperature(VIDEO, num_samples=5, debug=True)
    assert plain["debug_frame"] is None
    df = dbg["debug_frame"]
    assert df is not None
    assert images <= set(df["images"]), images - set(df["images"])
    assert fields <= set(df), fields - set(df)
    assert all(df["images"][k] for k in images)
    # the debug frame is one of the frames that were averaged
    assert df["frame_index"] in [f["frame"] for f in dbg["per_frame_diagnostics"]]
    # debug mode changes no temperature result
    for k in ("forehead_skin_temp_c", "forehead_temp_c", "face_neck_temp_c", "inner_canthus_temp_c",
              "fever_detected", "usable_frames_count", "temp_spread_c", "per_frame_diagnostics"):
        assert plain[k] == dbg[k], k


def test_page_requests_video_debug_and_renders_it():
    page = _page()
    assert "/api/analyze/video${isVideoDebug ? '?debug=true' : ''}" in page
    assert "renderDebugPanel(isDebug ? videoData.debug_frame : null" in page        # video-only results
    assert "renderDebugPanel(videoData.debug_frame" in page                         # image + video, no image debug
    assert "displayVideoOnlyResults(videoData, isVideoDebug)" in page
    # the toggle never un-hides a panel that has no data
    assert "(debugToggle.checked && debugPanelFilled)" in page


def test_api_passes_debug_frame_through(monkeypatch):
    import app as A
    stub_rr = {"respiratory_rate_bpm": None, "error": "stub", "fps": None, "debug": {}}
    monkeypatch.setattr(A, "estimate_respiratory_rate", lambda *a, **k: dict(stub_rr))
    frame = {"images": {"original_thermal": "x"}, "face_mask_pixels": 1, "note": "n"}
    calls = []

    def fake_temp(path, num_samples=5, debug=False):
        calls.append(debug)
        return {"forehead_temp_c": 36.9, "face_neck_temp_c": 36.8, "debug_frame": frame if debug else None}

    monkeypatch.setattr(A, "analyze_video_temperature", fake_temp)
    on = A.analyze_video_file(VIDEO, "clip.mp4", debug_flag=True)
    off = A.analyze_video_file(VIDEO, "clip.mp4", debug_flag=False)
    assert calls == [True, False]
    assert on["debug_frame"] == frame and off["debug_frame"] is None
    assert "debug_frame" not in on["temp_video_details"]          # images are not sent twice
    assert on["forehead_temp_c"] == off["forehead_temp_c"] and on["status_flags"] == off["status_flags"]
