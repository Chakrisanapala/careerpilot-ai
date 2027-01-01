from __future__ import annotations

import logging
from typing import Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import get_settings

logger = logging.getLogger(__name__)

_MODEL = None
_LOAD_TRIED = False


def _try_load_sentence_transformer():
    global _MODEL, _LOAD_TRIED
    settings = get_settings()
    if not settings.enable_semantic_embeddings:
        return None
    if _LOAD_TRIED:
        return _MODEL
    _LOAD_TRIED = True
    try:
        from sentence_transformers import SentenceTransformer

        _MODEL = SentenceTransformer(settings.embedding_model_name, device="cpu")
        logger.info("Loaded SentenceTransformer model: %s (CPU)", settings.embedding_model_name)
    except Exception as exc:
        logger.info("SentenceTransformer unavailable (%s); using transparent TF-IDF cosine fallback.", exc)
        _MODEL = None
    return _MODEL


def get_embedding_engine_status() -> dict[str, object]:
    settings = get_settings()
    installed = False
    try:
        import sentence_transformers  # noqa: F401

        installed = True
    except ImportError:
        installed = False
    return {
        "enabled": settings.enable_semantic_embeddings,
        "installed": installed,
        "model_name": settings.embedding_model_name,
        "active_engine": "sentence_transformers" if (installed and settings.enable_semantic_embeddings) else "tfidf_fallback",
        "install_hint": None if installed else "Install CPU PyTorch + sentence-transformers from backend/requirements-optional.txt",
    }


def compute_text_similarity(text_a: str, text_b: str) -> Tuple[float, str]:
    """Compute similarity in [0.0, 1.0] using Sentence Transformers on CPU or honest TF-IDF fallback."""
    a = (text_a or "").strip()
    b = (text_b or "").strip()
    if not a or not b:
        return 0.0, "tfidf_fallback"

    model = _try_load_sentence_transformer()
    if model is not None:
        try:
            vecs = model.encode([a[:4000], b[:4000]], normalize_embeddings=True, show_progress_bar=False)
            sim = float(np.dot(vecs[0], vecs[1]))
            sim = max(0.0, min(1.0, sim))
            return round(sim, 4), "sentence_transformers"
        except Exception as exc:
            logger.warning("SentenceTransformer encode failed, falling back to TF-IDF: %s", exc)

    try:
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", max_features=5000)
        mat = vec.fit_transform([a, b])
        sim = float(cosine_similarity(mat[0:1], mat[1:2])[0, 0])
        return round(max(0.0, min(1.0, sim)), 4), "tfidf_fallback"
    except Exception:
        return 0.0, "tfidf_fallback"
