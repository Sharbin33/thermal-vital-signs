"""Detached overnight driver: RR v2 batch (resumes from rr_results_v2.json) -> finalize.py.
SUMMARY.md always reflects the state: RUNNING / COMPLETED + verdict / FAILED."""
import sys, os, json, subprocess, datetime, traceback, ctypes
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # project folder (no user path in the file)

PROJ = _PROJECT_ROOT
OUT = os.path.join(PROJ, "result", "flir_dataset_validation")
RUN = os.path.join(OUT, "run")
ZIPDIR = os.path.join(os.path.expanduser("~"), 'Desktop', 'new dataset')
WORK = os.path.join(os.environ.get("TEMP", RUN), "flir_rr_work")
LOG = os.path.join(RUN, "overnight.log")
SUMMARY = os.path.join(OUT, "SUMMARY.md")
PY = sys.executable


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


def summary(text):
    open(SUMMARY, "w", encoding="utf-8").write(text + "\n")


def n_done():
    p = os.path.join(OUT, "rr_results_v2.json")
    return len(json.load(open(p))) if os.path.exists(p) else 0


def main():
    # keep the machine from idle-sleeping while this process lives (auto-reverts on exit)
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:
        pass
    started = datetime.datetime.now()
    summary(f"**JOB RUNNING — NOT COMPLETED** (started {started:%Y-%m-%d %H:%M}). "
            f"If you still see this line, the job did not finish — check run/overnight.log.")
    log(f"start; {n_done()}/24 clips already done; python={PY}")
    with open(LOG, "a", encoding="utf-8") as lf:
        for attempt in (1, 2):
            rc = subprocess.call([PY, "-I", os.path.join(RUN, "batch_rr2.py"), PROJ, ZIPDIR, WORK, OUT],
                                 cwd=PROJ, stdout=lf, stderr=subprocess.STDOUT)
            log(f"batch attempt {attempt} exit code {rc}; {n_done()}/24 clips done")
            if rc == 0 and n_done() >= 24:
                break
    if n_done() < 24:
        raise RuntimeError(f"batch incomplete: only {n_done()}/24 clips processed")
    log("running finalize (500 noise trials)")
    with open(LOG, "a", encoding="utf-8") as lf:
        rc = subprocess.call([PY, os.path.join(RUN, "finalize.py"), PROJ, OUT, "500"],
                             cwd=PROJ, stdout=lf, stderr=subprocess.STDOUT)
    if rc != 0:
        raise RuntimeError(f"finalize.py exit code {rc}")
    log(f"DONE in {(datetime.datetime.now() - started).total_seconds() / 60:.1f} min")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("FAILED: " + traceback.format_exc())
        summary(f"**JOB FAILED — NO VERDICT** ({datetime.datetime.now():%Y-%m-%d %H:%M}): {e}. "
                f"Partial results: {n_done()}/24 clips in rr_results_v2.json. See run/overnight.log.")
