"""Public-use hardening of the Flask app: upload limit, temp-file deletion, optional dataset endpoints,
no internal error details, same-origin only, whitelisted static files, visible notice."""
import io
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app as A  # noqa: E402

IMAGE = os.path.join(ROOT, "sample_thermal_image.png")
VIDEO = os.path.join(ROOT, "sample_thermal_video.mp4")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "UPLOAD_FOLDER", str(tmp_path))
    A.app.config["TESTING"] = False          # exercise the real error handlers
    return A.app.test_client()


def _post(client, url, field, data, name):
    return client.post(url, data={field: (io.BytesIO(data), name)}, content_type="multipart/form-data")


def test_debug_mode_off_and_health(client):
    assert A.app.debug is False
    r = client.get("/health")
    assert r.status_code == 200 and r.get_json()["status"] == "ok"


def test_upload_size_limit(client, monkeypatch):
    monkeypatch.setitem(A.app.config, "MAX_CONTENT_LENGTH", 1024)
    r = _post(client, "/api/analyze/video", "video", b"x" * 4096, "big.mp4")
    assert r.status_code == 413
    assert "too large" in r.get_json()["error"].lower()


def test_default_upload_limit_is_100_mb():
    assert A.app.config["MAX_CONTENT_LENGTH"] == 100 * 1024 * 1024


def test_disallowed_file_types_rejected(client, tmp_path):
    assert _post(client, "/api/analyze", "image", b"abc", "x.exe").status_code == 400
    assert _post(client, "/api/analyze/video", "video", b"abc", "x.txt").status_code == 400
    assert os.listdir(tmp_path) == []


@pytest.mark.skipif(not os.path.exists(IMAGE), reason="synthetic sample image missing")
def test_image_upload_deleted_after_analysis(client, tmp_path):
    with open(IMAGE, "rb") as f:
        r = _post(client, "/api/analyze", "image", f.read(), "sample.png")
    assert r.status_code == 200 and r.get_json()["face_neck_temp_c"] is not None
    assert os.listdir(tmp_path) == []                       # nothing persisted
    assert not [f for f in os.listdir(ROOT) if f == "result_sample.png"]


def test_upload_deleted_and_no_details_on_error(client, tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret internal detail /home/user/x.py line 42")
    monkeypatch.setattr(A, "analyze_single_image", boom)
    monkeypatch.setattr(A, "analyze_video_file", boom)
    for url, field, name in [("/api/analyze", "image", "a.png"), ("/api/analyze/video", "video", "a.mp4")]:
        r = _post(client, url, field, b"\x00" * 100, name)
        assert r.status_code == 500
        body = r.get_data(as_text=True)
        assert "secret internal detail" not in body and "Traceback" not in body
        assert r.get_json()["error"] == A.GENERIC_ERROR
        assert os.listdir(tmp_path) == []                   # deleted even on errors


def test_video_upload_deleted_after_analysis(client, tmp_path, monkeypatch):
    seen = {}

    def fake(path, filename, debug_flag=False):
        seen["existed"] = os.path.exists(path) and os.path.dirname(path) == str(tmp_path)
        return {"ok": True}
    monkeypatch.setattr(A, "analyze_video_file", fake)
    r = _post(client, "/api/analyze/video", "video", b"\x00" * 100, "clip.mp4")
    assert r.status_code == 200 and seen["existed"]
    assert os.listdir(tmp_path) == []


def test_dataset_endpoints_disabled_without_dataset(client, monkeypatch, tmp_path):
    monkeypatch.setattr(A, "DATASET_DIR", str(tmp_path / "no_such_dataset"))
    assert client.get("/api/dataset/videos").status_code == 404
    assert client.post("/api/dataset/analyze/1.0.mp4").status_code == 404
    page = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    assert "if (resp.status === 404)" in page and "getElementById('datasetRow').style.display = 'none'" in page


def test_no_cors_headers_by_default(client):
    r = client.get("/api/rr/status", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in r.headers


def test_result_route_serves_only_benchmark_charts(client):
    for bad in ["rr_final_subject_key.json", "rr_v2_diag/x.png", "../app.py", "Screenshot 1.png"]:
        assert client.get(f"/result/{bad}").status_code == 404


def test_page_notice_and_same_origin_api():
    page = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    assert ("Research prototype.</strong> Do not upload videos of people without their consent. Uploaded files are "
            "processed in temporary storage and deleted after analysis. Not a medical device.") in page
    assert "const API_BASE = '';" in page and "http://127.0.0.1:5051'" not in page


def test_rr_wording_unchanged(client):
    st = client.get("/api/rr/status").get_json()
    assert st["badge"] == "Validated for paced breathing only"
    assert [t["verdict"] for t in st["tests"]] == ["FAIL", "PASS"]
