# Hyperparameter Tuning Report

Samples: 32. All numbers are nested cross-validation (outer folds only).

## Before vs after (B = new features default, C = new features tuned)

| Model | MAE B | MAE C | MAE improv % | RMSE B | RMSE C | RMSE improv % | R2 B | R2 C | R2 change |
|---|---|---|---|---|---|---|---|---|---|
| Random Forest | 1.73 | 1.68 | 2.5 | 2.10 | 2.05 | 2.2 | -0.18 | -0.13 | +0.05 |
| Gradient Boosting | 2.04 | 1.72 | 15.8 | 2.38 | 2.12 | 11.0 | -0.51 | -0.20 | +0.32 |
| XGBoost | 1.94 | 1.65 | 14.7 | 2.40 | 2.04 | 15.0 | -0.54 | -0.11 | +0.43 |
| Ensemble | 1.90 | 1.69 | 11.4 | 2.27 | 2.06 | 9.2 | -0.38 | -0.14 | +0.24 |

## Where the gain came from

| Model | A to B (new features) MAE % | B to C (tuning) MAE % | Wilcoxon p (B vs C) |
|---|---|---|---|
| Random Forest | 0.3 | 2.5 | 0.651 |
| Gradient Boosting | -4.1 | 15.8 | 0.019 |
| XGBoost | 5.3 | 14.7 | 0.172 |
| Ensemble | 0.2 | 11.4 | 0.134 |

## Videos within tolerance of the reference RR

| Model | within 2 bpm (B) | within 2 bpm (C) | within 3 bpm (B) | within 3 bpm (C) |
|---|---|---|---|---|
| Random Forest | 62% | 69% | 81% | 81% |
| Gradient Boosting | 56% | 66% | 69% | 81% |
| XGBoost | 56% | 66% | 69% | 78% |
| Ensemble | 59% | 69% | 72% | 81% |

## Chosen hyperparameters

- **Random Forest**: {'n_estimators': 300, 'min_samples_split': 8, 'min_samples_leaf': 3, 'max_features': 'sqrt', 'max_depth': 12}
- **Gradient Boosting**: {'subsample': 0.7, 'n_estimators': 100, 'min_samples_leaf': 4, 'max_depth': 4, 'learning_rate': 0.01}
- **XGBoost**: {'subsample': 0.7, 'reg_lambda': 5, 'n_estimators': 100, 'max_depth': 5, 'learning_rate': 0.01, 'colsample_bytree': 1.0}

## Top 3 features per tuned model

- Random Forest: num_peaks (0.27), interval_bpm (0.16), peak_bpm (0.14)
- Gradient Boosting: num_peaks (0.36), interval_bpm (0.15), welch_bpm (0.14) (includes a new signal-method feature)
- XGBoost: interval_bpm (0.26), num_peaks (0.25), peak_bpm (0.12)

## Honest conclusion

Ensemble MAE changed by 11.4% from tuning and 0.2% from the new features.
The tuning change is NOT statistically significant on 32 videos (Wilcoxon p >= 0.05 or unavailable). Treat it as a small or uncertain change and collect more data before claiming improvement.

![MAE](tuning_mae_bar.png)

![Pred vs ref](tuning_pred_vs_ref.png)
