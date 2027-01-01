from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from app.config import get_settings
from app.ml.features import combine_emscad_text, compute_binary_metrics, extract_structural_features_df

logger = logging.getLogger(__name__)


class FraudModelBundle:
    """Wraps a fitted TF-IDF + structural scaler + classifier for CPU-fast inference."""

    def __init__(self, vectorizer: TfidfVectorizer, scaler: StandardScaler, classifier: Any, model_name: str):
        self.vectorizer = vectorizer
        self.scaler = scaler
        self.classifier = classifier
        self.model_name = model_name

    def predict_proba_fraud(self, df: pd.DataFrame) -> np.ndarray:
        text_vec = self.vectorizer.transform(combine_emscad_text(df))
        struct_mat = self.scaler.transform(extract_structural_features_df(df).values)
        X = hstack([text_vec, csr_matrix(struct_mat)], format="csr")
        proba = self.classifier.predict_proba(X)[:, 1]
        return proba


_CACHED_BUNDLE: Optional[FraudModelBundle] = None
_CACHED_PATH: Optional[str] = None


def load_active_fraud_model() -> Optional[FraudModelBundle]:
    global _CACHED_BUNDLE, _CACHED_PATH
    settings = get_settings()
    artifact = settings.models_dir / "active_fraud_model.joblib"
    if not artifact.exists():
        return None
    path_str = str(artifact.resolve())
    if _CACHED_BUNDLE is not None and _CACHED_PATH == path_str:
        return _CACHED_BUNDLE
    try:
        loaded = joblib.load(artifact)
        _CACHED_BUNDLE = loaded
        _CACHED_PATH = path_str
        return loaded
    except Exception as exc:
        logger.warning("Failed to load fraud model artifact %s: %s", artifact, exc)
        return None


def get_dataset_and_model_status() -> dict[str, Any]:
    settings = get_settings()
    dataset_path = settings.emscad_path
    metrics_path = settings.models_dir / "fraud_evaluation.json"
    artifact_path = settings.models_dir / "active_fraud_model.joblib"
    metrics = None
    if metrics_path.exists():
        try:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        except Exception:
            metrics = None
    return {
        "dataset_path": str(dataset_path),
        "dataset_present": dataset_path.exists(),
        "dataset_size_bytes": dataset_path.stat().st_size if dataset_path.exists() else 0,
        "model_trained": artifact_path.exists(),
        "model_artifact_path": str(artifact_path) if artifact_path.exists() else None,
        "latest_evaluation": metrics,
        "instructions": (
            None
            if dataset_path.exists()
            else (
                "Place the real EMSCAD dataset CSV ('fake_job_postings.csv', column 'fraudulent' 0/1) "
                f"at '{dataset_path}' and run scripts\\train_fraud_model.ps1 or POST /api/v1/fraud/train. "
                "No model accuracy metrics are claimed or fabricated before real evaluation."
            )
        ),
    }


