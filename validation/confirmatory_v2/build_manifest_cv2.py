"""
build_manifest_cv2.py -- manifest for the "Experiment validate dataset" (set = confirmatory_v2).

METADATA ONLY. No frame is decoded, no face detection, no signal extraction, no estimator.
  * file name, size, SHA-256 (and CRC32, to check against the source zip's directory);
  * MP4 header boxes parsed directly (mvhd / tkhd / mdhd / stts / stsz / stsd): duration,
    frame (sample) count, mean fps = frames / track duration, variable-frame-rate check,
    resolution, codec, container creation time. No video decoder is opened.
Notes-based fields (order, hand count, camera angle/distance, frame-rate setting, scale locked)
come ONLY from a notes file; none was supplied, so they are "missing" and flagged.

Names are written only to private/ (git-ignored). The tracked manifest uses subject IDs.

  python validation/confirmatory_v2/build_manifest_cv2.py
"""
import os, re, csv, json, struct, zlib, hashlib, zipfile, datetime, difflib

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(os.path.expanduser("~"), 'Desktop', 'Experiment validate dataset')
PRIV = os.path.join(PROJ, "private")
FIRST_ID = 36                     # S01-S35 are the earlier development subjects
EXPECTED = ["normal", "p08", "p12", "p16", "p20", "p24"]
LOW_FPS = 7.0                     # mean fps below this -> flag (earlier sets: 8.6-8.8)
LONG_S = 75.0                     # clip longer than this -> flag
TRACK_GAP_S = 3.0                 # container duration exceeds video-track duration by more -> flag
NOTES_FILE = os.path.join(HERE, "notes_confirmatory_v2.csv")   # tracked, subject IDs only
IMPLAUSIBLE_RESTING_BPM = 30      # normal hand count above this -> flagged (label unverified)
PACED_LABEL_SOURCE = "pacer rate from file name (pacer timing stopwatch-verified at 20 bpm only)"
NOTE_FIELDS = ["order_number", "hand_count", "camera_angle", "camera_distance", "frame_rate_setting", "scale_locked"]


# ----------------------------------------------------------------- MP4 header parsing (no decoding)
def _boxes(f, start, end):
    pos = start
    while pos + 8 <= end:
        f.seek(pos); hdr = f.read(8)
        if len(hdr) < 8:
            return
        size, typ = struct.unpack(">I4s", hdr); hsz = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]; hsz = 16
        elif size == 0:
            size = end - pos
        if size < hsz:
            return
        yield typ.decode("latin1"), pos + hsz, pos + size
        pos += size


def _child(f, s, e, name):
    return next(((a, b) for t, a, b in _boxes(f, s, e) if t == name), None)


