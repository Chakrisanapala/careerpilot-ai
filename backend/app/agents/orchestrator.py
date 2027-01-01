from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Callable, Coroutine, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models.entities import (
    AgentTrace,
    Application,
    EmailDraft,
    FraudAssessment,
    Job,
    RecruitmentContact,
    Resume,
)
from app.security import sanitize_untrusted_text
from app.services.care_ranking import evaluate_care_score, suggest_care_weights_from_outcomes
from app.services.company_dna import refresh_company_profile
from app.services.email_generator import generate_email_draft
from app.services.email_verification import extract_and_verify_job_contacts
from app.services.fraud_detection import check_website_reachable, evaluate_job_fraud
from app.services.ghost_detector import evaluate_ghost_job
from app.services.resume_service import recommend_best_resume
from app.utils import extract_skills, safe_json_dumps


class AgentContractResult(BaseModel):
    run_id: str
    agent_name: str
    entity_type: str = "job"
    entity_id: Optional[int] = None
    status: str  # ok | skipped | blocked | error | timeout
    duration_ms: float = 0.0
    permissions: list[str] = Field(default_factory=list)
    output: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None


# Explicit least-privilege permission registry: NO agent has auto-send permission!
AGENT_PERMISSIONS: dict[str, list[str]] = {
    "DiscoveryAgent": ["network:public_job_apis", "db:write_jobs"],
    "ExtractionAgent": ["text:sanitize", "text:extract_skills"],
    "CompanyVerificationAgent": ["network:head_ssrf_safe", "db:write_company_profiles"],
    "FraudDetectionAgent": ["db:read_job_signals", "ml:predict_local", "db:write_fraud_assessments"],
    "ContactVerificationAgent": ["dns:mx_lookup", "db:write_contacts"],
    "ResumeMatchingAgent": ["db:read_resumes", "ml:embed_local", "db:write_matches"],
    "RankingAgent": ["db:read_scores", "db:write_care_evaluations"],
    "EmailGenerationAgent": ["llm:optional_fenced", "db:write_drafts_only"],
    "ApplicationSafetyAgent": ["db:read_only_gatekeeper"],  # NEVER sends emails!
    "OutcomeAnalysisAgent": ["db:read_outcomes", "stats:weight_feedback"],
}


def _record_trace(db: Session, res: AgentContractResult, input_summary: str) -> None:
    db.add(
        AgentTrace(
            run_id=res.run_id,
            agent_name=res.agent_name,
            entity_type=res.entity_type,
            entity_id=res.entity_id,
            status=res.status,
            duration_ms=round(res.duration_ms, 2),
            permissions_used_json=safe_json_dumps(res.permissions),
            input_summary=input_summary[:400],
            output_summary_json=safe_json_dumps(res.output),
            error_message=res.error,
        )
    )
    db.flush()


async def _run_agent(
    db: Session,
    *,
    run_id: str,
    agent_name: str,
    entity_type: str,
    entity_id: Optional[int],
    input_summary: str,
    timeout_s: float,
    fn: Callable[[], Coroutine[Any, Any, dict[str, Any]]],
) -> AgentContractResult:
    t0 = time.perf_counter()
    perms = AGENT_PERMISSIONS.get(agent_name, [])
    try:
        out = await asyncio.wait_for(fn(), timeout=timeout_s)
        res = AgentContractResult(
            run_id=run_id,
            agent_name=agent_name,
            entity_type=entity_type,
            entity_id=entity_id,
            status="ok",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            permissions=perms,
            output=out,
        )
    except asyncio.TimeoutError:
        res = AgentContractResult(
            run_id=run_id,
            agent_name=agent_name,
            entity_type=entity_type,
            entity_id=entity_id,
            status="timeout",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            permissions=perms,
            error=f"{agent_name} exceeded timeout of {timeout_s}s.",
        )
    except Exception as exc:
        res = AgentContractResult(
            run_id=run_id,
            agent_name=agent_name,
            entity_type=entity_type,
            entity_id=entity_id,
            status="error",
            duration_ms=(time.perf_counter() - t0) * 1000.0,
            permissions=perms,
            error=str(exc),
        )
    _record_trace(db, res, input_summary)
    return res