def train_and_evaluate_emscad(
    dataset_path: Optional[Path] = None,
    output_dir: Optional[Path] = None,
    *,
    test_size: float = 0.2,
    random_state: int = 42,
    is_test_fixture: bool = False,
) -> dict[str, Any]:
    """Train LogisticRegression, RandomForest, and XGBoost on a real EMSCAD-formatted CSV.

    Never fabricates metrics: raises FileNotFoundError if dataset does not exist.
    """
    settings = get_settings()
    csv_path = dataset_path or settings.emscad_path
    out_dir = output_dir or settings.models_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists():
        raise FileNotFoundError(
            f"EMSCAD dataset not found at {csv_path}. Download 'fake_job_postings.csv' and place it there."
        )

    df = pd.read_csv(csv_path)
    if "fraudulent" not in df.columns:
        raise ValueError("Dataset must contain a binary 'fraudulent' target column (0=real, 1=fraud).")

    raw_rows = int(len(df))
    # Prevent duplicate data leakage across train/test splits
    df["_dedup_text"] = combine_emscad_text(df).str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    df = df.drop_duplicates(subset=["_dedup_text"]).reset_index(drop=True)
    duplicates_removed = raw_rows - int(len(df))

    y = pd.to_numeric(df["fraudulent"], errors="coerce").fillna(0).astype(int).values
    if len(np.unique(y)) < 2:
        raise ValueError("Dataset target 'fraudulent' must contain both classes (0 and 1).")

    train_idx, test_idx = train_test_split(
        np.arange(len(df)),
        test_size=test_size,
        random_state=random_state,
        stratify=y,
    )
    train_df = df.iloc[train_idx].reset_index(drop=True)
    test_df = df.iloc[test_idx].reset_index(drop=True)
    y_train, y_test = y[train_idx], y[test_idx]

    vectorizer = TfidfVectorizer(
        max_features=8000,
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=2 if len(train_df) >= 200 else 1,
        stop_words="english",
    )
    X_train_text = vectorizer.fit_transform(combine_emscad_text(train_df))
    X_test_text = vectorizer.transform(combine_emscad_text(test_df))

    scaler = StandardScaler()
    X_train_struct = scaler.fit_transform(extract_structural_features_df(train_df).values)
    X_test_struct = scaler.transform(extract_structural_features_df(test_df).values)

    X_train = hstack([X_train_text, csr_matrix(X_train_struct)], format="csr")
    X_test = hstack([X_test_text, csr_matrix(X_test_struct)], format="csr")

    pos_count = max(int(y_train.sum()), 1)
    neg_count = max(int(len(y_train) - pos_count), 1)
    scale_pos_weight = float(neg_count / pos_count)

    candidates: dict[str, Any] = {
        "logistic_regression": LogisticRegression(
            max_iter=1000, class_weight="balanced", random_state=random_state
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=150,
            max_depth=20,
            class_weight="balanced_subsample",
            n_jobs=-1,
            random_state=random_state,
        ),
    }
    try:
        from xgboost import XGBClassifier

        candidates["xgboost"] = XGBClassifier(
            n_estimators=180,
            max_depth=6,
            learning_rate=0.08,
            subsample=0.85,
            colsample_bytree=0.8,
            scale_pos_weight=scale_pos_weight,
            eval_metric="logloss",
            n_jobs=4,
            random_state=random_state,
        )
    except Exception as exc:
        logger.warning("XGBoost unavailable, continuing with scikit-learn models: %s", exc)

    results: list[dict[str, Any]] = []
    best_model_name = ""
    best_f1 = -1.0
    best_clf = None

    for name, clf in candidates.items():
        clf.fit(X_train, y_train)
        t0 = time.perf_counter()
        proba = clf.predict_proba(X_test)[:, 1]
        infer_ms = (time.perf_counter() - t0) * 1000.0
        latency_per_sample_ms = round(infer_ms / max(len(test_df), 1), 4)
        preds = (proba >= 0.5).astype(int)
        metrics = compute_binary_metrics(y_test, preds, proba)

        # Optional India-specific slice evaluation when location column exists
        india_slice = None
        if "location" in test_df.columns:
            loc_series = test_df["location"].fillna("").astype(str).str.lower()
            india_mask = loc_series.str.contains(r"\bin\b|india|bengaluru|bangalore|hyderabad|pune|mumbai|delhi|chennai|noida", regex=True).values
            if int(india_mask.sum()) >= 5:
                india_slice = {
                    "rows": int(india_mask.sum()),
                    "positive_rows": int(y_test[india_mask].sum()),
                    **compute_binary_metrics(y_test[india_mask], preds[india_mask], proba[india_mask]),
                }

        entry = {
            "model_name": name,
            "train_rows": int(len(train_df)),
            "test_rows": int(len(test_df)),
            "positive_class_test": int(y_test.sum()),
            "inference_latency_ms_per_sample": latency_per_sample_ms,
            "india_subset_metrics": india_slice,
            **metrics,
        }
        results.append(entry)
        if metrics["f1_score"] > best_f1:
            best_f1 = metrics["f1_score"]
            best_model_name = name
            best_clf = clf

    bundle = FraudModelBundle(vectorizer=vectorizer, scaler=scaler, classifier=best_clf, model_name=best_model_name)
    artifact_path = out_dir / ("fixture_fraud_model.joblib" if is_test_fixture else "active_fraud_model.joblib")
    joblib.dump(bundle, artifact_path)

    report = {
        "dataset_name": csv_path.name,
        "raw_dataset_rows": raw_rows,
        "duplicates_removed_pre_split": duplicates_removed,
        "dataset_rows": int(len(df)),
        "fraud_positive_rows": int(y.sum()),
        "test_size": test_size,
        "random_state": random_state,
        "selected_model": best_model_name,
        "is_test_fixture": is_test_fixture,
        "leakage_guard": "Exact normalized text deduplication applied prior to stratified train/test split.",
        "artifact_path": str(artifact_path),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "models": results,
    }
    if not is_test_fixture:
        (out_dir / "fraud_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        global _CACHED_BUNDLE, _CACHED_PATH
        _CACHED_BUNDLE = bundle
        _CACHED_PATH = str(artifact_path.resolve())
    return report
