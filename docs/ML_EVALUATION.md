# CareerPilot AI — ML Evaluation Report (Stage 7)

## Current Real Dataset Status
- **EMSCAD Dataset (`data/datasets/fake_job_postings.csv`)**: **NOT PRESENT** on disk.
- **Production Fraud ML Model (`data/models/active_fraud_model.joblib`)**: **NOT TRAINED**.
- **Reported Production Accuracy / F1 / PR-AUC**: **None claimed.** CareerPilot AI strictly refuses to fabricate ML metrics without real labeled data.

## Implemented Evaluation Pipeline (`backend/app/ml/train_fraud_model.py`)
Once a legitimate labeled EMSCAD-formatted CSV (column `fraudulent`: 0/1) is placed at `data/datasets/fake_job_postings.csv`, `.\scripts\train_fraud_model.ps1` or `POST /api/v1/fraud/train` executes:

1. **Leakage Prevention**: Exact normalized text deduplication (`title + company_profile + description + requirements + benefits`) **before** stratified train/test splitting.
2. **Candidate Models**:
   - `logistic_regression` (TF-IDF + structural signals, `class_weight="balanced"`)
   - `random_forest` (`class_weight="balanced_subsample"`)
   - `xgboost` (`scale_pos_weight = neg / pos`)
3. **Computed Metrics on Held-Out Test Split**:
   - Accuracy
   - Precision
   - Recall
   - F1-Score
   - PR-AUC (`average_precision_score`)
   - ROC-AUC (`roc_auc_score`)
   - False-Positive Rate (`FP / (FP + TN)`)
   - False-Negative Rate (`FN / (FN + TP)`)
   - Confusion Matrix (`[[TN, FP], [FN, TP]]`)
   - Inference latency (`ms/sample`)
   - Optional **India-specific subset evaluation** when the `location` column contains ≥ 5 matching India rows.

## Pipeline Verification on Isolated Unit-Test Fixture
`test_ml_stage7_metrics_leakage_guard_and_india_slice` verified against a temporary **52-row synthetic CSV fixture** (with 2 intentional exact duplicates):
- Correctly removed `2` duplicate rows pre-split (`dataset_rows = 50`).
- Returned all required fields (`accuracy`, `precision`, `recall`, `f1_score`, `pr_auc`, `false_positive_rate`, `false_negative_rate`, `confusion_matrix`, `inference_latency_ms_per_sample`, `india_subset_metrics`).
- Marked `is_test_fixture=True` and **never saved** to `data/models/fraud_evaluation.json` or surfaced as real ML performance.

## Semantic Matching Engine Status
- `sentence-transformers` is optional (`backend/requirements-optional.txt`) and **not installed** in the default lean CPU environment.
- Active engine honestly reported everywhere as **`tfidf_fallback`**.
