"""
run_confirm_v2.py -- the ONE confirmatory run on the confirmatory_v2 set (S36-S46).
Rules: PREREGISTRATION_RR_V2_CONFIRM.md, frozen at git tag rr-v2-confirm-frozen.

Primary estimator: v1 EXACTLY as at tag rr-final-frozen-v2. The code is taken from that tag with
`git show` into a temporary folder and imported from there (rr_primary.py, respiratory_rate.py,
thermal_palette.py, validation/flir_rr/diag_extract.py, validation/flir_rr/diag_analyze.py);
the script checks every loaded module came from that folder. No other estimator affects the verdict.

  python validation/confirmatory_v2/run_confirm_v2.py            # real run (refuses unless APPROVED)
  python validation/confirmatory_v2/run_confirm_v2.py --dry-run-dev OUTDIR
        code check on DEVELOPMENT series only (no confirmatory_v2 file is opened); not a result.

Refuses to run if: criteria status != "APPROVED"; manifest SHA-256 differs from the preregistered
one; RUN_LOCK exists; any file's SHA-256 differs from the manifest.
"""
import os, sys, csv, json, math, hashlib, argparse, datetime, subprocess, tempfile, shutil
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(os.path.expanduser("~"), 'Desktop', 'Experiment validate dataset')
OUT = os.path.join(PROJ, "result", "rr_v2_confirmatory")
MANIFEST = os.path.join(HERE, "dataset_manifest_confirmatory_v2.csv")
CRITERIA = os.path.join(HERE, "criteria_confirm_v2.json")
PRIVATE_KEY = os.path.join(PROJ, "private", "participant_key_confirmatory_v2.json")
V1_TAG = "rr-final-frozen-v2"
V1_FILES = ["rr_primary.py", "respiratory_rate.py", "thermal_palette.py",
            "validation/flir_rr/diag_extract.py", "validation/flir_rr/diag_analyze.py"]