def mp4_meta(path):
    out = {}
    with open(path, "rb") as f:
        end = os.path.getsize(path)
        moov = _child(f, 0, end, "moov")
        if not moov:
            return {"parse_error": "no moov box"}
        mv = _child(f, *moov, "mvhd")
        if mv:
            f.seek(mv[0]); v = f.read(1)[0]; f.read(3)
            if v == 1:
                ct, mt, ts, du = struct.unpack(">QQIQ", f.read(28))
            else:
                ct, mt, ts, du = struct.unpack(">IIII", f.read(16))
            out["duration_s"] = du / ts if ts else None
            if ct:
                out["creation_time_utc"] = (datetime.datetime(1904, 1, 1) + datetime.timedelta(seconds=ct)).isoformat()
        for t, a, b in _boxes(f, *moov):
            if t != "trak":
                continue
            mdia = _child(f, a, b, "mdia")
            hd = _child(f, *mdia, "hdlr") if mdia else None
            if not hd:
                continue
            f.seek(hd[0] + 8)
            if f.read(4) != b"vide":
                continue
            tk = _child(f, a, b, "tkhd")
            if tk:
                f.seek(tk[0]); v = f.read(1)[0]
                f.seek(tk[1] - 8); w, h = struct.unpack(">II", f.read(8))
                out["width"], out["height"] = w >> 16, h >> 16
            md = _child(f, *mdia, "mdhd")
            f.seek(md[0]); v = f.read(1)[0]; f.read(3)
            if v == 1:
                _, _, mts, mdu = struct.unpack(">QQIQ", f.read(28))
            else:
                _, _, mts, mdu = struct.unpack(">IIII", f.read(16))
            out["video_track_duration_s"] = mdu / mts if mts else None
            stbl = _child(f, *_child(f, *mdia, "minf"), "stbl")
            st = _child(f, *stbl, "stts")
            f.seek(st[0] + 4); n = struct.unpack(">I", f.read(4))[0]
            ent = [struct.unpack(">II", f.read(8)) for _ in range(n)]
            frames = sum(c for c, _ in ent)
            deltas = sorted({d for _, d in ent})
            out["n_frames"] = frames
            out["measured_fps"] = frames / out["video_track_duration_s"] if out.get("video_track_duration_s") else None
            out["variable_frame_rate"] = len(deltas) > 1
            if deltas and mts:
                out["frame_interval_range_ms"] = [round(1000 * deltas[0] / mts, 1), round(1000 * deltas[-1] / mts, 1)]
            sd = _child(f, *stbl, "stsd")
            f.seek(sd[0] + 12); out["codec"] = f.read(4).decode("latin1")
            break
    return out


def hash_crc(path):
    h = hashlib.sha256(); c = 0
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b); c = zlib.crc32(b, c)
    return h.hexdigest(), c & 0xFFFFFFFF


def norm(s):
    return re.sub(r"[^a-z]", "", s.lower())


