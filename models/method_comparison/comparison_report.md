# Respiratory Rate Estimation: Signal Processing & Machine Learning Method Comparison

**Evaluation Protocol:** Leave-One-Subject-Out Cross-Validation (LOSO CV) on 32 thermal video segments across 4 subjects.

## 1. Full Method Comparison Table

| Approach | Type | Pooled MAE | Pooled RMSE | Pooled $R^2$ | Subj1 MAE | Subj2 MAE | Subj3 MAE | Subj4 MAE ($N=2$) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Peak Detection + RF (4 feat) | RF+LOSO (held-out) | 1.53 | 1.91 | +0.02 | 1.78 | 1.68 | 1.12 | 1.53 |
| Autocorrelation + RF (4 feat) | RF+LOSO (held-out) | 1.50 | 1.94 | -0.01 | 1.66 | 1.82 | 1.20 | 0.67 |
| Welch PSD + RF (3 feat) | RF+LOSO (held-out) | 1.38 | 2.01 | -0.08 | 1.54 | 1.56 | 1.25 | 0.34 |
| **CWT + RF (3 feat)** | RF+LOSO (held-out) | **1.30** | **1.70** | **+0.23** | 1.71 | 1.36 | 0.96 | 0.72 |
| Combined + RF (14 feat) | RF+LOSO (held-out) | 1.45 | 1.80 | +0.13 | 1.87 | 1.60 | 0.96 | 1.04 |
| *Raw Peak Detection* | Formula (in-sample) | 2.43 | 3.19 | -1.72 | 3.21 | 2.16 | 1.65 | 3.72 |
| *Raw Autocorrelation* | Formula (in-sample) | 8.08 | 8.65 | -18.98 | 7.26 | 8.44 | 8.54 | 8.11 |
| *Raw Welch PSD* | Formula (in-sample) | 6.38 | 7.16 | -12.70 | 7.19 | 5.71 | 5.43 | 10.35 |
| *Raw CWT* | Formula (in-sample) | 6.62 | 7.66 | -14.69 | 7.16 | 5.97 | 6.44 | 8.12 |
| *Consensus Median* | Formula (in-sample) | 5.51 | 6.41 | -9.96 | 5.70 | 5.40 | 4.91 | 8.12 |

*Note: 'RF+LOSO (held-out)' indicates genuine out-of-fold generalization across unseen subjects. 'Formula (in-sample)' indicates fixed deterministic estimators with zero learnable parameters evaluated across the full cohort without subject holdout.*

## 2. Signal-Tracking Diagnostic (RF Ensembles)

To determine whether Random Forest models genuinely track respiratory rate variation or collapse toward the cohort mean (given the narrow ground truth distribution: $\mu = 18.33\text{ bpm}, \sigma = 1.93\text{ bpm}$), we examine out-of-fold prediction dispersion and correlation:

| Model | Pred Std (bpm) | Pred Range [min, max] | Correlation ($r$) with True RR | Diagnostic Assessment |
| :--- | :---: | :---: | :---: | :--- |
| Peak Detection + RF | 0.99 | [16.43, 20.40] | +0.278 | Moderate signal tracking; significant contraction toward center |
| Autocorrelation + RF | 0.75 | [16.70, 19.59] | +0.190 | Largely shrinkage toward mean; weak correlation with ground truth |
| Welch PSD + RF | 1.20 | [15.76, 20.86] | +0.249 | Moderate dispersion but elevated residual noise (negative $R^2$) |
| CWT + RF | 1.14 | [15.91, 20.77] | +0.491 | **Genuine signal tracking**; highest correlation ($r=0.491$) and best dynamic range |
| Combined + RF | 0.84 | [16.44, 20.04] | +0.367 | Excess shrinkage; feature proliferation degrades sensitivity vs CWT alone |

## 3. Explanatory Mechanism: Sub-Harmonic Frequency Locking

Analysis of the raw signal-processing formulas reveals why frequency-domain methods fail when applied directly without machine learning:

| Raw Method | Mean Bias (bpm) | Mean Ratio (Pred/True) | Videos Locked to Half-Rate (Ratio 0.40–0.65) | Primary Failure Mode |
| :--- | :---: | :---: | :---: | :--- |
| Raw Peak Detection | -1.28 | 0.94 | 1/32 (3.1%) | Low frequency drift; temporal peak miscounting |
| Raw Autocorrelation | -8.00 | 0.57 | 21/32 (65.6%) | **Severe sub-harmonic locking**; lags correspond to 2x breathing period |
| Raw Welch PSD | -4.98 | 0.73 | 14/32 (43.8%) | Spectral leakage & low-frequency thermal fluctuation dominant peak |
| Raw CWT | -6.04 | 0.67 | 14/32 (43.8%) | Wavelet energy centroid captures half-frequency respiratory harmonic |

