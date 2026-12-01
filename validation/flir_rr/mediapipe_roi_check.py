"""Step 1: MediaPipe FaceMesh detection rate + nasal ROI at analysis-window midpoint, per clip."""
import sys, os, json, zipfile, shutil, cv2, numpy as np
proj, zipdir, work, out = sys.argv[1:5]
sys.path.insert(0, proj)
import respiratory_rate as rr, mediapipe as mp
prev = json.load(open(os.path.join(out, "rr_results.json")))
os.makedirs(work, exist_ok=True); os.makedirs(os.path.join(out, "frames_mp"), exist_ok=True)
resfile = os.path.join(out, "mediapipe_detection.json")
res = json.load(open(resfile)) if os.path.exists(resfile) else {}
for z in sorted(f for f in os.listdir(zipdir) if f.startswith("datasett-") and f.endswith(".zip")):
    with zipfile.ZipFile(os.path.join(zipdir, z)) as zf:
        for m in sorted(n for n in zf.namelist() if n.lower().endswith(".mp4")):
            name = os.path.basename(m)
            if name in res: continue
            dst = os.path.join(work, name)
            with zf.open(m) as s, open(dst, "wb") as d: shutil.copyfileobj(s, d, 1 << 22)
            a, b = prev[name]["analysis_window_s"]; tmid = (a + b) / 2
            fm = mp.solutions.face_mesh.FaceMesh(static_image_mode=False, max_num_faces=1, refine_landmarks=True,
                                                 min_detection_confidence=0.3, min_tracking_confidence=0.3)
            cap = cv2.VideoCapture(dst); H = int(cap.get(4)); W = int(cap.get(3))
            n = det = 0; mid_saved = False; mid_info = None
            while True:
                ok, f = cap.read()
                if not ok: break
                t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                r = fm.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
                roi = rr._get_nasal_roi_mediapipe(None, r, H, W)
                n += 1; det += roi is not None
                if not mid_saved and t >= tmid:
                    o = f.copy()
                    if roi:
                        cx, cy, hw, hh = roi
                        lm = r.multi_face_landmarks[0].landmark
                        for p in lm[::4]: cv2.circle(o, (int(p.x * W), int(p.y * H)), 3, (255, 255, 255), -1)
                        cv2.rectangle(o, (cx - hw, cy - hh), (cx + hw, cy + hh), (0, 0, 0), 12)
                        cv2.rectangle(o, (cx - hw, cy - hh), (cx + hw, cy + hh), (255, 255, 255), 5)
                    else:
                        cv2.putText(o, "NO FACE", (60, H // 2), cv2.FONT_HERSHEY_SIMPLEX, 5, (0, 0, 0), 25)
                        cv2.putText(o, "NO FACE", (60, H // 2), cv2.FONT_HERSHEY_SIMPLEX, 5, (255, 255, 255), 8)
                    cv2.imwrite(os.path.join(out, "frames_mp", name[:-4] + "_mproi.jpg"), o, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    mid_saved = True; mid_info = list(roi) if roi else None
            cap.release(); fm.close(); os.remove(dst)
            res[name] = {"frames": n, "frames_face_detected": det, "detection_rate": round(det / max(n, 1), 3), "mid_roi": mid_info}
            json.dump(res, open(resfile, "w"), indent=1)
            print(name, res[name], flush=True)