def main():
    os.makedirs(PRIV, exist_ok=True)
    notes = {r["clip_id"]: r for r in csv.DictReader(open(NOTES_FILE, encoding="utf-8"))} if os.path.exists(NOTES_FILE) else {}
    clips = []
    for d in sorted(os.listdir(DATA)):
        dp = os.path.join(DATA, d)
        if not os.path.isdir(dp):
            continue
        for fn in sorted(os.listdir(dp)):
            if not fn.lower().endswith(".mp4"):
                continue
            low = fn.lower()
            m = re.search(r"\((\d+)\)", fn)
            cond = "normal" if "normal" in low else ("paced" if "pacer" in low else None)
            person = re.split(r"(?i)\s+(normal|with)\b", fn)[0].strip()
            clips.append(dict(folder=d, file=fn, person=person, condition=cond,
                              pacer=int(m.group(1)) if (m and cond == "paced") else None))
    # zip directories (name, size, CRC) for the copy check
    zipdir = {}
    for z in sorted(f for f in os.listdir(DATA) if f.lower().endswith(".zip")):
        with zipfile.ZipFile(os.path.join(DATA, z)) as zf:
            for i in zf.infolist():
                if not i.is_dir():
                    zipdir[(z[:-4], os.path.basename(i.filename))] = (i.file_size, i.CRC)

    people = sorted({norm(c["person"]) for c in clips})
    display = {norm(c["person"]): c["person"] for c in clips}
    code = {p: f"S{FIRST_ID + i:02d}" for i, p in enumerate(people)}
    earlier = {}
    kp = os.path.join(PRIV, "participant_key.json")
    if os.path.exists(kp):
        earlier = json.load(open(kp, encoding="utf-8"))["subject_id_to_name"]
    frozen = os.path.join(PRIV, "dataset_manifest_frozen_v2.csv")
    earlier_sha = {r["file_sha256"]: r["clip_id"] for r in csv.DictReader(open(frozen, encoding="utf-8"))} if os.path.exists(frozen) else {}

    rows, private_paths = [], {}
    for c in clips:
        sid = code[norm(c["person"])]
        tag = "normal" if c["condition"] == "normal" else (f"p{c['pacer']:02d}" if c["pacer"] is not None else "unknown")
        path = os.path.join(DATA, c["folder"], c["file"])
        sha, crc = hash_crc(path); size = os.path.getsize(path)
        meta = mp4_meta(path)
        flags = ["missing_notes(" + ",".join(NOTE_FIELDS) + ")"]
        if c["condition"] == "normal":
            flags.append("no_label(hand_count_missing)")
        if c["condition"] is None or tag == "unknown":
            flags.append("condition_or_rate_not_parsed_from_filename")
        zd = zipdir.get((c["folder"], c["file"]))
        if zd is None:
            flags.append("not_found_in_source_zip")
        elif zd != (size, crc):
            flags.append("differs_from_source_zip_copy")
        if sha in earlier_sha:
            flags.append(f"DUPLICATE_OF_EARLIER_CLIP({earlier_sha[sha]})")
        if meta.get("parse_error"):
            flags.append("mp4_header_parse_error")
        # metadata-only quality flags (informational; clips are kept)
        if meta.get("measured_fps") and meta["measured_fps"] < LOW_FPS:
            flags.append(f"low_measured_fps({meta['measured_fps']:.2f})")
        if meta.get("duration_s") and meta["duration_s"] > LONG_S:
            flags.append(f"long_clip({meta['duration_s']:.1f}s)")
        if meta.get("duration_s") and meta.get("video_track_duration_s") and                 meta["duration_s"] - meta["video_track_duration_s"] > TRACK_GAP_S:
            flags.append(f"video_track_shorter_than_file({meta['duration_s'] - meta['video_track_duration_s']:.1f}s)")
        cid = f"{sid}_{tag}"
        private_paths[cid] = os.path.join(c["folder"], c["file"])
        # ---- notes (tracked notes file, subject IDs only)
        missing = list(NOTE_FIELDS)
        if c["condition"] == "normal":
            note = notes.get(cid)
            if note:
                hand, lsrc = note["hand_count"], note["hand_count_source"]
                missing.remove("hand_count"); flags.remove("no_label(hand_count_missing)")
                if float(hand) > IMPLAUSIBLE_RESTING_BPM:
                    flags.append("implausibly high for resting adult, label unverified")
            else:
                hand, lsrc = "missing", "none (hand count missing)"
        else:
            hand, lsrc = "not taken", PACED_LABEL_SOURCE
            missing.remove("hand_count"); flags.append("pacer adherence not checked")
        flags[0] = "missing_notes(" + ",".join(missing) + ")"
        rows.append({
            "clip_id": cid, "subject_id": sid, "condition": c["condition"], "pacer_rate_bpm": c["pacer"] if c["pacer"] else "",
            "order_number": "missing", "hand_count": hand, "label_source": lsrc, "camera_angle": "missing", "camera_distance": "missing",
            "frame_rate_setting": "missing", "scale_locked": "unknown",
            "file_path": f"{c['folder'][-3:]}::{cid}", "file_sha256": sha, "file_size_bytes": size,
            "duration_s": round(meta["duration_s"], 3) if meta.get("duration_s") else "",
            "video_track_duration_s": round(meta["video_track_duration_s"], 3) if meta.get("video_track_duration_s") else "",
            "n_frames": meta.get("n_frames", ""), "measured_fps": round(meta["measured_fps"], 3) if meta.get("measured_fps") else "",
            "variable_frame_rate": meta.get("variable_frame_rate", ""),
            "frame_interval_range_ms": "-".join(str(x) for x in meta.get("frame_interval_range_ms", [])),
            "resolution": f'{meta.get("width")}x{meta.get("height")}' if meta.get("width") else "", "codec": meta.get("codec", ""),
            "creation_time_utc": meta.get("creation_time_utc", ""), "order_by_creation_time": "",
            "set": "confirmatory_v2", "flags": "",
            "_flags": flags})
    # duplicates within the set
    by_sha = {}
    for r in rows:
        by_sha.setdefault(r["file_sha256"], []).append(r["clip_id"])
    for r in rows:
        dup = [o for o in by_sha[r["file_sha256"]] if o != r["clip_id"]]
        if dup:
            r["_flags"].append("DUPLICATE_HASH_of:" + "|".join(dup))
    # same clip_id twice (e.g. two files for one subject+rate)
    ids = {}
    for r in rows:
        ids.setdefault(r["clip_id"], []).append(r)
    for cid, rs in ids.items():
        if len(rs) > 1:
            for k, r in enumerate(rs):
                r["_flags"].append(f"clip_id_collision({len(rs)} files)"); r["clip_id"] = f"{cid}_dup{k + 1}"
    # completeness: 6 clips per subject
    completeness = {}
    for p, sid in code.items():
        have = sorted(r["clip_id"].split("_")[1] for r in rows if r["subject_id"] == sid)
        missing = [e for e in EXPECTED if e not in have]; extra = [h for h in have if h not in EXPECTED]
        completeness[sid] = {"n_clips": len(have), "missing": missing, "extra": extra}
        if missing or extra or len(have) != 6:
            for r in rows:
                if r["subject_id"] == sid:
                    r["_flags"].append(f"subject_incomplete(missing={'+'.join(missing) or 'none'})")
    for sid in code.values():                       # cross-check column, NOT the notes' order number
        mine = sorted((r for r in rows if r["subject_id"] == sid), key=lambda r: r["creation_time_utc"])
        for k, r in enumerate(mine):
            r["order_by_creation_time"] = k + 1 if r["creation_time_utc"] else ""
    for r in rows:
        r["flags"] = ";".join(r.pop("_flags"))
    rows.sort(key=lambda r: (r["subject_id"], r["clip_id"]))

    cols = list(rows[0].keys())
    mpath = os.path.join(HERE, "dataset_manifest_confirmatory_v2.csv")
    with open(mpath, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols); w.writeheader(); w.writerows(rows)
    msha = hashlib.sha256(open(mpath, "rb").read()).hexdigest()
    with open(os.path.join(HERE, "notes_template_confirmatory_v2.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["clip_id"] + NOTE_FIELDS + ["notes_flags"])
        for r in rows:
            w.writerow([r["clip_id"]] + [""] * (len(NOTE_FIELDS) + 1))

    # possible overlap with the earlier 35 subjects (names compared privately)
    overlap = {}
    for p, sid in code.items():
        first_new = norm(display[p].split()[0])
        for eid, en in earlier.items():
            ratio = difflib.SequenceMatcher(None, p, norm(en)).ratio()
            first_old = norm(re.split(r"[\s(]", en)[0])
            if ratio >= 0.8 or (len(first_new) >= 3 and first_new == first_old):
                overlap.setdefault(sid, []).append((eid, round(ratio, 2)))
    json.dump({"set": "confirmatory_v2", "subject_id_to_name": {sid: display[p] for p, sid in code.items()},
               "original_file_paths_relative_to_dataset": private_paths, "dataset_folder": DATA,
               "possible_overlap_with_earlier_subjects": overlap},
              open(os.path.join(PRIV, "participant_key_confirmatory_v2.json"), "w", encoding="utf-8"), indent=1)
    zips_ok = all(any((c["folder"], c["file"]) == k for c in clips) for k in zipdir)
    summary = {"n_clips": len(rows), "n_subjects": len(code), "manifest_sha256": msha,
               "per_subject": completeness, "all_zip_members_extracted": zips_ok,
               "n_zip_members": len(zipdir),
               "duplicates_within_set": [v for v in by_sha.values() if len(v) > 1],
               "duplicates_of_earlier_70": [r["clip_id"] for r in rows if "DUPLICATE_OF_EARLIER" in r["flags"]],
               "zip_copy_mismatch": [r["clip_id"] for r in rows if "differs_from_source_zip_copy" in r["flags"] or "not_found_in_source_zip" in r["flags"]],
               "possible_overlap_with_earlier_subjects_ids": {k: [e for e, _ in v] for k, v in overlap.items()},
               "notes_file_found": bool(notes), "n_notes_rows": len(notes)}
    json.dump(summary, open(os.path.join(HERE, "manifest_checks_confirmatory_v2.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
