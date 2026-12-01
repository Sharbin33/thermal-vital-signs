"""
finalize.py -- analysis after the RR v2 batch (MediaPipe + palette LUT).

Writes into OUT (result/flir_dataset_validation by default):
  rr_results_table_v2.csv / .md      per-clip RR table (same format as v1 + new columns)
  noise_floor_comparison.json / .md  real clips vs matched pure-noise control
  noise_floor_comparison.png         distributions side by side
  signal_comparison_gray_vs_lut_*.png  old (gray) vs new (LUT) signal, same ROI/window
  roi_placement_mediapipe.md         MediaPipe detection rate + ROI on/partial/off
  SUMMARY.md                         first line = completed? + verdict

The PASS/FAIL rule is fixed in advance (VERDICT RULE below) and applied
mechanically -- it is a gate for human review, not a substitute for it.
"""
import sys, os, json, csv, datetime
import numpy as np

PROJ = sys.argv[1]
OUT = sys.argv[2]
N_TRIALS = int(sys.argv[3]) if len(sys.argv) > 3 else 500
sys.path.insert(0, PROJ)
from scipy.signal import find_peaks
from scipy.stats import ks_2samp
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import respiratory_rate as rr

SIGDIR = os.path.join(OUT, "signals_v2")
LOW, HIGH = 0.1, 0.5

# Manual visual judgement of the MediaPipe nasal ROI at each clip's analysis-window
# midpoint (roi_placement_mediapipe_24clips.jpg), made 2026-11-24 before this run.
ROI_MP = {
    "112443": "ON", "030212": "ON", "030512": "OFF (chin/neck)", "030810": "ON",
    "031006": "OFF (chin/jaw)", "031046": "OFF (neck)", "031350": "ON", "031632": "ON",
    "031853": "PARTIAL (tilted)", "032135": "OFF (neck)", "032400": "ON", "032628": "ON",
    "032914": "ON", "033127": "ON", "033343": "ON", "033609": "ON", "033847": "ON",
    "034158": "ON", "034415": "ON", "034623": "ON", "034845": "ON", "035055": "ON",
    "035305": "ON", "035505": "PARTIAL (head far back)",
}
ROI_V1 = {"ON": 3, "PARTIAL": 5, "OFF": 16}   # fallback ROI, previous run


def spectral_metrics(filtered, fps):
    """Dominant in-band frequency (bpm) and periodicity = share of in-band power
    within +-0.02 Hz of that peak. Band-limited noise spreads power across the
    band; a real breathing rhythm concentrates it."""
    x = np.asarray(filtered, float)
    n = len(x)
    nfft = max(4096, 1 << int(np.ceil(np.log2(n))))
    p = np.abs(np.fft.rfft(x * np.hanning(n), nfft)) ** 2
    f = np.fft.rfftfreq(nfft, 1.0 / fps)
    band = (f >= LOW) & (f <= HIGH)
    fb, pb = f[band], p[band]
    k = int(np.argmax(pb))
    near = np.abs(fb - fb[k]) <= 0.02
    return float(fb[k] * 60), float(pb[near].sum() / pb.sum())


def peak_rr(sig, fps):
    """Exactly the respiratory_rate.py path: z-score -> bandpass -> find_peaks -> RR."""
    z = (sig - sig.mean()) / sig.std()
    filt = rr._bandpass_filter(z, fps, low_hz=LOW, high_hz=HIGH, order=3)
    prom = 0.3 * np.std(filt) if np.std(filt) > 0 else 0.1
    pk, _ = find_peaks(filt, distance=max(int(fps * 1.0), 1), prominence=max(prom, 0.05))
    if len(pk) < 3:
        return None, filt
    span = (pk[-1] - pk[0]) / fps
    return ((len(pk) - 1) / span * 60.0 if span > 0 else None), filt


