# Deployment (optional)

**Recommendation:** prefer the [local demo](LOCAL_DEMO.md). Deploy a public copy only if a live link is really needed, and read the risks below first.

## What the app needs
- **Memory: at least 2 GB of RAM.** MediaPipe, OpenCV, scikit-learn and xgboost are loaded together; one video analysis can briefly use more than 1 GB. **Free hosts that offer 512 MB are not suitable**: the app will be killed for running out of memory.
- **CPU and time:** a 30-60 s video takes roughly 10-60 s of CPU time on 1-2 cores. The server must allow long requests (the image uses a 300 s timeout).
- **Disk:** about 2 GB for the image. Uploads are written to the system temp folder and deleted after each analysis; nothing else is written.

## Free option: static demo (GitHub Pages or any static host)
A static host cannot run Python, so it cannot analyse uploads. Instead, `docs/` holds a server-free copy of the dashboard:
- `python build_static_demo.py` runs the real app once, locally, on the two synthetic sample files and saves its JSON responses in `docs/static_api/`.
- `docs/index.html` is the normal dashboard plus a small script that answers the page's API calls from those files. A banner says it is a static demo; uploads show a message pointing to the full app.
- **Publish on GitHub Pages:** repository **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main`, folder `/docs` → Save**. The site appears at `https://<user>.github.io/<repo>/` after a minute or two.
- Re-run `python build_static_demo.py` and commit `docs/` whenever the app or the page changes.

## Build and run with Docker (any Docker host)
```bash
docker build -t thermal-vital-signs .
docker run --rm -p 8000:8000 --memory=2g thermal-vital-signs
```
Open http://localhost:8000. The health check is `GET /health`.

The container runs `gunicorn` with **one worker** (two threads) and a **300 s timeout** on the port given by `PORT`.

### Environment variables
| Variable | Default | Meaning |
|--|--|--|
| `PORT` | `8000` | Port gunicorn listens on |
| `MAX_UPLOAD_MB` | `100` | Largest accepted upload; larger requests get HTTP 413 |
| `ALLOWED_ORIGINS` | *(empty)* | Comma-separated origins allowed to call the API from other sites. Empty = same origin only (the dashboard served by the app itself) |
| `FLASK_DEBUG` | *(unset)* | Only for `python app.py` on your own machine. Never set it on a public server |

No secrets or API keys are needed.

## What the app does to be safe in public
- Debug mode is off; errors return a generic message (details go to the server log only).
- Uploads limited to 100 MB and to image/video file types.
- Each upload is saved under a random name in a temporary folder and deleted when the analysis finishes, including on errors. Nothing is stored.
- The "Thermal Videos" dataset control and its endpoints are disabled when the dataset folder is absent (it is not in the repository or the image).
- Only the benchmark chart images are served from `result/`; no CORS headers unless `ALLOWED_ORIGINS` is set.
- The page shows: "Research prototype. Do not upload videos of people without their consent. Uploaded files are processed in temporary storage and deleted after analysis. Not a medical device."

## Risks of a public upload page
- **Privacy:** visitors may upload videos of themselves or of other people. The app deletes them after analysis, but the host's infrastructure (proxies, logs, crash dumps) is outside your control. Do not advertise it for uploading real people's videos; point visitors to the synthetic samples.
- **Misuse of results:** visitors may read the numbers as medical measurements. The respiratory rate is validated only for paced breathing (8-24 breaths/min, recorded conditions); the temperatures are approximate. Keep the badge, labels and notice visible.
- **Cost and abuse:** anyone can send large or many files. The upload limit and one-worker setup cap the damage, but a busy page will be slow. There is no login or rate limit.
- **Availability:** free tiers usually sleep when idle; the first visit after a pause can take a minute.

## Example: Hugging Face Spaces (Docker)
A Docker Space runs this Dockerfile unchanged, but Docker Spaces may need paid hardware (check the current pricing; only static Spaces were free when this was written). For a free link, use the static demo above. Steps:
1. Create a Hugging Face account and a new **Space**: SDK **Docker**, template **Blank**, hardware **CPU basic (free)**, visibility **Public**.
2. The Space's `README.md` must start with this header (the Space reads its settings from it):
   ```yaml
   ---
   title: Thermal Vital Signs
   emoji: 🌡️
   colorFrom: red
   colorTo: purple
   sdk: docker
   app_port: 8000
   pinned: false
   ---
   ```
3. Push this repository's files to the Space's git repository (use a Hugging Face **access token with write permission** as the password), or upload them in the Space's **Files** tab.
4. The Space builds the image (about 5-10 minutes) and shows the dashboard at `https://huggingface.co/spaces/<user>/<space-name>`.