## 4. Headline Result

> **CWT + RF achieves 1.30 bpm MAE ($r=0.491, R^2=+0.23$) under subject-independent LOSO CV, a 46.5% MAE reduction versus the best raw signal-processing baseline (Peak Detection, 2.43 bpm MAE), and outperforms the median-consensus baseline (5.51 bpm MAE), though the consensus baseline is itself compromised by 3 of 4 methods sharing a sub-harmonic locking failure mode.**

## 5. Visualizations

### Figure 1: Pooled MAE Across All Evaluated Approaches

![Method Comparison MAE](method_comparison_mae.png)


### Figure 2: CWT + RF Out-of-Fold Predictions vs. Ground Truth

![CWT + RF Predictions](cwt_rf_pred_vs_true.png)


## 6. Discussion & Critical Findings

### 6.1 Dataset Size and LOSO Fold-4 Statistical Limits

The evaluation cohort consists of 32 segments across 4 subjects (Subject 1: 10, Subject 2: 10, Subject 3: 10, Subject 4: 2). While pooled metrics across all 32 out-of-fold predictions reflect genuine subject holdout, Fold 4 evaluates only 2 segments. Fold 4 metrics must not be interpreted as statistically meaningful in isolation, though their inclusion in the pooled metric preserves complete cohort accounting.

### 6.2 Dominance of the Inter-Subject Difficulty Gap

A critical finding that must frame all algorithmic conclusions is the magnitude of subject physiological variance:
- Across the single-method RF models, the gap between the hardest subject (Subject 1: 1.54–1.78 bpm MAE) and the easiest subject (Subject 3: 0.96–1.25 bpm MAE) is **0.75 bpm**.
- In the Combined + RF model, this subject gap widens to **0.92 bpm** (Subject 1: 1.87 bpm vs Subject 3: 0.96 bpm).
- In comparison, the performance spread between the best ML combination (CWT + RF: 1.30 bpm) and the worst ML combination (Peak + RF: 1.53 bpm) is only **0.23 bpm**.
- **Conclusion:** The subject-difficulty gap is **3 to 4 times larger** than the algorithm gap. With $N=4$ subjects, claims of an optimal algorithm carry inherent uncertainty; evaluation on a 5th subject could plausibly alter the ranking. Algorithmic benchmarking must never obscure physiological heterogeneity.

### 6.3 Honest Methodological Contrast: LOSO vs. Leaky RepeatedKFold

In earlier dissertation tuning experiments, RepeatedKFold cross-validation yielded negative $R^2$ values ranging from $-0.11$ to $-0.38$ on this exact dataset. Under Leave-One-Subject-Out validation, positive $R^2$ scores emerge (Peak + RF: $+0.02$, Combined + RF: $+0.13$, CWT + RF: $+0.23$).
This difference should **not** be misattributed to the superiority of the new features. Rather, it reflects validation methodology: RepeatedKFold randomly mixed segments from the same subject into train and test folds, introducing high fold-to-fold baseline variance that distorted total sum of squares calculations. LOSO isolates individual subject physiological baselines cleanly, providing a more coherent evaluation of cross-subject generalization.

### 6.4 Overfitting in High-Dimensional Feature Combinations

Concatenating all 14 features into a single model (**Combined + RF**) resulted in an MAE of **1.45 bpm** and $R^2$ of **+0.13**, underperforming the 3-feature CWT + RF model (1.30 bpm, $R^2 = +0.23$). In each LOSO fold, training sets contain only 22 to 30 video segments. A 14-feature vector on ~25 samples yields an unfavorable feature-to-sample ratio ($\approx 1:2$). The Random Forest trees split on noisy, lower-fidelity features from autocorrelation and peak intervals, diluting the sharp time-frequency representation of CWT.

### 6.5 The Sub-Harmonic Disambiguation Role of Random Forest

The diagnostic investigation resolves why machine learning is indispensable for spectral respiratory rate estimation from short thermal videos. Raw Welch, CWT, and Autocorrelation methods lock onto half-rate sub-harmonics in 44% to 66% of cases due to the short 10-second observation window and asymmetric breathing cycles. When CWT's multi-scale power distribution is provided as features, Random Forest acts as a non-linear classifier that disambiguates whether a detected peak is the fundamental or a sub-harmonic. While this interpretation is strongly supported by the 44% locking diagnostic, it remains a hypothesis grounded in signal physics that warrants verification on longer duration thermal recordings.