def main():
    R = json.load(open(os.path.join(OUT, "rr_results_v2.json")))
    names = sorted(R)
    rows, real = [], []
    for nme in names:
        v = R[nme]
        key = nme[14:20] if nme.startswith("FLIR_2026112") else nme[14:20]
        npz = os.path.join(SIGDIR, nme[:-4] + ".npz")
        fft_bpm = per = None
        n_samp = fps = None
        if os.path.exists(npz):
            d = np.load(npz)
            fps = float(d["fps"]); n_samp = len(d["filtered"])
            fft_bpm, per = spectral_metrics(d["filtered"], fps)
        rrb = v.get("respiratory_rate_bpm")
        agree = (rrb is not None and fft_bpm is not None and abs(rrb - fft_bpm) <= 2.0)
        a, b = v.get("analysis_window_s") or [None, None]
        fz = v.get("freeze_spans") or []
        rows.append({
            "file": nme, "duration_s": v.get("duration_seconds"),
            "freeze": "; ".join(f'{s["start_s"]}-{s["end_s"]}s' for s in fz) if fz else "no",
            "analysed_window_s": f"{a:.1f}-{b:.1f}" if a is not None else "",
            "effective_s": v.get("effective_duration_seconds"),
            "RR_bpm": rrb, "breaths": v.get("total_breaths"), "RR_confidence": v.get("confidence"),
            "FFT_bpm": None if fft_bpm is None else round(fft_bpm, 1),
            "peak_vs_FFT_agree_2bpm": "yes" if agree else "NO",
            "periodicity": None if per is None else round(per, 3),
            "mediapipe_detection_rate": v.get("mediapipe_detection_rate"),
            "roi_mid_manual": ROI_MP.get(key, "?"),
            "intensity_mode": v.get("intensity_mode"),
            "error": v.get("error") or "",
            "pulse": "n/a (pulse_rate.py not built)",
        })
        if n_samp:
            real.append(dict(name=nme, rr=rrb, fft=fft_bpm, per=per, agree=agree, n=n_samp, fps=fps))

    with open(os.path.join(OUT, "rr_results_table_v2.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    md = ["| # | clip | dur s | freeze | analysed s | RR bpm | conf | FFT bpm | peak≈FFT | periodicity | MP det | ROI (mid) |",
          "|--|--|--|--|--|--|--|--|--|--|--|--|"]
    for i, r in enumerate(rows, 1):
        md.append(f'| {i} | {r["file"][5:20]} | {r["duration_s"]} | {r["freeze"]} | {r["analysed_window_s"]} | '
                  f'{r["RR_bpm"]} | {r["RR_confidence"]} | {r["FFT_bpm"]} | {r["peak_vs_FFT_agree_2bpm"]} | '
                  f'{r["periodicity"]} | {r["mediapipe_detection_rate"]} | {r["roi_mid_manual"]} |')
    flags = [r for r in rows if r["RR_bpm"] is not None and not (6 <= r["RR_bpm"] <= 30)]
    md.append("")
    md.append("Physiologically implausible (outside 6-30 bpm): " + (", ".join(f'{r["file"]} ({r["RR_bpm"]})' for r in flags) if flags else "none"))
    failed = [r for r in rows if r["RR_bpm"] is None]
    md.append("No RR returned: " + (", ".join(f'{r["file"]}: {r["RR_confidence"]} {r["error"]}' for r in failed) if failed else "none"))
    open(os.path.join(OUT, "rr_results_table_v2.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")

    # ---- noise-floor control: matched length + fps per clip, same pipeline ----
    rng = np.random.default_rng(0)
    noise = []
    for t in range(N_TRIALS):
        c = real[t % len(real)]
        x = rng.standard_normal(c["n"])
        nrr, filt = peak_rr(x, c["fps"])
        nfft_bpm, nper = spectral_metrics(filt, c["fps"])
        noise.append(dict(rr=nrr, fft=nfft_bpm, per=nper,
                          agree=(nrr is not None and abs(nrr - nfft_bpm) <= 2.0)))

    real_rr = np.array([c["rr"] for c in real if c["rr"] is not None], float)
    noise_rr = np.array([c["rr"] for c in noise if c["rr"] is not None], float)
    real_per = np.array([c["per"] for c in real], float)
    noise_per = np.array([c["per"] for c in noise], float)
    n5, n95 = np.percentile(noise_rr, [5, 95])
    per95 = float(np.percentile(noise_per, 95))
    frac_rr_outside = float(np.mean((real_rr < n5) | (real_rr > n95))) if len(real_rr) else 0.0
    frac_per_above = float(np.mean(real_per > per95))
    ks = ks_2samp(real_rr, noise_rr) if len(real_rr) > 1 else None
    real_agree = int(sum(c["agree"] for c in real)); noise_agree = float(np.mean([c["agree"] for c in noise]))

    # VERDICT RULE (fixed before results were seen):
    #  Gate A (RR distribution): >=50% of real clips' RR fall outside the noise 5-95% RR interval
    #  Gate B (periodicity):     >=50% of real clips' periodicity exceed the noise 95th percentile
    #  PASS = A and B.  FAIL = neither.  MIXED = exactly one (treated as NOT passed).
    gate_a = frac_rr_outside >= 0.5
    gate_b = frac_per_above >= 0.5
    verdict = "PASS" if (gate_a and gate_b) else ("FAIL" if not (gate_a or gate_b) else "MIXED (not passed)")

    stats = {
        "n_real_clips": len(real), "n_real_with_rr": int(len(real_rr)),
        "n_noise_trials": N_TRIALS, "n_noise_with_rr": int(len(noise_rr)),
        "real_rr_mean": round(float(real_rr.mean()), 2), "real_rr_sd": round(float(real_rr.std()), 2),
        "real_rr_p5_p95": [round(float(x), 1) for x in np.percentile(real_rr, [5, 95])],
        "noise_rr_mean": round(float(noise_rr.mean()), 2), "noise_rr_sd": round(float(noise_rr.std()), 2),
        "noise_rr_p5_p95": [round(float(n5), 1), round(float(n95), 1)],
        "ks_stat": None if ks is None else round(float(ks.statistic), 3),
        "ks_p": None if ks is None else float(ks.pvalue),
        "frac_real_rr_outside_noise_5_95": round(frac_rr_outside, 3),
        "real_periodicity_median": round(float(np.median(real_per)), 3),
        "noise_periodicity_median": round(float(np.median(noise_per)), 3),
        "noise_periodicity_p95": round(per95, 3),
        "frac_real_periodicity_above_noise_p95": round(frac_per_above, 3),
        "real_peak_fft_agree": f"{real_agree}/{len(real)}",
        "noise_peak_fft_agree_rate": round(noise_agree, 3),
        "v1_peak_fft_agree": "5/24",
        "gate_A_rr_distribution": gate_a, "gate_B_periodicity": gate_b, "verdict": verdict,
    }
    json.dump(stats, open(os.path.join(OUT, "noise_floor_comparison.json"), "w"), indent=1)

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    bins = np.linspace(5, 35, 31)
    ax[0].hist(noise_rr, bins, density=True, alpha=.5, label=f"noise control (n={len(noise_rr)})", color="grey")
    ax[0].hist(real_rr, bins, density=True, alpha=.7, label=f"real clips (n={len(real_rr)})", color="tab:red")
    ax[0].axvspan(n5, n95, color="grey", alpha=.12, label="noise 5-95%")
    ax[0].set_xlabel("peak-count RR (bpm)"); ax[0].set_title("RR: real vs pure noise"); ax[0].legend()
    pb = np.linspace(0, 1, 41)
    ax[1].hist(noise_per, pb, density=True, alpha=.5, color="grey", label="noise control")
    ax[1].hist(real_per, pb, density=True, alpha=.7, color="tab:red", label="real clips")
    ax[1].axvline(per95, color="k", ls="--", label="noise 95th pct")
    ax[1].set_xlabel("periodicity (share of in-band power at dominant peak)"); ax[1].set_title("Periodicity: real vs noise"); ax[1].legend()
    fig.suptitle(f"Noise-floor gate after MediaPipe + palette LUT -> {verdict}")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "noise_floor_comparison.png"), dpi=120); plt.close(fig)

    # ---- gray vs LUT signal comparison, same ROI + window ----
    plotted = []
    for key in ["032628", "031350", "033847"]:
        nme = next((n for n in names if key in n), None)
        npz = nme and os.path.join(SIGDIR, nme[:-4] + ".npz")
        if not npz or not os.path.exists(npz):
            continue
        d = np.load(npz); fps = float(d["fps"]); t = float(d["t0"]) + np.arange(len(d["lut_raw"])) / fps
        g, l = d["gray_raw"].astype(float), d["lut_raw"].astype(float)
        zg, zl = (g - g.mean()) / g.std(), (l - l.mean()) / l.std()
        fg = rr._bandpass_filter(zg, fps, LOW, HIGH, 3); fl = rr._bandpass_filter(zl, fps, LOW, HIGH, 3)
        fig, ax = plt.subplots(3, 1, figsize=(13, 9), sharex=True)
        ax[0].plot(t, zg, lw=.8, color="tab:blue", label="OLD: BGR2GRAY (z-scored)")
        ax[0].plot(t, zl, lw=.8, color="tab:red", alpha=.8, label="NEW: palette-LUT pseudo-intensity (z-scored)")
        ax[0].legend(loc="upper right"); ax[0].set_title(f"{nme}: raw ROI signal, same ROI & window")
        ax[1].plot(t, fg, color="tab:blue"); ax[1].set_title(f"OLD gray, bandpassed 0.1-0.5 Hz  (FFT peak {spectral_metrics(fg, fps)[0]:.1f} bpm, periodicity {spectral_metrics(fg, fps)[1]:.2f})")
        ax[2].plot(t, fl, color="tab:red"); ax[2].plot(t[d["peaks"]], fl[d["peaks"]], "kx", label="detected breaths")
        ax[2].set_title(f"NEW LUT, bandpassed 0.1-0.5 Hz  (FFT peak {spectral_metrics(fl, fps)[0]:.1f} bpm, periodicity {spectral_metrics(fl, fps)[1]:.2f})")
        ax[2].legend(loc="upper right"); ax[2].set_xlabel("time (s)")
        fig.tight_layout(); fn = f"signal_comparison_gray_vs_lut_{key}.png"
        fig.savefig(os.path.join(OUT, fn), dpi=110); plt.close(fig); plotted.append(fn)

    # ---- ROI placement file ----
    cnt = {"ON": 0, "PARTIAL": 0, "OFF": 0}
    for k, lab in ROI_MP.items():
        cnt[lab.split()[0]] += 1
    det = [r["mediapipe_detection_rate"] for r in rows if r["mediapipe_detection_rate"] is not None]
    roi_md = [
        "# MediaPipe ROI placement (manual visual check at analysis-window midpoint)",
        f"MediaPipe 0.10.14 active. Face-mesh detection rate per clip: median {np.median(det):.3f}, min {min(det):.3f}.",
        f"ROI on nose/mouth: ON {cnt['ON']}/24, PARTIAL {cnt['PARTIAL']}/24, OFF {cnt['OFF']}/24 "
        f"(previous run, warm-blob fallback: ON {ROI_V1['ON']}, PARTIAL {ROI_V1['PARTIAL']}, OFF {ROI_V1['OFF']}).",
        "Judged by eye from roi_placement_mediapipe_24clips.jpg (one frame per clip) -- not an automated metric.",
        "When MediaPipe misses a frame, the last face-mesh ROI is held (no jump to the whole-frame fallback).", "",
        "| clip | MP detection rate | ROI (mid) |", "|--|--|--|",
    ] + [f'| {r["file"][5:20]} | {r["mediapipe_detection_rate"]} | {r["roi_mid_manual"]} |' for r in rows]
    open(os.path.join(OUT, "roi_placement_mediapipe.md"), "w", encoding="utf-8").write("\n".join(roi_md) + "\n")

    # ---- noise comparison md ----
    s = stats
    nf = [
        "# Noise-floor gate (RR) after MediaPipe + palette LUT",
        "",
        f"| | real clips (n={s['n_real_with_rr']}) | pure-noise control ({s['n_noise_trials']} trials, matched length+fps) |",
        "|--|--|--|",
        f"| peak-count RR mean ± SD | {s['real_rr_mean']} ± {s['real_rr_sd']} bpm | {s['noise_rr_mean']} ± {s['noise_rr_sd']} bpm |",
        f"| RR 5-95% range | {s['real_rr_p5_p95'][0]}-{s['real_rr_p5_p95'][1]} | {s['noise_rr_p5_p95'][0]}-{s['noise_rr_p5_p95'][1]} |",
        f"| periodicity median | {s['real_periodicity_median']} | {s['noise_periodicity_median']} (95th pct {s['noise_periodicity_p95']}) |",
        f"| peak-count vs FFT agree (±2 bpm) | {s['real_peak_fft_agree']} (v1: 5/24) | {100*s['noise_peak_fft_agree_rate']:.0f}% of trials |",
        "",
        f"KS test real vs noise RR: D={s['ks_stat']}, p={s['ks_p']:.3g}",
        f"Gate A — real RR outside noise 5-95%: {100*s['frac_real_rr_outside_noise_5_95']:.0f}% of clips (need ≥50%) -> {'met' if gate_a else 'NOT met'}",
        f"Gate B — real periodicity above noise 95th pct: {100*s['frac_real_periodicity_above_noise_p95']:.0f}% of clips (need ≥50%; ~5% expected by chance) -> {'met' if gate_b else 'NOT met'}",
        f"**Verdict: {verdict}** (rule fixed before results: PASS = A and B; MIXED counts as not passed)",
        "",
        "Previous run (fallback ROI + BGR2GRAY): real 18.5 ± 2.1 bpm vs noise 20.2 ± 1.4 bpm (500 trials, 8 fps x 85 s).",
        "Caveat: healthy resting RR (12-20 bpm) naturally overlaps the noise mean (~20 bpm), so Gate A alone can fail",
        "even for a working pipeline; Gate B (periodicity) is the more discriminating test. Both are reported.",
    ]
    open(os.path.join(OUT, "noise_floor_comparison.md"), "w", encoding="utf-8").write("\n".join(nf) + "\n")

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    plain = {"PASS": "PASS — real clips now separate from the noise floor on both gates.",
             "FAIL": "FAIL — real clips still do NOT separate from the noise floor on either gate.",
             }.get(verdict, f"NOT PASSED (mixed) — only one of the two gates was met (A={gate_a}, B={gate_b}).")
    summ = [
        f"**JOB COMPLETED ({now}) — VERDICT: {plain}**",
        "",
        f"- Real clips RR: {s['real_rr_mean']} ± {s['real_rr_sd']} bpm (n={s['n_real_with_rr']}) | noise control: {s['noise_rr_mean']} ± {s['noise_rr_sd']} bpm ({s['n_noise_with_rr']}/{N_TRIALS} trials gave a rate)",
        f"- Gate A (RR outside noise 5-95%): {100*s['frac_real_rr_outside_noise_5_95']:.0f}% of clips — {'met' if gate_a else 'not met'}",
        f"- Gate B (periodicity > noise 95th pct): {100*s['frac_real_periodicity_above_noise_p95']:.0f}% of clips — {'met' if gate_b else 'not met'}",
        f"- Peak-count vs FFT agreement: {s['real_peak_fft_agree']} clips (was 5/24); noise agrees in {100*s['noise_peak_fft_agree_rate']:.0f}% of trials",
        f"- MediaPipe ROI (manual, mid-clip): ON {cnt['ON']} / PARTIAL {cnt['PARTIAL']} / OFF {cnt['OFF']} of 24 (was 3/5/16)",
        f"- Physiologically implausible RR flagged: {len(flags)}; clips with no RR: {len(failed)}",
        "",
        "Verdict is computed mechanically by a rule fixed before the run (see noise_floor_comparison.md) — review before acting.",
        "Not done (by instruction): pulse_rate.py, correlation analysis, DATASET_LOCATION.md.",
        "",
        "Files: noise_floor_comparison.md/.png/.json, rr_results_table_v2.md/.csv, roi_placement_mediapipe.md,",
        "roi_placement_mediapipe_24clips.jpg, " + ", ".join(plotted) + ", run/overnight.log",
    ]
    open(os.path.join(OUT, "SUMMARY.md"), "w", encoding="utf-8").write("\n".join(summ) + "\n")
    print("\n".join(summ))


if __name__ == "__main__":
    main()
