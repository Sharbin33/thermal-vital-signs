"""Batch RR over FLIR dataset zips: one clip extracted at a time, then deleted."""
import sys, os, json, zipfile, shutil, cv2, numpy as np
proj, zipdir, work, out = sys.argv[1:5]
sys.path.insert(0, proj)
import respiratory_rate as rr
os.makedirs(work, exist_ok=True); os.makedirs(os.path.join(out, "frames"), exist_ok=True)
resfile = os.path.join(out, "rr_results.json")
results = json.load(open(resfile)) if os.path.exists(resfile) else {}
zips = sorted(f for f in os.listdir(zipdir) if f.startswith("datasett-") and f.endswith(".zip"))
for z in zips:
    with zipfile.ZipFile(os.path.join(zipdir, z)) as zf:
        for m in sorted(n for n in zf.namelist() if n.lower().endswith(".mp4")):
            name = os.path.basename(m)
            if name in results: continue
            dst = os.path.join(work, name)
            with zf.open(m) as s, open(dst, "wb") as d: shutil.copyfileobj(s, d, 1 << 22)
            r = rr.estimate_respiratory_rate(dst, debug=True)
            dbg = r.pop("debug", {})
            r["peak_times_seconds"] = [round(x, 2) for x in dbg.get("peak_times_seconds", [])]
            if "filtered_signal" in dbg:
                fs = np.array(dbg["filtered_signal"]); n = len(fs)
                # spectral cross-check: dominant freq of filtered signal (bpm)
                if n > 16:
                    spec = np.abs(np.fft.rfft(fs * np.hanning(n))); fr = np.fft.rfftfreq(n, 1 / r["analysis_fps_resampled"])
                    band = (fr >= 0.1) & (fr <= 0.5)
                    r["fft_peak_bpm"] = round(float(fr[band][np.argmax(spec[band])] * 60), 1)
            # representative frame: 50% of analysed window (i.e. after any freeze)
            a, b = r.get("analysis_window_s") or [0, r.get("duration_seconds", 0)]
            cap = cv2.VideoCapture(dst); cap.set(cv2.CAP_PROP_POS_MSEC, (a + b) / 2 * 1000)
            ok, f = cap.read(); cap.release()
            if ok:
                cv2.imwrite(os.path.join(out, "frames", name[:-4] + "_mid.jpg"), f, [cv2.IMWRITE_JPEG_QUALITY, 90])
                roi = (r.get("roi_at_segment_midpoint") or {}).get("roi_cx_cy_halfw_halfh")
                if roi:
                    cx, cy, hw, hh = roi; o = f.copy()
                    cv2.rectangle(o, (cx - hw, cy - hh), (cx + hw, cy + hh), (255, 255, 255), 8)
                    cv2.rectangle(o, (cx - hw, cy - hh), (cx + hw, cy + hh), (0, 0, 0), 3)
                    cv2.imwrite(os.path.join(out, "frames", name[:-4] + "_roi.jpg"), o, [cv2.IMWRITE_JPEG_QUALITY, 85])
            os.remove(dst)
            results[name] = r
            json.dump(results, open(resfile, "w"), indent=1, default=str)
            print(name, r.get("respiratory_rate_bpm"), r.get("fft_peak_bpm"), r.get("confidence"), r.get("freeze_spans"), r.get("error"), flush=True)
