from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import Job, utcnow
from app.utils import safe_json_dumps

EVERGREEN_PATTERN = re.compile(
    r"(?i)\b(always hiring|talent pool|evergreen|future openings|rolling applications|"
    r"general application|keep your resume on file|pipeline role)\b"
)


def evaluate_ghost_job(db: Session, job: Job) -> dict[str, Any]:
    """Identify potentially stale, expired, abandoned, or repeatedly reposted vacancies.

    Strictly avoids declaring a job definitively 'ghost' without concrete evidence.
    """
    now = utcnow()
    evidence: list[dict[str, Any]] = []
    score = 0.0
    insufficient = False

    def _aware(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    posted = _aware(job.posted_at)
    expires = _aware(job.expires_at)
    first_seen = _aware(job.first_seen_at or job.discovered_at)

    # 1. Explicit expiration / dead URL
    if expires and expires < now:
        score = 95.0
        evidence.append({
            "signal": "past_valid_through_date",
            "weight": 95,
            "detail": f"Listing's published expiration date ({expires.date()}) has passed.",
        })
    elif job.availability_status in ("expired_not_found", "expired_by_date") or job.is_active is False:
        score = 90.0
        evidence.append({
            "signal": "vacancy_url_expired",
            "weight": 90,
            "detail": f"Source URL availability indicates vacancy is inactive ({job.availability_status}).",
        })
    else:
        # 2. Age since posted date
        if posted:
            age_days = max(0, (now - posted).days)
            if age_days > 90:
                score += 45
                evidence.append({
                    "signal": "very_old_posting",
                    "weight": 45,
                    "detail": f"Posted {age_days} days ago (>90 days) without renewal confirmation.",
                })
            elif age_days > 60:
                score += 30
                evidence.append({
                    "signal": "stale_posting_60d",
                    "weight": 30,
                    "detail": f"Posted {age_days} days ago (60–90 days old).",
                })
            elif age_days > 30:
                score += 15
                evidence.append({
                    "signal": "aging_posting_30d",
                    "weight": 15,
                    "detail": f"Posted {age_days} days ago; confirm vacancy is still accepting applications.",
                })
        else:
            insufficient = True
            evidence.append({
                "signal": "missing_posting_date",
                "weight": 0,
                "detail": "Original posting date was not published by source; age cannot be verified.",
            })

        # 3. Repeatedly reposted / seen across long window
        reposts = int(job.repost_count or 0)
        if reposts >= 4:
            score += 32
            evidence.append({
                "signal": "frequent_reposting",
                "weight": 32,
                "detail": f"Duplicate listing observed {reposts} times across discovery runs.",
            })
        elif reposts >= 2:
            score += 15
            evidence.append({
                "signal": "repeated_reposting",
                "weight": 15,
                "detail": f"Listing re-observed {reposts} times.",
            })

        if first_seen and (now - first_seen).days > 45 and job.availability_status == "active":
            score += 12
            evidence.append({
                "signal": "long_observed_open_window",
                "weight": 12,
                "detail": f"First discovered {(now - first_seen).days} days ago and still listed.",
            })

        # 4. Evergreen / talent-pool phrasing
        ev_hits = sorted(set(m.group(0) for m in EVERGREEN_PATTERN.finditer(f"{job.title} {job.description_text}")))
        if ev_hits:
            score += 22
            evidence.append({
                "signal": "evergreen_talent_pool_language",
                "weight": 22,
                "detail": f"Contains rolling/evergreen phrasing: {', '.join(ev_hits[:4])}.",
            })

        # 5. Sparse description with no availability check
        if len((job.description_text or "").strip()) < 100 and job.availability_status == "unchecked":
            insufficient = True
            evidence.append({
                "signal": "sparse_evidence_unchecked",
                "weight": 0,
                "detail": "Short description and URL availability not yet checked.",
            })

    score = round(max(0.0, min(100.0, score)), 1)
    is_explicitly_expired = bool(
        (expires and expires < now)
        or job.availability_status in ("expired_not_found", "expired_by_date")
        or job.is_active is False
    )
    if is_explicitly_expired:
        classification = "expired"
    elif score >= 50:
        classification = "potential_ghost"
    elif score >= 25:
        classification = "watch_stale"
    elif insufficient and score == 0:
        classification = "insufficient_evidence"
    else:
        classification = "likely_active"

    job.ghost_score = score
    job.ghost_classification = classification
    job.ghost_evidence_json = safe_json_dumps(evidence)
    db.flush()
    return {
        "job_id": job.id,
        "ghost_score": score,
        "ghost_classification": classification,
        "insufficient_evidence": insufficient,
        "evidence": evidence,
        "note": "Ghost detection flags staleness risk indicators only; it cannot definitively prove an employer's internal hiring intent.",
    }
