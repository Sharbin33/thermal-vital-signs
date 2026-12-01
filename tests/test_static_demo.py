"""The static (server-free) demo in docs/ must match the app and load only files that exist."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
sys.path.insert(0, ROOT)
import build_static_demo as B  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(DOCS, "index.html")),
                                reason="static demo not built (python build_static_demo.py)")


def _page():
    with open(os.path.join(DOCS, "index.html"), encoding="utf-8") as f:
        return f.read()


def test_every_static_api_file_exists_and_parses():
    for name in B.STATIC_API.values():
        with open(os.path.join(DOCS, "static_api", name + ".json"), encoding="utf-8") as f:
            assert isinstance(json.load(f), (dict, list)), name


def test_page_has_banner_shim_and_no_absolute_paths():
    page = _page()
    assert 'id="staticDemoBanner"' in page and "window.fetch = function" in page
    assert not re.search(r'(src|href)="/(models|result)/', page)
    assert "imgElem.src = `/${" not in page
    assert "http://127.0.0.1" not in page.replace("http://127.0.0.1:5051) and when deployed", "")


def test_page_requests_are_all_covered():
    """Every GET the dashboard sends to /api/ is either mapped to a file or deliberately refused."""
    page = _page()
    paths = set(re.findall(r"fetch\(`\$\{API_BASE\}(/api/[a-z/]+)", page))
    mapped = {u.split("?")[0] for u in B.STATIC_API}
    refused = {"/api/dataset/videos", "/api/dataset/analyze/", "/api/analyze/video", "/api/demo/"}
    assert paths, "no fetch calls found"
    for p in paths:
        assert p in mapped or p in refused, p


def test_local_assets_exist():
    page = _page()
    for rel in set(re.findall(r'(?:src|href)="((?:models|result)/[^"?]+)"', page)):
        assert os.path.exists(os.path.join(DOCS, rel)), rel


def test_static_results_match_rr_wording_and_status_rules():
    with open(os.path.join(ROOT, "rr_primary_status.json"), encoding="utf-8") as f:
        st = json.load(f)
    with open(os.path.join(DOCS, "static_api", "demo_video.json"), encoding="utf-8") as f:
        v = json.load(f)
    assert v["demo"] is True and v["is_synthetic"] is True
    assert v["rr_badge"] == st["badge"] and v["rr_status_label"] == st["status_label"]
    assert v["status_flags"]["rr_flag"] == "not_used"
    with open(os.path.join(DOCS, "static_api", "demo_image_debug.json"), encoding="utf-8") as f:
        im = json.load(f)
    assert set(im["images"]) >= {"original_thermal", "inner_canthus_mask"}


def test_static_files_contain_no_local_paths_or_participant_media():
    for dirpath, _, files in os.walk(DOCS):
        for fn in files:
            assert not fn.lower().endswith((".mp4", ".avi", ".mov", ".jpg", ".jpeg")), fn
            if fn.endswith((".json", ".html")):
                with open(os.path.join(dirpath, fn), encoding="utf-8") as f:
                    text = f.read()
                assert not re.search(r"[A-Za-z]:\\\\Users|/home/|C:/Users", text), fn
