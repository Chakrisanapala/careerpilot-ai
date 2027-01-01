from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import AppSetting
from app.utils import safe_json_loads

DEFAULT_CARE_WEIGHTS: dict[str, float] = {
    "company_authenticity": 0.30,
    "resume_compatibility": 0.25,
    "job_freshness": 0.15,
    "contact_reliability": 0.10,
    "candidate_eligibility": 0.10,
    "candidate_preferences": 0.10,
}

DEFAULT_CANDIDATE_PREFS: dict[str, Any] = {
    "preferred_locations": ["India", "Remote"],
    "preferred_work_modes": ["remote", "hybrid", "onsite"],
    "preferred_job_types": ["internship", "fresher"],
    "preferred_domains": [],
    "paid_only": False,
}


def get_effective_preferences(db: Session) -> dict[str, Any]:
    """Merge persisted AppSetting user preferences on top of .env defaults."""
    s = get_settings()
    stored = {r.key: safe_json_loads(r.value_json, None) for r in db.query(AppSetting).all()}
    return {
        "default_location": stored.get("default_location") or "India",
        "default_domain": stored.get("default_domain") or "",
        "default_posted_within_days": stored.get("default_posted_within_days") or 30,
        "greenhouse_boards": (
            stored.get("greenhouse_boards")
            if isinstance(stored.get("greenhouse_boards"), list) and stored.get("greenhouse_boards")
            else s.greenhouse_board_list
        ),
        "lever_companies": (
            stored.get("lever_companies")
            if isinstance(stored.get("lever_companies"), list) and stored.get("lever_companies")
            else s.lever_company_list
        ),
        "company_career_urls": (
            stored.get("company_career_urls")
            if isinstance(stored.get("company_career_urls"), list) and stored.get("company_career_urls")
            else s.career_url_list
        ),
        "hidden_opportunity_feeds": (
            stored.get("hidden_opportunity_feeds")
            if isinstance(stored.get("hidden_opportunity_feeds"), list)
            else []
        ),
        "preferred_llm_provider": stored.get("preferred_llm_provider") or s.llm_provider,
        "email_tone": stored.get("email_tone") or "professional",
        "care_weights": (
            stored.get("care_weights")
            if isinstance(stored.get("care_weights"), dict)
            else dict(DEFAULT_CARE_WEIGHTS)
        ),
        "candidate_preferences": (
            {**DEFAULT_CANDIDATE_PREFS, **stored.get("candidate_preferences")}
            if isinstance(stored.get("candidate_preferences"), dict)
            else dict(DEFAULT_CANDIDATE_PREFS)
        ),
    }
