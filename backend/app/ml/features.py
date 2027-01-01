from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

FEE_PATTERN = re.compile(
    r"(?i)\b(registration fee|processing fee|training fee|certificate fee|security deposit|"
    r"refundable deposit|pay\s*(?:rs\.?|inr|₹|\$)\s*\d+|upfront payment|onboarding fee|laptop deposit)\b"
)
MESSAGING_ONLY_PATTERN = re.compile(
    r"(?i)\b(whatsapp only|telegram only|contact on whatsapp|dm on telegram|t\.me/|wa\.me/)\b"
)
URGENCY_PATTERN = re.compile(
    r"(?i)\b(urgent hiring|immediate joining today|limited seats|guaranteed placement|"
    r"100%\s*job guarantee|no interview|direct joining|earn\s*₹?\s*\d{2,}k\s*weekly)\b"
)
FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "live.com",
    "rediffmail.com", "proton.me", "protonmail.com", "icloud.com", "aol.com", "mail.com",
    "yandex.com", "zoho.com",
}
URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def combine_emscad_text(df: pd.DataFrame) -> pd.Series:
    cols = ["title", "company_profile", "description", "requirements", "benefits"]
    parts = [df[c].fillna("").astype(str) if c in df.columns else pd.Series("", index=df.index) for c in cols]
    combined = parts[0]
    for p in parts[1:]:
        combined = combined + " " + p
    return combined.str.strip()


def extract_structural_features_df(df: pd.DataFrame) -> pd.DataFrame:
    """Compute lightweight tabular signals aligned with EMSCAD columns and real job payloads."""
    text = combine_emscad_text(df)
    feats = pd.DataFrame(index=df.index)
    feats["telecommuting"] = pd.to_numeric(df.get("telecommuting", 0), errors="coerce").fillna(0).astype(float)
    feats["has_company_logo"] = pd.to_numeric(df.get("has_company_logo", 0), errors="coerce").fillna(0).astype(float)
    feats["has_questions"] = pd.to_numeric(df.get("has_questions", 0), errors="coerce").fillna(0).astype(float)
    feats["missing_company_profile"] = (
        df.get("company_profile", pd.Series("", index=df.index)).fillna("").astype(str).str.strip().eq("").astype(float)
    )
    feats["missing_requirements"] = (
        df.get("requirements", pd.Series("", index=df.index)).fillna("").astype(str).str.strip().eq("").astype(float)
    )
    feats["missing_salary"] = (
        df.get("salary_range", pd.Series("", index=df.index)).fillna("").astype(str).str.strip().eq("").astype(float)
    )
    feats["text_length"] = text.str.len().astype(float)
    feats["exclamation_count"] = text.str.count(r"!").astype(float)
    feats["uppercase_ratio"] = text.apply(
        lambda s: sum(1 for ch in s if ch.isupper()) / max(len(s), 1)
    ).astype(float)
    feats["fee_keyword_hits"] = text.apply(lambda s: float(len(FEE_PATTERN.findall(s))))
    feats["messaging_only_hits"] = text.apply(lambda s: float(len(MESSAGING_ONLY_PATTERN.findall(s))))
    feats["urgency_hits"] = text.apply(lambda s: float(len(URGENCY_PATTERN.findall(s))))
    feats["url_count"] = text.apply(lambda s: float(len(URL_PATTERN.findall(s))))
    return feats


def build_single_job_feature_row(
    title: str,
    description_text: str,
    *,
    company_website: str | None = None,
    work_mode: str = "unknown",
    salary_text: str | None = None,
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "title": title or "",
                "company_profile": company_website or "",
                "description": description_text or "",
                "requirements": "",
                "benefits": "",
                "salary_range": salary_text or "",
                "telecommuting": 1 if work_mode == "remote" else 0,
                "has_company_logo": 1 if company_website else 0,
                "has_questions": 0,
            }
        ]
    )


def compute_binary_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_proba: np.ndarray | None = None) -> dict[str, Any]:
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    fnr = float(fn / (fn + tp)) if (fn + tp) > 0 else 0.0
    auc = None
    pr_auc = None
    if y_proba is not None and len(np.unique(y_true)) == 2:
        try:
            auc = round(float(roc_auc_score(y_true, y_proba)), 4)
        except Exception:
            auc = None
        try:
            pr_auc = round(float(average_precision_score(y_true, y_proba)), 4)
        except Exception:
            pr_auc = None
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": auc,
        "pr_auc": pr_auc,
        "false_positive_rate": round(fpr, 4),
        "false_negative_rate": round(fnr, 4),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "labels": ["legitimate(0)", "fraudulent(1)"],
    }
