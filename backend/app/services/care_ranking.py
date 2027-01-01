from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.entities import (
    Application,
    CareEvaluation,
    EmailVerification,
    FraudAssessment,
    Job,
    JobResumeMatch,
    OutcomeFeedback,
    RecruitmentContact,
    Resume,
    utcnow,
)
from app.services.preferences import DEFAULT_CARE_WEIGHTS, get_effective_preferences
from app.utils import safe_json_dumps, safe_json_loads

CALIBRATION_NOTE = (
    "Heuristic composite CARE score (0–100); NOT a calibrated statistical hiring probability."
)


def _normalize_weights(raw: dict[str, float] | None) -> dict[str, float]:
    merged = {k: max(0.0, float((raw or {}).get(k, v))) for k, v in DEFAULT_CARE_WEIGHTS.items()}
    total = sum(merged.values())
    if total <= 0:
        return dict(DEFAULT_CARE_WEIGHTS)
    return {k: round(v / total, 4) for k, v in merged.items()}


def evaluate_care_score(
    db: Session,
    job: Job,
    *,
    resume: Optional[Resume] = None,
    weights_override: Optional[dict[str, float]] = None,
) -> CareEvaluation:
    """Context-Aware Recruitment Evaluation (CARE) ranking engine.

    Weights (default): Authenticity 30%, Resume Match 25%, Freshness 15%,
    Contact Reliability 10%, Candidate Eligibility 10%, Candidate Preferences 10%.
    Applies strict safety overrides and explicit missing-evidence handling.
    """
    prefs = get_effective_preferences(db)
    weights = _normalize_weights(weights_override or prefs.get("care_weights"))
    cand_prefs = prefs.get("candidate_preferences") or {}

    missing_evidence: list[str] = []
    override_triggered = False
    override_reason: Optional[str] = None

    # 1. Company Authenticity (30%)
    fa = (
        db.query(FraudAssessment)
        .filter(FraudAssessment.job_id == job.id, FraudAssessment.is_latest.is_(True))
        .first()
    )
    if fa:
        auth_score = float(fa.trust_score)
        auth_note = f"Trust assessment: {fa.classification} ({fa.trust_score}/100)"
        if fa.insufficient_evidence:
            missing_evidence.append("company_authenticity_partial")
            auth_score = min(auth_score, 55.0)
    else:
        auth_score = 45.0
        auth_note = "Not yet fraud-evaluated (neutral capped score)."
        missing_evidence.append("company_authenticity")

    # 2. Resume Compatibility (25%)
    match: Optional[JobResumeMatch] = None
    if resume:
        match = (
            db.query(JobResumeMatch)
            .filter(JobResumeMatch.job_id == job.id, JobResumeMatch.resume_id == resume.id)
            .first()
        )
    else:
        match = (
            db.query(JobResumeMatch)
            .filter(JobResumeMatch.job_id == job.id)
            .order_by(JobResumeMatch.overall_score.desc())
            .first()
        )
    if match:
        resume_score = float(match.overall_score)
        resume_note = f"Match score {match.overall_score}/100 ({match.scoring_engine})."
    else:
        resume_score = 50.0
        resume_note = "No resume matched yet (neutral placeholder — upload & match resume)."
        missing_evidence.append("resume_compatibility")

    # 3. Job Freshness (15%)
    now = utcnow()
    if job.is_active is False or job.ghost_classification == "expired":
        fresh_score = 0.0
        fresh_note = "Vacancy marked expired or inactive."
    elif job.posted_at:
        posted = job.posted_at if job.posted_at.tzinfo else job.posted_at.replace(tzinfo=timezone.utc)
        age = max(0, (now - posted).days)
        if age <= 1:
            fresh_score = 100.0
        elif age <= 3:
            fresh_score = 92.0
        elif age <= 7:
            fresh_score = 82.0
        elif age <= 15:
            fresh_score = 68.0
        elif age <= 30:
            fresh_score = 52.0
        elif age <= 60:
            fresh_score = 28.0
        else:
            fresh_score = 10.0
        fresh_note = f"Posted {age} day(s) ago."
    else:
        fresh_score = 45.0
        fresh_note = "Posting date unavailable (neutral capped score)."
        missing_evidence.append("job_freshness_date")
    if job.ghost_classification == "potential_ghost":
        fresh_score = min(fresh_score, 25.0)
        fresh_note += " Ghost-job risk signals reduced freshness."

    # 4. Recruitment Contact Reliability (10%)
    contacts = db.query(RecruitmentContact).filter(RecruitmentContact.job_id == job.id).all()
    has_disposable_or_invalid = False
    if contacts:
        statuses = []
        for c in contacts:
            ver = (
                db.query(EmailVerification)
                .filter(EmailVerification.contact_id == c.id, EmailVerification.is_latest.is_(True))
                .first()
            )
            if not ver:
                statuses.append("unverified")
            elif ver.is_disposable or ver.mx_valid is False:
                has_disposable_or_invalid = True
                statuses.append("invalid")
            else:
                statuses.append(ver.verification_status)
        if "verified_domain" in statuses:
            contact_score = 92.0
            contact_note = "Published contact aligns with company domain & valid MX (mailbox still unconfirmed)."
        elif "unverified" in statuses:
            contact_score = 55.0
            contact_note = "Published contact present but domain alignment inconclusive."
            missing_evidence.append("contact_domain_verification")
        elif "risky" in statuses:
            contact_score = 35.0
            contact_note = "Only free/mismatched email contact found."
        else:
            contact_score = 10.0
            contact_note = "Published contact failed MX or disposable domain check."
    else:
        # Having official portal URL without published email is completely legitimate!
        if job.apply_url or job.source_url:
            contact_score = 65.0
            contact_note = "No published HR email; official application URL available."
        else:
            contact_score = 20.0
            contact_note = "No email or portal URL."
            missing_evidence.append("application_channel")

    # 5. Candidate Eligibility (10%)
    mandatory_ineligible = False
    if match:
        elig_score = float(match.eligibility_score)
        concerns = safe_json_loads(match.eligibility_concerns_json, [])
        elig_note = "; ".join(concerns) if concerns else "No eligibility concerns detected."
        if elig_score < 50:
            mandatory_ineligible = True
    else:
        elig_score = 60.0 if job.location_scope in ("india", "india_remote", "global_remote") else 40.0
        elig_note = f"Location scope: {job.location_scope}."
        if job.location_scope == "other":
            mandatory_ineligible = True

    # 6. Candidate Preferences (10%)
    pref_points = 0.0
    pref_checks = 0
    pref_notes: list[str] = []
    pref_modes = [m.lower() for m in (cand_prefs.get("preferred_work_modes") or [])]
    if pref_modes:
        pref_checks += 1
        if job.work_mode in pref_modes or job.work_mode == "unknown":
            pref_points += 1.0
        else:
            pref_notes.append(f"Work mode '{job.work_mode}' outside preference.")
    pref_types = [t.lower() for t in (cand_prefs.get("preferred_job_types") or [])]
    if pref_types:
        pref_checks += 1
        if job.job_type in pref_types or job.job_type == "unknown":
            pref_points += 1.0
        else:
            pref_notes.append(f"Job type '{job.job_type}' outside preference.")
    if cand_prefs.get("paid_only"):
        pref_checks += 1
        if job.is_paid is True:
            pref_points += 1.0
        elif job.is_paid is False:
            pref_notes.append("Unpaid role conflicts with paid-only preference.")
        else:
            pref_points += 0.4
    pref_domains = [d.lower() for d in (cand_prefs.get("preferred_domains") or []) if d]
    if pref_domains:
        pref_checks += 1
        if any(d in (job.domain or "").lower() for d in pref_domains):
            pref_points += 1.0
        else:
            pref_notes.append(f"Domain '{job.domain}' outside preferred domains.")
    pref_score = round((pref_points / max(pref_checks, 1)) * 100.0, 1) if pref_checks else 70.0
    pref_note = "; ".join(pref_notes) if pref_notes else "Aligns with candidate preferences."

    components = {
        "company_authenticity": {"score": round(auth_score, 1), "weight": weights["company_authenticity"], "note": auth_note},
        "resume_compatibility": {"score": round(resume_score, 1), "weight": weights["resume_compatibility"], "note": resume_note},
        "job_freshness": {"score": round(fresh_score, 1), "weight": weights["job_freshness"], "note": fresh_note},
        "contact_reliability": {"score": round(contact_score, 1), "weight": weights["contact_reliability"], "note": contact_note},
        "candidate_eligibility": {"score": round(elig_score, 1), "weight": weights["candidate_eligibility"], "note": elig_note},
        "candidate_preferences": {"score": round(pref_score, 1), "weight": weights["candidate_preferences"], "note": pref_note},
    }

    total_score = sum(c["score"] * c["weight"] for c in components.values())

    # Safety Overrides
    if fa and fa.classification == "high_risk":
        override_triggered = True
        override_reason = "Confirmed high-risk scam indicators detected; capped CARE score and blocked recommendation."
        total_score = min(total_score, 15.0)
        recommendation = "avoid_scam_risk"
        tier = "blocked"
    elif job.is_active is False or job.ghost_classification == "expired":
        override_triggered = True
        override_reason = "Vacancy is expired or inactive."
        total_score = min(total_score, 20.0)
        recommendation = "skip_expired"
        tier = "low"
    elif has_disposable_or_invalid and not (job.apply_url and job.source_name in ("greenhouse", "lever", "remotive")):
        override_triggered = True
        override_reason = "Published recruitment contact failed MX/disposable verification; use official portal only."
        total_score = min(total_score, 40.0)
        recommendation = "use_official_portal_only"
        tier = "caution"
    elif mandatory_ineligible:
        override_triggered = True
        override_reason = "Potential mandatory eligibility failure (location restriction or experience requirement)."
        total_score = min(total_score, 48.0)
        recommendation = "review_eligibility"
        tier = "caution"
    else:
        total_score = round(max(0.0, min(100.0, total_score)), 1)
        if total_score >= 78:
            tier = "top_pick"
            recommendation = "prioritize_apply"
        elif total_score >= 60:
            tier = "strong_fit"
            recommendation = "review_and_apply"
        elif total_score >= 42:
            tier = "moderate"
            recommendation = "verify_before_applying"
        else:
            tier = "low"
            recommendation = "low_priority"

    total_score = round(max(0.0, min(100.0, total_score)), 1)
    db.query(CareEvaluation).filter(
        CareEvaluation.job_id == job.id, CareEvaluation.is_latest.is_(True)
    ).update({"is_latest": False})

    ev = CareEvaluation(
        job_id=job.id,
        resume_id=match.resume_id if match else (resume.id if resume else None),
        is_latest=True,
        total_score=total_score,
        tier=tier,
        recommendation=recommendation,
        override_triggered=override_triggered,
        override_reason=override_reason,
        weights_json=safe_json_dumps(weights),
        components_json=safe_json_dumps(components),
        missing_evidence_json=safe_json_dumps(missing_evidence),
        calibration_note=CALIBRATION_NOTE,
        evaluated_at=utcnow(),
    )
    db.add(ev)
    job.care_score = total_score
    job.care_tier = tier
    job.care_recommendation = recommendation
    job.care_breakdown_json = safe_json_dumps({
        "weights": weights,
        "components": components,
        "missing_evidence": missing_evidence,
        "override_triggered": override_triggered,
        "override_reason": override_reason,
        "calibration_note": CALIBRATION_NOTE,
    })
    db.flush()
    return ev


