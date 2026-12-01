"""
build_static_demo.py -- build a server-free demo of the dashboard into docs/ (for GitHub Pages or any
static host).

The real app (app.py) is run once, here, through Flask's test client on the two SYNTHETIC sample files
(sample_thermal_video.mp4, sample_thermal_image.png; no real person). Its JSON responses are saved under
docs/static_api/, and docs/index.html is the normal dashboard plus a small script that answers the
page's API calls from those files. Uploading your own files needs the full app (see LOCAL_DEMO.md).

Usage:  python build_static_demo.py [--repo-url URL]
Charts: models/tuning_*.png are copied; the benchmark charts are copied from result/ when present (that
folder is local-only); otherwise any copies already in docs/result/ are kept.
"""
import argparse
import json
import os
import re
import shutil
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(BASE_DIR, "docs")
sys.path.insert(0, BASE_DIR)

# page request -> file name under docs/static_api/ (everything else under /api/ gets an explanatory error)
STATIC_API = {
    "/api/demo/video": "demo_video",
    "/api/demo/video?debug=true": "demo_video_debug",
    "/api/demo/image": "demo_image",
    "/api/demo/image?debug=true": "demo_image_debug",
    "/api/model/metrics": "model_metrics",
    "/api/model/tuning": "model_tuning",
    "/api/benchmark/history": "benchmark_history",
}
MODEL_IMAGES = ["tuning_mae_bar.png", "tuning_pred_vs_ref.png"]
RESULT_CHART = re.compile(r"^(confusion_matrix_[a-z0-9_]+|f1_score_comparison)\.png$")

UPLOAD_MSG = ("This is a static demo with precomputed results, so it cannot analyse uploaded files. "
              "Use the \\\"Run demo\\\" buttons, or run the full app locally (see LOCAL_DEMO.md in the "
              "GitHub repository).")

BANNER = '''        <div id="staticDemoBanner" role="note" style="border:1px solid #4a90d9; background:rgba(74,144,217,0.12); color:#cfe3ff; border-radius:6px; padding:10px 14px; margin-bottom:16px;">
            <strong>Static demo.</strong> This page has no server: the "Run demo" results were computed in advance by the real app on synthetic data (no real person). To analyse your own files, run the full app from the <a href="{repo}" style="color:#9cc9ff;">GitHub repository</a> (see LOCAL_DEMO.md).
        </div>

'''

SHIM = '''    <script>
        // STATIC DEMO (no server): answer the dashboard's API calls from precomputed JSON files
        // written by build_static_demo.py. Uploads and the dataset list get an explanatory error.
        (function () {
            const realFetch = window.fetch.bind(window);
            const MAP = %(map)s;
            const MSG = "%(msg)s";
            window.fetch = function (input, init) {
                const url = typeof input === 'string' ? input : input.url;
                if (url.startsWith('/api/')) {
                    if (MAP[url]) return realFetch('static_api/' + MAP[url] + '.json');
                    const status = url === '/api/dataset/videos' ? 404 : 501;
                    return Promise.resolve(new Response(JSON.stringify({ error: MSG }),
                        { status: status, headers: { 'Content-Type': 'application/json' } }));
                }
                return realFetch(input, init);
            };
        })();
    </script>
'''

# (old, new, expected count) edits that make the page work from a sub-path such as /thermal-vital-signs/
PATH_EDITS = [
    ('src="/models/', 'src="models/', 2),
    ('href="/models/', 'href="models/', 2),
    ('src="/result/', 'src="result/', 2),
    ("imgElem.src = `/${imgPath}", "imgElem.src = `${imgPath}", 1),
]


def build(repo_url):
    import app as A
    A._demo_cache.clear()
    client = A.app.test_client()

    api_dir = os.path.join(DOCS, "static_api")
    os.makedirs(api_dir, exist_ok=True)
    sizes = {}
    for url, name in STATIC_API.items():
        r = client.get(url)
        if r.status_code != 200:
            raise SystemExit(f"{url} returned {r.status_code}: {r.get_data(as_text=True)[:200]}")
        path = os.path.join(api_dir, name + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(r.get_json(), f, separators=(",", ":"))
        sizes[name] = os.path.getsize(path)

    os.makedirs(os.path.join(DOCS, "models"), exist_ok=True)
    for fn in MODEL_IMAGES:
        shutil.copyfile(os.path.join(BASE_DIR, "models", fn), os.path.join(DOCS, "models", fn))
    src_result = os.path.join(BASE_DIR, "result")
    if os.path.isdir(src_result):
        os.makedirs(os.path.join(DOCS, "result"), exist_ok=True)
        for fn in sorted(os.listdir(src_result)):
            if RESULT_CHART.match(fn):
                shutil.copyfile(os.path.join(src_result, fn), os.path.join(DOCS, "result", fn))

    with open(os.path.join(BASE_DIR, "index.html"), encoding="utf-8") as f:
        page = f.read()
    for old, new, n in PATH_EDITS:
        if page.count(old) != n:
            raise SystemExit(f"expected {n} x {old!r} in index.html, found {page.count(old)}")
        page = page.replace(old, new)
    marker = '        <div id="demoPanel"'
    if page.count(marker) != 1:
        raise SystemExit("demo panel not found in index.html")
    page = page.replace(marker, BANNER.format(repo=repo_url) + marker)
    script_marker = "    <script>\n        // Same origin as the page"
    if page.count(script_marker) != 1:
        raise SystemExit("main script not found in index.html")
    shim = SHIM % {"map": json.dumps(STATIC_API), "msg": UPLOAD_MSG}
    page = page.replace(script_marker, shim + script_marker)
    page = page.replace("<title>", "<title>Static demo: ", 1)
    with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    open(os.path.join(DOCS, ".nojekyll"), "w").close()       # serve files as-is on GitHub Pages
    return sizes


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-url", default="https://github.com/Sharbin33/thermal-vital-signs")
    sizes = build(ap.parse_args().repo_url)
    for k, v in sizes.items():
        print(f"docs/static_api/{k}.json  {v / 1024:.0f} KB")
    print("built docs/ (open docs/index.html through a web server, e.g. python -m http.server -d docs)")
