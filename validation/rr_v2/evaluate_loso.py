"""
evaluate_loso.py -- RR v2 Stage 2: nested leave-one-subject-out evaluation of the six variants
(rr_primary_v2.py), with v1 and the old peak counter as references. Rule: SELECTION_RULE.md.

Uses only the 70 development clips (saved series). Never touches confirmatory_v2.

  python validation/rr_v2/evaluate_loso.py
Outputs: result/rr_v2_loso/ (metrics.json, per_clip.csv, selection.json)
         validation/rr_v2/trial_log.csv (tracked; subject IDs only)
"""
import os, sys, csv, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(PROJ, "result", "rr_v2_loso")
sys.path.insert(0, PROJ); sys.path.insert(0, os.path.join(PROJ, "validation", "rr_final"))
import rr_primary as P1
import rr_primary_v2 as V
import stage_stats as st
_argv = sys.argv; sys.argv = ["x", PROJ, "", "", ""]
sys.path.insert(0, os.path.join(PROJ, "validation", "flir_rr"))
import diag_analyze as dg
sys.argv = _argv

SER = {"exploratory": os.path.join(PROJ, "result", "dataset2_eval", "series"),
       "confirmatory": os.path.join(PROJ, "result", "rr_final_confirmatory", "series")}
GROUPS = (8, 12, 20)
WHAT = {
    "V1_global_regress": ("regress frame p1/p99 and/or background patch out of nostril signal",
                          "v1 peak = background peak in 7/15 failures >=20; nostril-p99 |r| 0.5-0.6"),
    "V2_window_median": ("median of per-window peaks (15/20/30 s windows, 5 s step)",
                         "slow component non-stationary: halves disagree in 11/15 failures >=20"),
    "V3_whiten": ("largest peak of PSD / running-median noise floor (+-6/8/12 bpm)",
                  "breathing peak present but 2nd/3rd in 5/15 failures >=20"),
    "V4_motion_regress": ("regress ROI centre x/y and box area out of nostril signal",
                          "motion peak = v1 peak in 5/15 failures >=20; HIGH RISK (motion partly breathing)"),
    "V12_global_window": ("V1 regression then V2 window median", "approved combination 1+2"),
    "V14_global_motion": ("V1 and V4 regressors together", "approved combination 1+4"),
}


def band(lab):
    return "<12" if lab < 12 else ("12-19" if lab < 20 else ">=20")


def load_clips():
    man = list(csv.DictReader(open(os.path.join(PROJ, "validation", "rr_final", "dataset_manifest.csv"), encoding="utf-8")))
    clips = []
    for m in man:
        assert m["set"] in ("exploratory", "confirmatory")            # the 70 development clips only
        name = m["clip_id"].replace("_paced", "_pacer") if m["set"] == "exploratory" else m["clip_id"]
        A = np.load(os.path.join(SER[m["set"]], name + ".npz"))
        series = {k: A[k] for k in ("nose", "bg", "p1", "p99", "cx", "cy", "hw", "hh")}
        sig, fs, info = V.prepare(A["ts"], series, A["maxdiff"][1:])
        clips.append(dict(clip_id=m["clip_id"], subject=m["subject_id"], condition=m["condition"],
                          label=float(m["label_bpm"]), dial=float(m["dial_setting"]) if m["dial_setting"] else None,
                          sig=sig, fs=fs))
    return clips


