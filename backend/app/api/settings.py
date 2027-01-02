from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.integrations.llm_client import LLMClient
from app.ml.embeddings import get_embedding_engine_status
from app.ml.train_fraud_model import get_dataset_and_model_status
from app.ml.transformer_classifier import get_transformer_status
from app.models.entities import AppSetting, User
from app.models.schemas import SettingUpdateRequest
from app.security import is_encryption_key_persistent
from app.services.auth_service import get_current_user
from app.services.job_discovery import get_all_connectors
from app.services.preferences import get_effective_preferences
from app.services.scheduler import get_scheduler_status
from app.utils import safe_json_dumps, safe_json_loads

router = APIRouter(prefix="/settings", tags=["settings"])

ALLOWED_USER_SETTINGS = {
    "default_location",
    "default_domain",
    "default_posted_within_days",
    "greenhouse_boards",
    "lever_companies",
    "company_career_urls",
    "hidden_opportunity_feeds",
    "preferred_llm_provider",
    "email_tone",
    "care_weights",
    "candidate_preferences",
}


@router.get("")
def get_app_settings(_current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    s = get_settings()
    eff = get_effective_preferences(db)
    connectors = get_all_connectors()
    llm = LLMClient()
    # Never expose actual secrets or API keys — only configuration booleans!
    return {
        "preferences": eff,
        "environment_status": {
            "token_encryption_key_set": is_encryption_key_persistent(),
            "gmail_oauth_configured": s.gmail_oauth_configured,
            "gmail_dry_run": s.gmail_dry_run,
            "gmail_daily_send_limit": s.gmail_daily_send_limit,
            "gmail_min_seconds_between_sends": s.gmail_min_seconds_between_sends,
            "google_redirect_uri": s.google_redirect_uri,
            "gemini_configured": s.gemini_configured,
            "gemini_model": s.gemini_model,
            "openai_compat_configured": s.openai_compat_configured,
            "active_llm_provider": llm.active_provider(),
            "adzuna_configured": s.adzuna_configured,
            "jsearch_configured": s.jsearch_configured,
            "serpapi_configured": s.serpapi_configured,
            "playwright_enabled": s.enable_playwright_scraping,
            "discovery_max_concurrency": s.discovery_max_concurrency,
        },
        "job_sources": [
            {
                "id": name,
                "name": c.display_name,
                "requires_key": c.requires_key,
                "configured": c.is_configured(),
                "status": "ready" if c.is_configured() else "configuration_required",
            }
            for name, c in connectors.items()
        ],
        "ml_status": {
            "embeddings": get_embedding_engine_status(),
            "transformer": get_transformer_status(),
            "emscad": get_dataset_and_model_status(),
        },
        "scheduler": get_scheduler_status(),
    }


@router.put("")
def update_app_settings(payload: SettingUpdateRequest, _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    updated: dict[str, Any] = {}
    for key, val in payload.values.items():
        if key not in ALLOWED_USER_SETTINGS:
            continue
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        encoded = safe_json_dumps(val)
        if row:
            row.value_json = encoded
        else:
            db.add(AppSetting(key=key, value_json=encoded))
        updated[key] = val
    db.commit()
    return {"updated": updated}