def run_application_safety_gate(
    db: Session,
    *,
    job: Job,
    application: Optional[Application] = None,
    recipient_email: Optional[str] = None,
    draft: Optional[EmailDraft] = None,
) -> dict[str, Any]:
    """Deterministic Application Safety Agent — blocks unsafe, duplicate, or unapproved actions."""
    blockers: list[str] = []
    warnings: list[str] = []

    fa = (
        db.query(FraudAssessment)
        .filter(FraudAssessment.job_id == job.id, FraudAssessment.is_latest.is_(True))
        .first()
    )
    if fa and fa.classification == "high_risk":
        blockers.append("high_risk_scam_detected")
    elif fa and fa.classification == "suspicious":
        warnings.append("suspicious_signals_verify_manually")
    elif fa and fa.insufficient_evidence:
        warnings.append("insufficient_verification_evidence")

    if job.is_active is False or job.ghost_classification == "expired":
        blockers.append("vacancy_expired_or_inactive")
    elif job.ghost_classification == "potential_ghost":
        warnings.append("potential_ghost_vacancy_verify_open")

    if job.prompt_injection_flagged:
        warnings.append("prompt_injection_markers_sanitized")

    if recipient_email:
        contact = (
            db.query(RecruitmentContact)
            .filter(RecruitmentContact.job_id == job.id, RecruitmentContact.email == recipient_email.strip().lower())
            .first()
        )
        if not contact:
            warnings.append("recipient_not_in_published_job_evidence")
        elif contact.bounce_count > 0:
            blockers.append("recipient_previous_delivery_bounce")

    if application:
        if application.gmail_message_id or application.status == "sent":
            blockers.append("duplicate_already_sent")
        if application.status != "approved" or not application.approved_at:
            warnings.append("awaiting_explicit_user_approval")

    if draft and not draft.subject.strip():
        blockers.append("empty_draft_subject")

    return {
        "safe_to_draft": "high_risk_scam_detected" not in blockers,
        "safe_to_send": len(blockers) == 0 and (application is not None and application.status == "approved" and bool(application.approved_at)),
        "can_send_autonomously": False,  # Hard invariant: NEVER autonomous!
        "blockers": blockers,
        "warnings": warnings,
    }