def metrics(clips, pred):
    labs = np.array([c["label"] for c in clips])
    subj = [c["subject"] for c in clips]
    base = np.array([np.mean([d["label"] for d in clips if d["subject"] != c["subject"]]) for c in clips])
    est = [pred[c["clip_id"]] for c in clips]
    has = np.array([e is not None for e in est])
    e = np.array([x if x is not None else np.nan for x in est], float)
    err = e - labs
    within = np.where(has, np.abs(err) <= 2, False)

    def sub(mask):
        m = mask & has
        return {"n": int(mask.sum()), "n_no_reading": int((mask & ~has).sum()), "within_2": int(within[mask].sum()),
                "MAE": float(np.mean(np.abs(err[m]))) if m.any() else None,
                "baseline_MAE": float(np.mean(np.abs(labs[mask] - base[mask]))) if mask.any() else None,
                "bias": float(np.mean(err[m])) if m.any() else None}
    out = {"all": sub(np.ones(len(clips), bool))}
    out["all"]["RMSE"] = float(np.sqrt(np.nanmean(err ** 2)))
    for b in ("<12", "12-19", ">=20"):
        out[b] = sub(np.array([band(c["label"]) == b for c in clips]))
    out["below_20"] = sub(labs < 20)
    paced = [i for i, c in enumerate(clips) if c["condition"] == "paced"]
    out["paced_within_2_own"] = int(sum(within[i] for i in paced))
    out["paced_within_2_other_group"] = int(sum(has[i] and any(abs(e[i] - g) <= 2 for g in GROUPS if g != clips[i]["dial"])
                                               for i in paced))
    out["n_paced"] = len(paced)
    out["octave_errors"] = int(sum(P1.is_octave_error(est[i], labs[i]) for i in range(len(clips))))
    for name, sel in (("all", range(len(clips))), ("normal", [i for i, c in enumerate(clips) if c["condition"] == "normal"]),
                      ("paced", paced)):
        out[f"spearman_{name}"] = st.subject_perm_spearman([(subj[i], clips[i]["condition"], est[i], labs[i]) for i in sel])
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    clips = load_clips()
    ids = [c["clip_id"] for c in clips]; subjects = sorted({c["subject"] for c in clips})
    assert len(clips) == 70 and len(subjects) == 35
    # 1. label-free estimates for every configuration (and references)
    cfg_est = {v: [{c["clip_id"]: V.estimate(v, cfg, c["sig"], c["fs"])["rr_bpm"] for c in clips}
                   for cfg in V.CONFIGS[v]] for v in V.VARIANTS}
    ref = {"v1": {c["clip_id"]: P1.spectral_peak_rr(c["sig"]["nose"], c["fs"])["rr_bpm"] for c in clips},
           "peak_counter": {}}
    for c in clips:
        r, _ = dg.peak_rr(c["sig"]["nose"], c["fs"])
        ref["peak_counter"][c["clip_id"]] = round(r, 2) if r is not None else None
    lab = {c["clip_id"]: c["label"] for c in clips}; sub_of = {c["clip_id"]: c["subject"] for c in clips}

    # 2. nested LOSO: config chosen on the other 34 subjects only
    loso, chosen = {}, {}
    for v in V.VARIANTS:
        loso[v] = {}; chosen[v] = {}
        for s in subjects:
            train = [i for i in ids if sub_of[i] != s]
            maes = []
            for k, est in enumerate(cfg_est[v]):
                errs = [abs(est[i] - lab[i]) for i in train if est[i] is not None]
                maes.append(np.mean(errs) if errs else np.inf)
            k_best = int(np.argmin(maes))                               # ties -> first in grid order
            chosen[v][s] = k_best
            for i in ids:
                if sub_of[i] == s:
                    loso[v][i] = cfg_est[v][k_best][i]

    # 3. metrics
    M = {name: metrics(clips, pred) for name, pred in [("v1", ref["v1"]), ("peak_counter", ref["peak_counter"])]
         + [(v, loso[v]) for v in V.VARIANTS]}
    v1m = M["v1"]
    elig = {}
    for v in V.VARIANTS:
        m = M[v]
        a = m["all"]["MAE"] is not None and m["all"]["MAE"] <= m["all"]["baseline_MAE"]
        b = m["octave_errors"] <= v1m["octave_errors"]
        c_ = m[">=20"]["within_2"] >= v1m[">=20"]["within_2"]
        d = m["below_20"]["within_2"] >= v1m["below_20"]["within_2"] - 2
        elig[v] = {"a_MAE_le_baseline": bool(a), "b_octave_le_v1": bool(b), "c_ge20_within2_ge_v1": bool(c_),
                   "d_below20_within2_drop_le_2": bool(d), "eligible": bool(a and b and c_ and d)}
    eligible = [v for v in V.VARIANTS if elig[v]["eligible"]]
    selected = min(eligible, key=lambda v: (M[v]["all"]["MAE"], M[v]["octave_errors"], V.VARIANTS.index(v))) if eligible else None

    # 4. candidate-4 clip-by-clip check
    v1_ok = {i for i in ids if ref["v1"][i] is not None and abs(ref["v1"][i] - lab[i]) <= 2}
    c4 = {}
    for v in ("V4_motion_regress", "V14_global_motion"):
        ok = {i for i in ids if loso[v][i] is not None and abs(loso[v][i] - lab[i]) <= 2}
        c4[v] = {"v1_correct_n": len(v1_ok), "still_correct": len(v1_ok & ok),
                 "broken": sorted((i, lab[i], ref["v1"][i], loso[v][i]) for i in v1_ok - ok),
                 "fixed": sorted((i, lab[i], ref["v1"][i], loso[v][i]) for i in ok - v1_ok)}

    cfg_counts = {v: {str(V.CONFIGS[v][k]): sum(1 for s in subjects if chosen[v][s] == k) for k in range(len(V.CONFIGS[v]))}
                  for v in V.VARIANTS}
    res = {"_label": "LOSO on 70 DEVELOPMENT clips -- cross-validated on the development set, not independently confirmed",
           "metrics": M, "eligibility": elig, "selected": selected, "n_variants_tried": len(V.VARIANTS),
           "configs_chosen_per_fold": cfg_counts, "candidate4_check": c4}
    json.dump(res, open(os.path.join(OUT, "metrics.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    json.dump({"selected": selected, "eligibility": elig}, open(os.path.join(OUT, "selection.json"), "w"), indent=1)
    with open(os.path.join(OUT, "per_clip.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["clip_id", "subject", "condition", "label", "band", "v1", "peak_counter"] + V.VARIANTS
                   + [f"{v}_config" for v in V.VARIANTS])
        for c in clips:
            i = c["clip_id"]
            w.writerow([i, c["subject"], c["condition"], c["label"], band(c["label"]), ref["v1"][i], ref["peak_counter"][i]]
                       + [loso[v][i] for v in V.VARIANTS] + [json.dumps(V.CONFIGS[v][chosen[v][c["subject"]]]) for v in V.VARIANTS])
    # trial log (tracked)
    with open(os.path.join(HERE, "trial_log.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["trial", "variant", "what_changed", "why", "config_grid", "configs_chosen_per_fold", "LOSO_MAE", "LOSO_baseline_MAE",
                    "within2_all_of70", "within2_lt12_of11", "within2_12to19_of38", "within2_ge20_of21", "within2_below20_of49",
                    "paced_within2_own_of35", "paced_within2_other", "octave_errors", "spearman_all", "perm_p_all",
                    "no_reading", "cond_a", "cond_b", "cond_c", "cond_d", "eligible", "selected"])
        w.writerow([0, "V3_whiten (design fix)", "grid {3,5,8} -> {6,8,12} bpm before any real-data run",
                    "unit test: k=3 narrower than 30 s Hann main lobe flattened a clean sine", "", "", "", "", "", "", "", "", "",
                    "", "", "", "", "", "", "", "", "", "", "not a data trial", ""])
        for name in ["v1", "peak_counter"] + V.VARIANTS:
            m = M[name]; e = elig.get(name, {})
            w.writerow(["ref" if name in ("v1", "peak_counter") else V.VARIANTS.index(name) + 1, name,
                        WHAT.get(name, ("reference (no configuration)", ""))[0], WHAT.get(name, ("", "reference"))[1],
                        json.dumps(V.CONFIGS.get(name, [])), json.dumps(cfg_counts.get(name, {})),
                        round(m["all"]["MAE"], 3), round(m["all"]["baseline_MAE"], 3), m["all"]["within_2"], m["<12"]["within_2"],
                        m["12-19"]["within_2"], m[">=20"]["within_2"], m["below_20"]["within_2"], m["paced_within_2_own"],
                        m["paced_within_2_other_group"], m["octave_errors"],
                        round(m["spearman_all"]["spearman"], 3) if m["spearman_all"]["spearman"] is not None else "",
                        round(m["spearman_all"]["perm_p_subject_level"], 4) if m["spearman_all"]["perm_p_subject_level"] is not None else "",
                        m["all"]["n_no_reading"], e.get("a_MAE_le_baseline", ""), e.get("b_octave_le_v1", ""),
                        e.get("c_ge20_within2_ge_v1", ""), e.get("d_below20_within2_drop_le_2", ""), e.get("eligible", ""),
                        name == selected])
    print(json.dumps({"selected": selected, "eligibility": elig, "configs": cfg_counts}, indent=1))
    for name in ["v1", "peak_counter"] + V.VARIANTS:
        m = M[name]
        print(f'{name:20s} MAE {m["all"]["MAE"]:.2f} (base {m["all"]["baseline_MAE"]:.2f}) w2 {m["all"]["within_2"]}/70 '
              f'<12 {m["<12"]["within_2"]}/11 12-19 {m["12-19"]["within_2"]}/38 >=20 {m[">=20"]["within_2"]}/21 '
              f'paced own {m["paced_within_2_own"]} other {m["paced_within_2_other_group"]} oct {m["octave_errors"]} '
              f'rho {m["spearman_all"]["spearman"]:.2f} p {m["spearman_all"]["perm_p_subject_level"]:.3f}')


if __name__ == "__main__":
    main()
