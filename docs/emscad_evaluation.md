# EMSCAD Fraud Detection Dataset & Baseline Evaluation

CareerPilot AI strictly refuses to fabricate model accuracy numbers. Until you train on a real labeled recruitment fraud dataset, the UI honestly reports **ML Baseline Not Trained Yet** and relies on rule-based verification, DNS/MX checks, URL analysis, brand impersonation checks, and cross-source corroboration (marking sparse listings as `unverified`).

## How to Train on EMSCAD
1. Obtain the legitimate **Employment Scam Aegean Dataset (EMSCAD)** CSV (`fake_job_postings.csv`, containing the binary `fraudulent` target column: `0` = legitimate, `1` = fraudulent).
   - Reference source: University of the Aegean / Kaggle `real-or-fake-fake-jobposting-prediction`.
2. Place the file at:
   ```
   data/datasets/fake_job_postings.csv
   ```
3. Run the training & evaluation script (CPU-only, completes in ~10–40s on 16 GB RAM):
   ```powershell
   .\scripts\train_fraud_model.ps1
   ```
   Or trigger `POST /api/v1/fraud/train` (or click **Train & Evaluate on EMSCAD** on the **Analytics** page).

## Evaluated Metrics (Held-Out Stratified Split)
The pipeline trains and compares:
- `logistic_regression` (TF-IDF + structural signals, `class_weight="balanced"`)
- `random_forest` (`class_weight="balanced_subsample"`)
- `xgboost` (`scale_pos_weight` tuned to class imbalance)

It saves real metrics to `data/models/fraud_evaluation.json` and records each run in SQLite (`ml_model_runs`):
- Precision
- Recall
- F1-Score
- ROC-AUC
- False-Negative Rate (`FN / (FN + TP)`) — critical for catching recruitment scams!
- Confusion Matrix (`[[TN, FP], [FN, TP]]`)

Note: The automated pytest suite uses a tiny isolated temporary CSV fixture strictly to verify training code mechanics; it is flagged `is_test_fixture=True` and never written to `data/models/fraud_evaluation.json` or reported in the app.
