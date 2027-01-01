from __future__ import annotations

import logging
from typing import Optional

from app.config import get_settings

logger = logging.getLogger(__name__)

_PIPELINE = None
_LOAD_ATTEMPTED = False


def get_transformer_status() -> dict[str, object]:
    settings = get_settings()
    installed = False
    try:
        import transformers  # noqa: F401

        installed = True
    except ImportError:
        installed = False
    return {
        "enabled": settings.enable_transformer_fraud_classifier,
        "installed": installed,
        "model_name": settings.transformer_fraud_model_name,
        "loaded": _PIPELINE is not None,
    }


def score_text_with_transformer(text: str) -> tuple[Optional[float], Optional[str]]:
    """Optional lightweight CPU transformer text signal.

    Returns (risk_score_0_to_1, model_name) when enabled and installed, else (None, None).
    Note: Generic sentiment models are ONLY treated as weak linguistic signals, never standalone fraud proof.
    """
    global _PIPELINE, _LOAD_ATTEMPTED
    settings = get_settings()
    if not settings.enable_transformer_fraud_classifier:
        return None, None
    if _LOAD_ATTEMPTED and _PIPELINE is None:
        return None, None
    if _PIPELINE is None:
        _LOAD_ATTEMPTED = True
        try:
            from transformers import pipeline

            _PIPELINE = pipeline(
                "text-classification",
                model=settings.transformer_fraud_model_name,
                device=-1,  # CPU only
                truncation=True,
                max_length=512,
            )
        except Exception as exc:
            logger.warning("Transformer classifier unavailable: %s", exc)
            _PIPELINE = None
            return None, None
    try:
        result = _PIPELINE((text or "")[:1500])[0]
        label = str(result.get("label") or "").upper()
        conf = float(result.get("score") or 0.5)
        # Map negative/fraud label conservatively into a [0, 1] auxiliary signal
        if "FAKE" in label or "FRAUD" in label or "SPAM" in label or "LABEL_1" in label:
            return round(conf, 4), settings.transformer_fraud_model_name
        if "NEG" in label:
            return round(conf * 0.5, 4), settings.transformer_fraud_model_name
        return round((1.0 - conf) * 0.5, 4), settings.transformer_fraud_model_name
    except Exception as exc:
        logger.warning("Transformer inference failed: %s", exc)
        return None, None