def record_outcome_feedback(db: Session, application: Application) -> Optional[OutcomeFeedback]:
    """Capture real positive/negative application outcome for statistical CARE weight feedback."""
    positive_statuses = {"reply_received", "assessment", "interview", "selected"}
    negative_statuses = {"rejected", "delivery_failed"}
    if application.status in positive_statuses:
        outcome = "positive"
    elif application.status in negative_statuses:
        outcome = "negative"
    else:
        return None

    care = (
        db.query(CareEvaluation)
        .filter(CareEvaluation.job_id == application.job_id, CareEvaluation.is_latest.is_(True))
        .first()
    )
    comps = safe_json_loads(care.components_json, {}) if care else {}
    flat = {k: float(v.get("score", 50.0)) for k, v in comps.items() if isinstance(v, dict)}

    existing = db.query(OutcomeFeedback).filter(OutcomeFeedback.application_id == application.id).first()
    if existing:
        existing.outcome = outcome
        existing.raw_status = application.status
        existing.care_components_json = safe_json_dumps(flat)
        existing.recorded_at = utcnow()
        fb = existing
    else:
        fb = OutcomeFeedback(
            application_id=application.id,
            outcome=outcome,
            raw_status=application.status,
            care_components_json=safe_json_dumps(flat),
            is_test_fixture=application.is_test_fixture,
            recorded_at=utcnow(),
        )
        db.add(fb)
    db.commit()
    return fb


