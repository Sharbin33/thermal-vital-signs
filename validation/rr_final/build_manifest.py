"""
build_manifest.py -- Stage 1: one manifest row per clip (exploratory + confirmatory).

Reads ONLY metadata: file name, size, SHA-256 of the bytes, and the container's frame
count / nominal fps (cv2.CAP_PROP_*, no frame is decoded). Zipped clips are streamed to a
temp file for hashing + header read, then deleted. Nothing is copied into the project.

  python validation/rr_final/build_manifest.py
"""
import os, sys, csv, json, hashlib, zipfile, shutil, difflib, re
import cv2

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.expanduser("~"), 'Desktop', 'Hand taken new dataset')          # dataset folder
DL = os.path.join(os.path.expanduser("~"), 'Downloads')
EARLY = os.path.join(DL, "handtaken datset")                          # earlier 2 clips (dup check only)
D2 = os.path.join(PROJ, "result", "dataset2_eval")
WORK = os.path.join(os.environ.get("TEMP", HERE), "rr_final_manifest_work")
FLAG_MP = 0.80                                                        # weak face detection, as in dataset-2 report
PACED_SOURCE = ("pacer by design (not independently stopwatch-verified), "
                "dial settings confirmed by recorder against the handwritten sheet")
HANDCOUNT_FAR_BPM = 2       # paced hand count differing from the dial by MORE than this -> flag only


def sha256_stream(f):
    h = hashlib.sha256()
    for b in iter(lambda: f.read(1 << 22), b""):
        h.update(b)
    return h.hexdigest()


def container_meta(path):
    cap = cv2.VideoCapture(path)
    n = cap.get(cv2.CAP_PROP_FRAME_COUNT); fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return (float(n / fps) if fps > 0 else None), (float(fps) if fps > 0 else None), int(n)


def locate_zip(name):
    for d in (DATA, os.path.join(DL, "Handtaken dataset 2"), DL):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(name)


def zip_member_meta(zpath, member_suffix):
    os.makedirs(WORK, exist_ok=True)
    with zipfile.ZipFile(zpath) as zf:
        member = next(n for n in zf.namelist() if n.endswith("/" + member_suffix) or n == member_suffix)
        info = zf.getinfo(member)
        dst = os.path.join(WORK, "clip.mp4")
        h = hashlib.sha256()
        with zf.open(member) as s, open(dst, "wb") as d:
            for b in iter(lambda: s.read(1 << 22), b""):
                h.update(b); d.write(b)
    dur, fps, n = container_meta(dst)
    os.remove(dst)
    return member, info.file_size, h.hexdigest(), dur, fps, n


def rel_path(zpath, member=None):
    if os.path.dirname(zpath).lower() == DATA.lower():
        base = os.path.basename(zpath)
    else:
        base = os.path.relpath(zpath, DATA).replace("\\", "/")          # outside the dataset folder
    return f"{base}::{member}" if member else base


def norm(s):
    return re.sub(r"[^a-z]", "", s.lower())


