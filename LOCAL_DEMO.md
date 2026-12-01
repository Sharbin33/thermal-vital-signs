# Local demo (laptop)

The most reliable way to demo the dashboard (for a viva, a presentation or a screen recording) is to run it on your own laptop. Nothing is uploaded anywhere; files are analysed in a temporary folder and deleted straight away.

## 1. One-time setup
Requirements: Python **3.10** (64-bit), Git, about 2 GB of free disk space and 4 GB of RAM.

```bash
git clone https://github.com/Sharbin33/thermal-vital-signs.git
cd thermal-vital-signs
python -m venv .venv
```

Activate the virtual environment:
- Windows (PowerShell): `.venv\Scripts\Activate.ps1`
- Windows (Git Bash): `source .venv/Scripts/activate`
- macOS / Linux: `source .venv/bin/activate`

Then install the pinned packages (this takes a few minutes the first time):

```bash
pip install -r requirements.txt
```

Optional check that everything works: `python -m pytest -q` (two tests are skipped because they need a private image folder).

## 2. Start the dashboard
```bash
python app.py
```

Open **http://127.0.0.1:5051** in a browser. Stop the server with `Ctrl+C`.

(On Linux/macOS you can also run the production server: `gunicorn --workers 1 --timeout 300 --bind 127.0.0.1:5051 app:app`.)

## 3. What to show
**Quickest:** click **Run demo video** or **Run demo image** in the "Try the demo" panel at the top of the page. These run the full analysis on the two synthetic files below, with nothing to upload. The first video run takes up to a minute; after that the result is cached and appears almost instantly.

To demo the upload flow instead, use only the two synthetic files that come with the repository. They contain no real person.

| File | What it is |
|--|--|
| `sample_thermal_video.mp4` | 30 s synthetic thermal "face" (an oval) with a nostril region that oscillates at 15 breaths/min |
| `sample_thermal_image.png` | A single still of the same synthetic scene |

**Video:** drag `sample_thermal_video.mp4` onto the **VIDEO** box (or click it to browse), then click **Analyze Inputs**. Analysis takes roughly 10-60 seconds.

What the results should show:
- **Temperature cards:** face/neck, forehead and inner-canthus estimates (about 37.4 °C for the sample) and the fever status.
- **Respiratory Rate card:**
  - the badge **"Synthetic Test"** for the sample video (for a real recording it reads **"Validated for paced breathing only"**);
  - a breaths-per-minute value from the preregistered spectral-peak estimator;
  - the status label and intended-use text: validated only for paced breathing at 8-24 breaths/min under the recorded conditions; spontaneous breathing is not validated; research use only, not a medical device.
- **Status flags:** based on temperature only. Respiratory rate is shown but never used in the status.
- **Breathing signal and method comparison:** the filtered signal and the four signal-processing methods.

**Image:** drag `sample_thermal_image.png` onto the **IMAGE** box and click **Analyze Inputs** to see the temperature analysis of a still. Tick **Show Pipeline Debug View** first to see the masks and the region table.

## 4. What NOT to show in a demo
- [ ] File names containing participant names (rename recordings to subject IDs such as `S36_paced_16.mp4` before showing them, or better, use only the synthetic samples).
- [ ] The **Pipeline Debug View** (masks, "face on white background") on recordings of real participants.
- [ ] Anything from the private folders: `private/`, `result/` (contact sheets, diagnostic frames), the dataset folders, hand-count sheets, consent forms.
- [ ] Real participants' videos or faces in slides or screen recordings without their consent.
- [ ] Any claim that the respiratory-rate value is validated for normal (spontaneous) breathing, or that the tool is a medical device.