def suggest_care_weights_from_outcomes(db: Session, *, min_samples: int = 10) -> dict[str, Any]:
    """Lightweight statistical feedback adjustment comparing positive vs negative outcome means.

    Refuses to adjust weights until sufficient real labeled outcomes exist.
    """
    rows = db.query(OutcomeFeedback).filter(OutcomeFeedback.is_test_fixture.is_(False)).all()
    pos = [safe_json_loads(r.care_components_json, {}) for r in rows if r.outcome == "positive"]
    neg = [safe_json_loads(r.care_components_json, {}) for r in rows if r.outcome == "negative"]

    if len(rows) < min_samples or len(pos) < 3 or len(neg) < 3:
        return {
            "status": "insufficient_outcome_data",
            "total_outcomes": len(rows),
            "positive_outcomes": len(pos),
            "negative_outcomes": len(neg),
            "minimum_required": min_samples,
            "current_weights": DEFAULT_CARE_WEIGHTS,
            "suggested_weights": None,
            "note": (
                f"Need at least {min_samples} real outcomes (min 3 positive & 3 negative) "
                "before computing statistical CARE weight adjustments. Keeping default weights."
            ),
        }

    # Positive lift per component normalized conservatively (bounded +/- 25% step from defaults)
    lifts: dict[str, float] = {}
    for key, base_w in DEFAULT_CARE_WEIGHTS.items():
        pos_vals = [float(d[key]) for d in pos if key in d]
        neg_vals = [float(d[key]) for d in neg if key in d]
        if pos_vals and neg_vals:
            diff = (sum(pos_vals) / len(pos_vals)) - (sum(neg_vals) / len(neg_vals))
            lifts[key] = max(0.05, base_w * (1.0 + max(-0.25, min(0.25, diff / 100.0))))
        else:
            lifts[key] = base_w

    total = sum(lifts.values())
    suggested = {k: round(v / total, 4) for k, v in lifts.items()}
    return {
        "status": "ok",
        "total_outcomes": len(rows),
        "positive_outcomes": len(pos),
        "negative_outcomes": len(neg),
        "minimum_required": min_samples,
        "current_weights": DEFAULT_CARE_WEIGHTS,
        "suggested_weights": suggested,
        "note": "Lightweight mean-difference adjustment across real recorded application outcomes (not a deep model).",
    }
