"""Shared statistics for the RR final evaluation (exploratory Stage 2 and confirmatory Stage 4)."""
import numpy as np
from scipy.stats import spearmanr

PACER_GROUPS = (8, 12, 20)
N_PERM = 5000
SEED = 2026


def err_metrics(est, lab):
    est = np.asarray(est, float); lab = np.asarray(lab, float); e = est - lab
    n = len(e)
    loo = np.array([np.mean(np.delete(lab, i)) for i in range(n)]) if n > 1 else np.array([np.nan])
    return {"n": int(n), "MAE": float(np.mean(np.abs(e))) if n else None,
            "RMSE": float(np.sqrt(np.mean(e ** 2))) if n else None, "bias": float(e.mean()) if n else None,
            "baseline_LOO_mean_MAE": float(np.mean(np.abs(lab - loo))) if n > 1 else None,
            "baseline_LOO_mean_RMSE": float(np.sqrt(np.mean((lab - loo) ** 2))) if n > 1 else None,
            "within_2bpm": int(np.sum(np.abs(e) <= 2)),
            "LoA": [float(e.mean() - 1.96 * e.std(ddof=1)), float(e.mean() + 1.96 * e.std(ddof=1))] if n > 2 else None}


def subject_perm_spearman(items, n_perm=N_PERM, seed=SEED):
    """items: list of (subject, condition, estimate, label). Shuffles labels BY SUBJECT:
    subject s's estimate for condition c is paired with subject pi(s)'s label for condition c
    (pairs where pi(s) has no such label are dropped in that permutation). Two-sided p."""
    items = [it for it in items if it[2] is not None and it[3] is not None]
    if len(items) < 3:
        return {"n": len(items), "spearman": None, "perm_p_subject_level": None}
    est = np.array([it[2] for it in items], float); lab = np.array([it[3] for it in items], float)
    if np.std(est) == 0 or np.std(lab) == 0:
        return {"n": len(items), "spearman": None, "perm_p_subject_level": None, "note": "constant estimate or label"}
    rho = float(spearmanr(est, lab)[0])
    subj = sorted({it[0] for it in items})
    L = {}
    for s, c, _, l in items:
        L.setdefault(s, {})[c] = l
    rng = np.random.default_rng(seed); hits = 0; done = 0
    for _ in range(n_perm):
        pi = dict(zip(subj, rng.permutation(subj)))
        e2, l2 = [], []
        for s, c, e, _ in items:
            l = L[pi[s]].get(c)
            if l is not None:
                e2.append(e); l2.append(l)
        if len(e2) < 3 or np.std(l2) == 0 or np.std(e2) == 0:
            continue
        done += 1
        hits += abs(spearmanr(e2, l2)[0]) >= abs(rho) - 1e-12
    return {"n": len(items), "n_subjects": len(subj), "spearman": rho,
            "perm_p_subject_level": float((hits + 1) / (done + 1)), "n_perm_valid": done}


def pacer_hits(rows, est_key, ref_key):
    """Within 2 bpm of own reference rate vs within 2 bpm of ANY other group's rate.
    n counts every clip that HAS a reference; a clip with no reading counts as a miss."""
    sel = [r for r in rows if r[ref_key] not in (None, "")]
    got = [r for r in sel if r[est_key] is not None]
    own = sum(abs(r[est_key] - float(r[ref_key])) <= 2 for r in got)
    other = sum(any(abs(r[est_key] - g) <= 2 for g in PACER_GROUPS if g != int(float(r["dial_setting"]))) for r in got)
    return {"n": len(sel), "n_no_reading": len(sel) - len(got), "within_2_own": int(own), "within_2_other_group": int(other)}
