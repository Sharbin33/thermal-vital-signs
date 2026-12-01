"""RR re-run (MediaPipe + palette LUT). One clip extracted at a time from the zips, then deleted."""
import sys, os, json, zipfile, shutil, numpy as np
proj, zipdir, work, out = sys.argv[1:5]
sys.path.insert(0, proj)
import respiratory_rate as rr
os.makedirs(work, exist_ok=True); sigdir = os.path.join(out, "signals_v2"); os.makedirs(sigdir, exist_ok=True)
resfile = os.path.join(out, "rr_results_v2.json")
results = json.load(open(resfile)) if os.path.exists(resfile) else {}
for z in sorted(f for f in os.listdir(zipdir) if f.startswith("datasett-") and f.endswith(".zip")):
    with zipfile.ZipFile(os.path.join(zipdir, z)) as zf:
        for m in sorted(n for n in zf.namelist() if n.lower().endswith(".mp4")):
            name = os.path.basename(m)
            if name in results: continue
            dst = os.path.join(work, name)
            with zf.open(m) as s, open(dst, "wb") as d: shutil.copyfileobj(s, d, 1 << 22)
            r = rr.estimate_respiratory_rate(dst, debug=True)
            dbg = r.pop("debug", {})
            if "raw_signal" in dbg:
                np.savez_compressed(os.path.join(sigdir, name[:-4] + ".npz"),
                    lut_raw=np.array(dbg["raw_signal"]), gray_raw=np.array(dbg.get("gray_signal_same_roi", [])),
                    filtered=np.array(dbg["filtered_signal"]), peaks=np.array(dbg["peaks_indices"]),
                    fps=r["analysis_fps_resampled"], t0=dbg.get("grid_t0", 0.0))
            os.remove(dst)
            results[name] = r
            json.dump(results, open(resfile, "w"), indent=1, default=str)
            print(name, r.get("respiratory_rate_bpm"), r.get("confidence"), r.get("intensity_mode"), r.get("mediapipe_detection_rate"), r.get("error"), flush=True)