RESEARCHER = "S45"
LOW_FPS = 6.0
RATES = (8, 12, 16, 20, 24)
FFMPEG_CMD = ["ffmpeg", "-hide_banner", "-nostdin", "-i", "{IN}", "-map", "0:v:0", "-c:v", "libx264",
              "-qp", "0", "-preset", "veryslow", "-pix_fmt", "yuv420p", "-fps_mode", "passthrough",
              "-an", "-map_metadata", "0", "{OUT}"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def load_v1_from_tag():
    tmp = tempfile.mkdtemp(prefix="v1_frozen_")
    for p in V1_FILES:
        src = subprocess.run(["git", "-C", PROJ, "show", f"{V1_TAG}:{p}"], capture_output=True, check=True).stdout
        open(os.path.join(tmp, os.path.basename(p)), "wb").write(src)
    sys.path.insert(0, tmp)
    argv = sys.argv; sys.argv = ["x", tmp, "", "", ""]          # diag_* parse argv; proj -> tag folder
    import respiratory_rate, thermal_palette, rr_primary, diag_extract, diag_analyze
    sys.argv = argv
    mods = dict(rr=respiratory_rate, tp=thermal_palette, P=rr_primary, de=diag_extract, dg=diag_analyze)
    for name, m in mods.items():
        assert os.path.dirname(os.path.abspath(m.__file__)) == os.path.abspath(tmp), f"{name} not loaded from tag"
    return mods, tmp


def octave(est, lab):
    if est is None or not lab:
        return False
    r = est / lab
    return abs(r - 2.0) <= 0.2 or abs(r - 0.5) <= 0.05          # +-10 % of 2x or 0.5x (v1 rule)


def decodable(path):
    import cv2
    cap = cv2.VideoCapture(path); ok, fr = cap.read(); cap.release()
    return bool(ok and fr is not None)


def convert_av1(src, dst):
    cmd = [c.replace("{IN}", src).replace("{OUT}", dst) for c in FFMPEG_CMD]
    ver = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    subprocess.run(cmd, check=True, capture_output=True)
    return " ".join(cmd), ver


# ----------------------------------------------------------------- analysis (shared with dry run)
def summarise(rows, C):
    paced = [r for r in rows if r["condition"] == "paced"]

    def block(sel):
        n = len(sel); got = [r for r in sel if r["est"] is not None]
        e = np.array([r["est"] - r["label"] for r in got]) if got else np.array([])
        by = {}
        for g in RATES:
            q = [r for r in sel if r["label"] == g]
            if q:
                qg = [r for r in q if r["est"] is not None]
                by[str(g)] = {"n": len(q), "within_2": sum(abs(r["est"] - g) <= 2 for r in qg),
                              "MAE": float(np.mean([abs(r["est"] - g) for r in qg])) if qg else None,
                              "median_est": float(np.median([r["est"] for r in qg])) if qg else None}
        return {"n": n, "n_reading": len(got), "MAE": float(np.mean(np.abs(e))) if got else None,
                "bias": float(e.mean()) if got else None,
                "LoA": [float(e.mean() - 1.96 * e.std(ddof=1)), float(e.mean() + 1.96 * e.std(ddof=1))] if len(got) > 2 else None,
                "within_2_own": sum(abs(r["est"] - r["label"]) <= 2 for r in got),
                "within_2_other_rate": sum(any(abs(r["est"] - g) <= 2 for g in RATES if g != r["label"]) for r in got),
                "octave_errors": sum(octave(r["est"], r["label"]) for r in got), "by_rate": by}

    res = {"paced_all": block(paced)}
    P = res["paced_all"]; c = C["criteria"]
    min_read = math.ceil(c["min_reading_share_for_C1_C3"] * P["n"])
    v = {}
    v["C1"] = "NOT_EVALUABLE" if P["n_reading"] < min_read else ("PASS" if P["MAE"] <= c["C1_paced_MAE_max_bpm"] else "FAIL")
    need_all = math.ceil(c["C2_min_share_all"] * P["n"])
    g20, g24 = P["by_rate"].get("20"), P["by_rate"].get("24")
    if not g20 or not g24:
        v["C2"] = "NOT_EVALUABLE"
    else:
        ok = (P["within_2_own"] >= need_all and g20["within_2"] >= math.ceil(c["C2_min_share_20_and_24_each"] * g20["n"])
              and g24["within_2"] >= math.ceil(c["C2_min_share_20_and_24_each"] * g24["n"]))
        v["C2"] = "PASS" if ok else "FAIL"
    v["C3"] = ("NOT_EVALUABLE" if P["n_reading"] < min_read else
               ("PASS" if P["octave_errors"] <= c["C3_max_octave_share"] * P["n"] else "FAIL"))
    vals = [v["C1"], v["C2"], v["C3"]]
    v["overall"] = ("INCOMPLETE" if "NOT_EVALUABLE" in vals else "PASS" if all(x == "PASS" for x in vals)
                    else "FAIL" if all(x == "FAIL" for x in vals) else "MIXED")
    v["thresholds_used"] = {"C1_MAE_max": c["C1_paced_MAE_max_bpm"], "C2_all_min_count": need_all,
                            "C2_20_min_count": math.ceil(c["C2_min_share_20_and_24_each"] * g20["n"]) if g20 else None,
                            "C2_24_min_count": math.ceil(c["C2_min_share_20_and_24_each"] * g24["n"]) if g24 else None,
                            "C3_max_count": math.floor(c["C3_max_octave_share"] * P["n"] + 1e-9),
                            "min_readings_C1_C3": min_read}
    res["verdict"] = v
    # ---- secondary (cannot change the verdict)
    S = {}
    S["paced_fps_below_6"] = block([r for r in paced if r["fps"] < LOW_FPS])
    S["paced_fps_6_and_above"] = block([r for r in paced if r["fps"] >= LOW_FPS])
    S["paced_without_researcher"] = block([r for r in paced if r["subject_id"] != RESEARCHER])
    S["paced_researcher_only"] = block([r for r in paced if r["subject_id"] == RESEARCHER])
    S["paced_h264"] = block([r for r in paced if r["codec"] == "avc1"])
    S["paced_av1"] = block([r for r in paced if r["codec"] == "av01"])
    S["paced_flagged_long_or_track_shorter"] = block([r for r in paced if ("long_clip" in r["flags"] or "video_track_shorter" in r["flags"])])
    from scipy.stats import spearmanr
    ws = {}
    for s in sorted({r["subject_id"] for r in paced}):
        q = [r for r in paced if r["subject_id"] == s and r["est"] is not None]
        if len(q) >= 3 and np.std([r["est"] for r in q]) > 0:
            ws[s] = float(spearmanr([r["label"] for r in q], [r["est"] for r in q])[0])
    S["within_subject_spearman_est_vs_pacer"] = {"per_subject": ws, "median": float(np.median(list(ws.values()))) if ws else None,
                                                 "n_positive": sum(x > 0 for x in ws.values()), "n": len(ws)}
    pk = [r for r in paced if r.get("peak_counter") is not None]
    S["peak_counter_descriptive_paced"] = {"n": len(paced), "n_reading": len(pk),
                                           "MAE": float(np.mean([abs(r["peak_counter"] - r["label"]) for r in pk])) if pk else None,
                                           "within_2_own": sum(abs(r["peak_counter"] - r["label"]) <= 2 for r in pk)}
    nm = [r for r in rows if r["condition"] == "normal"]
    S["normal_descriptive_only"] = {"n": len(nm), "estimates": {r["clip_id"]: r["est"] for r in nm},
                                    "labels_flagged_unreliable": True,
                                    "hand_counts_present": sum(r["label"] is not None for r in nm)}
    S["no_reading_clips"] = {r["clip_id"]: r["reason"] for r in rows if r["est"] is None}
    S["weak_face_clips"] = [r["clip_id"] for r in rows if r.get("mp_hit") is not None and r["mp_hit"] < 0.80]
    res["secondary"] = S
    return res


def plots(rows, out_dir, tag):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    s = [r for r in rows if r["condition"] == "paced" and r["est"] is not None]
    if not s:
        return
    lab = np.array([r["label"] for r in s]); est = np.array([r["est"] for r in s])
    c = ["tab:red" if r["fps"] < LOW_FPS else "tab:blue" for r in s]
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    ax[0].scatter(lab + np.random.default_rng(0).uniform(-.3, .3, len(lab)), est, c=c, s=30)
    ax[0].plot([5, 30], [5, 30], "k--", lw=1); ax[0].set_xlabel("pacer rate"); ax[0].set_ylabel("v1 estimate")
    ax[0].set_title(f"{tag}: paced clips (red = below 6 fps)")
    d = est - lab
    ax[1].scatter((est + lab) / 2, d, c=c, s=30)
    for y, ls in ((d.mean(), "-"), (d.mean() + 1.96 * d.std(ddof=1), "--"), (d.mean() - 1.96 * d.std(ddof=1), "--")):
        ax[1].axhline(y, color="k", ls=ls, lw=1)
    ax[1].set_xlabel("mean of estimate and pacer rate"); ax[1].set_ylabel("estimate - pacer rate"); ax[1].set_title(f"{tag}: Bland-Altman")
    fig.tight_layout(); fig.savefig(os.path.join(out_dir, "paced_estimate_and_bland_altman.png"), dpi=105); plt.close(fig)


def write(res, rows, out_dir, label):
    res["_label"] = label
    json.dump(res, open(os.path.join(out_dir, "metrics.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    keys = ["clip_id", "subject_id", "condition", "label", "est", "reason", "octave", "peak_counter", "fps", "codec",
            "mp_hit", "usable_s", "n_freeze", "converted", "flags"]
    with open(os.path.join(out_dir, "per_clip.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(keys)
        for r in rows:
            w.writerow([r.get(k) for k in keys])
    plots(rows, out_dir, label.split()[0])


def clip_row(m, A, mods, extra):
    P, dg = mods["P"], mods["dg"]
    sig, fs, info = P.clean_uniform_signal(A["ts"], A["nose"], A["maxdiff"][1:])
    R = P.spectral_peak_rr(sig, fs)
    pc, _ = dg.peak_rr(sig, fs)
    lab = float(m["pacer_rate_bpm"]) if m["condition"] == "paced" else (
        float(m["hand_count"]) if m.get("hand_count") not in ("", "missing", None) else None)
    r = dict(clip_id=m["clip_id"], subject_id=m["subject_id"], condition=m["condition"], label=lab, est=R["rr_bpm"],
             reason=R["reason"], peak_counter=round(pc, 2) if pc is not None else None, fps=float(m["measured_fps"]),
             codec=m["codec"], mp_hit=float(np.mean(A["mp_hit"])), usable_s=info["usable_s"], n_freeze=info["n_freeze"],
             flags=m["flags"], **extra)
    r["octave"] = octave(r["est"], lab) if m["condition"] == "paced" else None
    return r


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run-dev", default="")
    a = ap.parse_args()
    C = json.load(open(CRITERIA))
    mods, tmp = load_v1_from_tag()
    try:
        if a.dry_run_dev:
            # code check on DEVELOPMENT series (paced at 8/12/20; no 16/24 -> C2 not evaluable there)
            od = a.dry_run_dev; os.makedirs(od, exist_ok=True)
            dev = list(csv.DictReader(open(os.path.join(PROJ, "validation", "rr_final", "dataset_manifest.csv"), encoding="utf-8")))
            ser = {"exploratory": os.path.join(PROJ, "result", "dataset2_eval", "series"),
                   "confirmatory": os.path.join(PROJ, "result", "rr_final_confirmatory", "series")}
            rows = []
            for m in dev:
                nm = m["clip_id"].replace("_paced", "_pacer") if m["set"] == "exploratory" else m["clip_id"]
                A = np.load(os.path.join(ser[m["set"]], nm + ".npz"))
                fake = dict(clip_id=m["clip_id"], subject_id=m["subject_id"], condition=m["condition"],
                            pacer_rate_bpm=m["dial_setting"], hand_count=m["hand_count"], measured_fps=m["fps_mean"],
                            codec="avc1", flags=m["flags"])
                rows.append(clip_row(fake, A, mods, {"converted": False}))
            write(summarise(rows, C), rows, od, "DRY-RUN on DEVELOPMENT series (code check only, not a result)")
            print(json.dumps(summarise(rows, C)["verdict"], indent=1)); return

        if C.get("status") != "APPROVED":
            sys.exit("criteria not APPROVED -- refusing to run")
        if sha(MANIFEST) != open(os.path.join(HERE, "manifest_sha256_confirmatory_v2.txt")).read().split()[0]:
            sys.exit("manifest hash differs from the preregistered one -- refusing to run")
        os.makedirs(OUT, exist_ok=True)
        lock = os.path.join(OUT, "RUN_LOCK")
        if os.path.exists(lock):
            sys.exit("confirmatory_v2 run already done (RUN_LOCK) -- refusing to re-run")
        paths = json.load(open(PRIVATE_KEY, encoding="utf-8"))["original_file_paths_relative_to_dataset"]
        commit = subprocess.run(["git", "-C", PROJ, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        v1_commit = subprocess.run(["git", "-C", PROJ, "rev-parse", V1_TAG], capture_output=True, text=True).stdout.strip()
        open(lock, "w").write(json.dumps({"started": datetime.datetime.now().isoformat(), "run_commit": commit,
                                           "v1_tag": V1_TAG, "v1_commit": v1_commit, "criteria_sha256": sha(CRITERIA)}))
        ser = os.path.join(OUT, "series"); os.makedirs(ser, exist_ok=True)
        conv_dir = tempfile.mkdtemp(prefix="cv2_conv_"); conv_log = []
        rows = []
        for m in csv.DictReader(open(MANIFEST, encoding="utf-8")):
            path = os.path.join(DATA, paths[m["clip_id"]])
            if sha(path) != m["file_sha256"]:
                sys.exit(f'{m["clip_id"]}: file hash differs from manifest -- stopping')
            converted = False
            if m["codec"] == "av01" and not decodable(path):
                if shutil.which("ffmpeg") is None:
                    rows.append(dict(clip_id=m["clip_id"], subject_id=m["subject_id"], condition=m["condition"],
                                     label=float(m["pacer_rate_bpm"]) if m["condition"] == "paced" else None, est=None,
                                     reason="av1_not_decodable_and_no_ffmpeg", peak_counter=None, fps=float(m["measured_fps"]),
                                     codec=m["codec"], mp_hit=None, usable_s=None, n_freeze=None, flags=m["flags"],
                                     converted=False, octave=False))
                    continue
                dst = os.path.join(conv_dir, m["clip_id"] + "_h264.mp4")
                cmd, ver = convert_av1(path, dst)
                conv_log.append({"clip_id": m["clip_id"], "command": cmd, "ffmpeg_version": ver, "output_sha256": sha(dst)})
                path, converted = dst, True
            A = mods["de"].process(path)
            np.savez_compressed(os.path.join(ser, m["clip_id"] + ".npz"), **A)
            r = clip_row(m, A, mods, {"converted": converted}); rows.append(r)
            if converted:
                os.remove(path)
            print(r["clip_id"], "label", r["label"], "est", r["est"], flush=True)
        shutil.rmtree(conv_dir, ignore_errors=True)
        res = summarise(rows, C)
        res["av1_conversions"] = conv_log; res["run_commit"] = commit; res["v1_commit"] = v1_commit
        write(res, rows, OUT, "CONFIRMATORY_V2 -- single preregistered run of v1 (rr-final-frozen-v2)")
        print(json.dumps(res["verdict"], indent=1))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