def main():
    M = json.load(open(os.path.join(D2, "mapping_raw.json")))
    sheet = {s["name"]: s for s in M["sheet"]}
    order = [s["name"] for s in M["sheet"]]
    key = json.load(open(os.path.join(D2, "subject_key.json")))            # S01..S25 fixed (exploratory)
    code_of = {v: k for k, v in key.items()}
    per_clip = {r["id"]: r for r in csv.DictReader(open(os.path.join(D2, "per_clip.csv")))}
    rows, notes = [], []

    # ---- exploratory: the 50 clips analysed in dataset2_eval
    for v in M["videos"]:
        code = code_of[v["sheet_name"]]; cond = "paced" if v["cond"] == "pacer" else "normal"
        zp = locate_zip(v["zip"])
        member, size, sha, dur, fps, n = zip_member_meta(zp, v["file"])
        pc = per_clip[f'{code}_{v["cond"]}']
        flags = []
        if float(pc["mp_hit"]) < FLAG_MP:
            flags.append(f'weak_face_detection({float(pc["mp_hit"]):.0%})')
        if pc["rr_peak"] in ("", "None"):
            flags.append("no_peak_count_reading")
        rows.append(dict(name=v["sheet_name"], code=code, cond=cond, path=rel_path(zp, member), size=size, sha=sha,
                         dur=dur, fps=fps, nframes=n, set="exploratory", flags=flags))
        print("expl", code, cond, round(dur or -1, 1), sha[:12], flush=True)

    # ---- confirmatory: loose mp4s in the dataset folder
    new_people = [p for p in order if p not in code_of]
    next_code = len(key) + 1
    for p in new_people:
        code_of[p] = f"S{next_code:02d}"; next_code += 1
    for fn in sorted(os.listdir(DATA)):
        if not fn.lower().endswith(".mp4"):
            continue
        low = fn.lower()
        cond = "paced" if "pace" in low else ("normal" if "norm" in low else None)
        person_raw = re.split(r"(?i)\s+(normal|norml|with)\b", fn)[0].strip()
        best = max(order, key=lambda s: difflib.SequenceMatcher(None, norm(person_raw), norm(s)).ratio())
        ratio = difflib.SequenceMatcher(None, norm(person_raw), norm(best)).ratio()
        flags = []
        if norm(person_raw) != norm(best):
            flags.append("filename_typo(confirmed_by_author)")   # names stay out of tracked files
        if best not in new_people:
            flags.append("person_already_exploratory")
        p = os.path.join(DATA, fn)
        with open(p, "rb") as f:
            sha = sha256_stream(f)
        dur, fps, n = container_meta(p)
        rows.append(dict(name=best, code=code_of[best], cond=cond, path=fn, size=os.path.getsize(p), sha=sha,
                         dur=dur, fps=fps, nframes=n, set="confirmatory", flags=flags))
        print("conf", code_of[best], cond, round(dur or -1, 1), sha[:12], flags, flush=True)

    # ---- earlier "handtaken datset" clips: duplicate check only (not manifest rows)
    early = []
    for fn in sorted(os.listdir(EARLY)):
        with open(os.path.join(EARLY, fn), "rb") as f:
            early.append((fn, sha256_stream(f)))

    # ---- duplicates by hash
    by_sha = {}
    for r in rows:
        by_sha.setdefault(r["sha"], []).append(r)
    dups = [[f'{r["code"]}_{r["cond"]} ({r["set"]})' for r in g] for g in by_sha.values() if len(g) > 1]
    for r in rows:
        if len(by_sha[r["sha"]]) > 1:
            r["flags"].append("DUPLICATE_HASH_of:" + "|".join(f'{o["code"]}_{o["cond"]}' for o in by_sha[r["sha"]] if o is not r))
    early_dups = [(f"earlier hand-taken file {i + 1}", [f'{r["code"]}_{r["cond"]}' for r in by_sha.get(s, [])])
                  for i, (fn, s) in enumerate(early)]

    # ---- zip copies: Desktop folder vs Downloads (central-directory CRC/size compare)
    zip_same = {}
    for z in ("001", "002", "003", "004"):
        name = f"Pulse rate project video-20261126T151006Z-1-{z}.zip"
        a = os.path.join(DATA, name)
        b = next((q for q in (os.path.join(DL, "Handtaken dataset 2", name), os.path.join(DL, name)) if os.path.exists(q)), "")
        if os.path.exists(a) and os.path.exists(b):
            ca = sorted((i.filename, i.CRC, i.file_size) for i in zipfile.ZipFile(a).infolist())
            cb = sorted((i.filename, i.CRC, i.file_size) for i in zipfile.ZipFile(b).infolist())
            zip_same[z] = ca == cb
    with open(os.path.join(DATA, "Thermal Dataset Readings1.xlsx"), "rb") as f1, \
         open(os.path.join(DL, "Handtaken dataset 2", "Thermal Dataset Readings1.xlsx"), "rb") as f2:
        xlsx_same = sha256_stream(f1) == sha256_stream(f2)

    # ---- labels
    out = []
    for r in sorted(rows, key=lambda r: (r["set"] != "exploratory", r["code"], r["cond"])):
        s = sheet[r["name"]]; f = list(r["flags"])
        if r["dur"] is not None and r["dur"] < 30:
            f.append(f'short_clip({r["dur"]:.1f}s)')
        if r["cond"] == "normal":
            hc = s["normal_count"]; dial = ""; meas = ""
            label = hc; src = "hand_count (handwritten sheet, breaths/min, confirmed correct by recorder)"
        else:
            hc = s["pacer_count"]; dial = s["group_pacer_bpm"]; meas = ""
            label = float(dial); src = PACED_SOURCE
            if abs(hc - dial) > HANDCOUNT_FAR_BPM:
                f.append(f"handcount_far_from_dial(count={hc:g},dial={dial})")
        out.append({
            "clip_id": f'{r["code"]}_{r["cond"]}', "subject_id": r["code"], "file_path": r["path"],
            "condition": r["cond"], "dial_setting": dial, "measured_pacer_rate_bpm": meas,
            "hand_count": hc, "hand_count_duration_s": 60, "label_bpm": label, "label_source": src,
            "clip_duration_s": round(r["dur"], 2) if r["dur"] else "", "fps_mean": round(r["fps"], 3) if r["fps"] else "",
            "camera_position_notes": "not recorded", "overlay_on": "not recorded",
            "set": r["set"], "flags": ";".join(f), "file_sha256": r["sha"], "file_size_bytes": r["size"],
        })
    cols = list(out[0].keys())
    # full manifest (real file paths, contain participant names) -> git-ignored private/;
    # tracked manifest -> file_path = "<container>::<clip_id>" (privacy redaction, 2026-11-27)
    os.makedirs(os.path.join(PROJ, "private"), exist_ok=True)
    with open(os.path.join(PROJ, "private", "dataset_manifest_full.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(out)
    for o in out:
        fp = o["file_path"]
        o["file_path"] = (fp.split("::")[0] if "::" in fp else "loose_mp4") + "::" + o["clip_id"]
    mpath = os.path.join(HERE, "dataset_manifest.csv")
    with open(mpath, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(out)
    with open(mpath, "rb") as f:
        msha = sha256_stream(f)
    side = {"manifest_sha256": msha, "duplicates_within_manifest": dups, "early_handtaken_clips": early_dups,
            "zip_copies_identical": zip_same, "xlsx_copies_identical": xlsx_same,
            "new_subject_codes": sorted(code_of[p] for p in new_people)}
    json.dump(side, open(os.path.join(HERE, "manifest_checks.json"), "w"), indent=1)
    # name key stays OUT of git (result/ is ignored)
    json.dump({c: p for p, c in code_of.items()}, open(os.path.join(PROJ, "private", "rr_final_subject_key.json"), "w"), indent=1)

    # ---- printout
    for st in ("exploratory", "confirmatory"):
        S = [o for o in out if o["set"] == st]
        print(f"\n{st}: clips {len(S)}, subjects {len({o['subject_id'] for o in S})}, "
              f"paced {sum(o['condition'] == 'paced' for o in S)}, normal {sum(o['condition'] == 'normal' for o in S)}")
        print("  no usable label:", [o["clip_id"] for o in S if o["label_bpm"] == ""])
    print("\nchecks:", json.dumps({k: v for k, v in side.items() if k != "new_subject_codes"}, indent=1))
    print("manifest sha256:", msha)


if __name__ == "__main__":
    main()
