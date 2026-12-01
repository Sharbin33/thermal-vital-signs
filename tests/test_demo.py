"""One-click demo: runs the full pipeline on the bundled synthetic files, cached, no uploads."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app as A  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(A, "_demo_cache", {})
    A.app.config["TESTING"] = False
    return A.app.test_client()


def test_demo_files_are_the_synthetic_samples():
    assert os.path.basename(A.DEMO_VIDEO) == "sample_thermal_video.mp4" and os.path.exists(A.DEMO_VIDEO)
    assert os.path.basename(A.DEMO_IMAGE) == "sample_thermal_image.png" and os.path.exists(A.DEMO_IMAGE)


def test_demo_image_full_result(client):
    r = client.get("/api/demo/image?debug=true")
    d = r.get_json()
    assert r.status_code == 200 and d["demo"] is True and "synthetic" in d["demo_note"]
    assert d["face_neck_temp_c"] is not None and d["status_flags"]["rr_flag"] == "not_used"
    assert {"original_thermal", "inner_canthus_mask"} <= set(d["images"])       # debug view works


def test_demo_video_full_result_and_rr_wording(client):
    d = client.get("/api/demo/video").get_json()
    assert d["demo"] is True and d["is_synthetic"] is True
    assert d["respiratory_rate_bpm"] is not None and d["forehead_temp_c"] is not None
    assert d["rr_badge"] == "Validated for paced breathing only"               # wording unchanged
    assert d["status_flags"]["rr_flag"] == "not_used"                          # RR still out of status


def test_demo_results_are_cached(client, monkeypatch):
    calls = []

    def fake(path, filename, debug_flag=False):
        calls.append(path)
        return {"respiratory_rate_bpm": 15.0}
    monkeypatch.setattr(A, "analyze_video_file", fake)
    for _ in range(3):
        assert client.get("/api/demo/video").status_code == 200
    assert calls == [A.DEMO_VIDEO]                                              # computed once


def test_demo_error_is_generic(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("internal detail")
    monkeypatch.setattr(A, "analyze_video_file", boom)
    r = client.get("/api/demo/video")
    assert r.status_code == 500 and r.get_json()["error"] == A.GENERIC_ERROR


def test_page_has_demo_buttons_wired_to_endpoints():
    page = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    assert 'id="demoVideoBtn"' in page and 'id="demoImageBtn"' in page
    assert "fetch(`${API_BASE}/api/demo/${kind}${isDebug ? '?debug=true' : ''}`)" in page
    assert "displayVideoOnlyResults(data, isDebug)" in page and "displayResults(data, null, isDebug)" in page
    assert "The respiratory-rate estimate is validated for paced breathing only." in page