async def run_job_intelligence_pipeline(
    db: Session,
    *,
    job: Job,
    perform_dns: bool = True,
    check_website: bool = True,
    generate_draft: bool = False,
) -> dict[str, Any]:
    """Execute the traceable multi-agent verification, matching, CARE ranking, and safety pipeline."""
    run_id = uuid.uuid4().hex[:16]
    traces: list[AgentContractResult] = []
    website_status = "not_checked"

    # 1. Extraction Agent (deterministic sanitization + skill refresh)
    async def _extract():
        clean, flagged, hits = sanitize_untrusted_text(job.description_text, max_len=16000)
        skills = extract_skills(f"{job.title} {clean}")
        job.description_text = clean
        job.prompt_injection_flagged = flagged or job.prompt_injection_flagged
        job.skills_json = safe_json_dumps(skills)
        db.flush()
        return {"skills_count": len(skills), "prompt_injection_flagged": flagged, "pattern_hits": len(hits)}

    traces.append(await _run_agent(db, run_id=run_id, agent_name="ExtractionAgent", entity_type="job", entity_id=job.id, input_summary=job.title, timeout_s=10.0, fn=_extract))

    # 2. Contact Verification Agent (publicly published only)
    async def _contacts():
        contacts = extract_and_verify_job_contacts(db, job, perform_dns=perform_dns)
        return {"contacts_found": len(contacts), "emails": [c.email for c in contacts]}

    traces.append(await _run_agent(db, run_id=run_id, agent_name="ContactVerificationAgent", entity_type="job", entity_id=job.id, input_summary=f"dns={perform_dns}", timeout_s=15.0, fn=_contacts))

    # 3. Company Verification Agent (SSRF-safe HTTPS probe + Recruitment DNA)
    async def _company():
        nonlocal website_status
        if check_website and job.company_website:
            website_status = await check_website_reachable(job.company_website)
        prof = refresh_company_profile(db, job.company)
        return {"company_key": prof.company_key, "website_status": website_status, "jobs_observed": prof.jobs_observed}

    traces.append(await _run_agent(db, run_id=run_id, agent_name="CompanyVerificationAgent", entity_type="job", entity_id=job.id, input_summary=job.company, timeout_s=15.0, fn=_company))

    # 4. Fraud Detection Agent + Ghost Job Detector
    async def _fraud():
        fa = evaluate_job_fraud(db, job, website_status=website_status)
        ghost = evaluate_ghost_job(db, job)
        return {
            "trust_score": fa.trust_score,
            "classification": fa.classification,
            "ghost_score": ghost["ghost_score"],
            "ghost_classification": ghost["ghost_classification"],
        }

    traces.append(await _run_agent(db, run_id=run_id, agent_name="FraudDetectionAgent", entity_type="job", entity_id=job.id, input_summary=f"job_id={job.id}", timeout_s=15.0, fn=_fraud))

    # 5. Resume Matching Agent
    best_resume: Optional[Resume] = None

    async def _match():
        nonlocal best_resume
        matches = recommend_best_resume(db, job)
        if matches:
            best_resume = db.query(Resume).filter(Resume.id == matches[0].resume_id).first()
            return {"resumes_scored": len(matches), "top_score": matches[0].overall_score, "engine": matches[0].scoring_engine}
        return {"resumes_scored": 0}

    traces.append(await _run_agent(db, run_id=run_id, agent_name="ResumeMatchingAgent", entity_type="job", entity_id=job.id, input_summary=f"job_id={job.id}", timeout_s=30.0, fn=_match))

    # 6. Ranking Agent (CARE)
    async def _rank():
        ev = evaluate_care_score(db, job, resume=best_resume)
        return {
            "care_score": ev.total_score,
            "tier": ev.tier,
            "recommendation": ev.recommendation,
            "override_triggered": ev.override_triggered,
        }

    traces.append(await _run_agent(db, run_id=run_id, agent_name="RankingAgent", entity_type="job", entity_id=job.id, input_summary=f"job_id={job.id}", timeout_s=10.0, fn=_rank))

    # 7. Application Safety Agent (read-only gatekeeper)
    safety_out: dict[str, Any] = {}

    async def _safety():
        nonlocal safety_out
        safety_out = run_application_safety_gate(db, job=job)
        return safety_out

    traces.append(await _run_agent(db, run_id=run_id, agent_name="ApplicationSafetyAgent", entity_type="job", entity_id=job.id, input_summary="pre_draft_gate", timeout_s=10.0, fn=_safety))

    # 8. Optional Email Generation Agent (ONLY when explicitly requested AND safe_to_draft)
    if generate_draft and best_resume and safety_out.get("safe_to_draft", False):
        async def _draft():
            d = await generate_email_draft(db, job=job, resume=best_resume)  # type: ignore[arg-type]
            return {"draft_id": d.id, "provider": d.generator_provider, "injection_flagged": d.prompt_injection_flagged}

        traces.append(await _run_agent(db, run_id=run_id, agent_name="EmailGenerationAgent", entity_type="job", entity_id=job.id, input_summary=f"resume={best_resume.id}", timeout_s=35.0, fn=_draft))

    # 9. Outcome Analysis Agent (read-only statistical readiness report)
    async def _outcome():
        return suggest_care_weights_from_outcomes(db)

    traces.append(await _run_agent(db, run_id=run_id, agent_name="OutcomeAnalysisAgent", entity_type="system", entity_id=None, input_summary="feedback_check", timeout_s=10.0, fn=_outcome))

    db.commit()
    return {
        "run_id": run_id,
        "job_id": job.id,
        "agents": [t.model_dump() for t in traces],
    }
