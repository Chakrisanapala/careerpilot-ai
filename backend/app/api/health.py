from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.database import get_db
from app.integrations.llm_client import LLMClient
from app.ml.embeddings import get_embedding_engine_status
from app.ml.train_fraud_model import get_dataset_and_model_status
from app.ml.transformer_classifier import get_transformer_status
from app.models.schemas import HealthResponse
from app.security import is_encryption_key_persistent
from app.services.job_discovery import get_all_connectors
from app.services.scheduler import get_scheduler_status

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"error: {exc}"

    connectors = get_all_connectors()
    job_sources = {
        name: {
            "display_name": c.display_name,
            "requires_key": c.requires_key,
            "configured": c.is_configured(),
            "status": "ready" if c.is_configured() else "configuration_required",
        }
        for name, c in connectors.items()
    }
    llm = LLMClient()
    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        app_name=settings.app_name,
        version=__version__,
        database=db_status,
        encryption_key_persistent=is_encryption_key_persistent(),
        gmail_dry_run=settings.gmail_dry_run,
        scheduler_enabled=settings.discovery_scheduler_enabled,
        integrations={
            "job_sources": job_sources,
            "llm": {
                "active_provider": llm.active_provider(),
                "gemini_configured": settings.gemini_configured,
                "openai_compat_configured": settings.openai_compat_configured,
            },
            "gmail": {
                "oauth_configured": settings.gmail_oauth_configured,
                "dry_run": settings.gmail_dry_run,
            },
            "embeddings": get_embedding_engine_status(),
            "transformer": get_transformer_status(),
            "emscad_ml": {
                "dataset_present": get_dataset_and_model_status()["dataset_present"],
                "model_trained": get_dataset_and_model_status()["model_trained"],
            },
            "scheduler": get_scheduler_status(),
        },
        timestamp=datetime.now(timezone.utc),
    )
