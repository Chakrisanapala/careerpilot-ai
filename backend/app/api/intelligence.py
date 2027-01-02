from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_application_safety_gate, run_job_intelligence_pipeline
from app.database import get_db
from app.models.entities import (
    AgentTrace,
    CompanyProfile,
    InboxMessage,
    InterviewPrep,
    Job,
    Resume,
    User,
)
from app.services.auth_service import get_current_user
from app.services.care_ranking import evaluate_care_score, suggest_care_weights_from_outcomes
from app.services.company_dna import rebuild_all_company_profiles, serialize_company_profile
from app.services.ghost_detector import evaluate_ghost_job
from app.services.hidden_opportunities import scan_hidden_opportunities
from app.services.interview_intel import generate_interview_prep, serialize_interview_prep
from app.services.skill_gap import compute_skill_gap_intelligence
from app.services.smart_inbox import sync_smart_inbox_live
from app.utils import safe_json_loads

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


class HiddenScanRequest(BaseModel):
    career_urls: Optional[list[str]] = None
    rss_feeds: Optional[list[str]] = None
    limit: int = Field(default=25, ge=1, le=50)


class InterviewPrepRequest(BaseModel):
    job_id: int
    resume_id: int


class PipelineRunRequest(BaseModel):
    perform_dns: bool = True
    check_website: bool = True
    generate_draft: bool = False


@router.get("/companies")
def list_company_dna(q: str = Query(default=""), _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    query = db.query(CompanyProfile)
    if q.strip():
        query = query.filter(CompanyProfile.display_name.ilike(f"%{q.strip()}%"))
    rows = query.order_by(CompanyProfile.jobs_observed.desc(), CompanyProfile.display_name.asc()).limit(100).all()
    return {"total": len(rows), "items": [serialize_company_profile(r) for r in rows]}


@router.post("/companies/rebuild")
def rebuild_company_dna(db: Session = Depends(get_db)) -> dict[str, Any]:
    count = rebuild_all_company_profiles(db)
    return {"companies_rebuilt": count}


@router.get("/ghost-jobs")
def list_ghost_risk_jobs(_current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = (
        db.query(Job)
        .filter(Job.is_test_fixture.is_(False))
        .order_by(Job.ghost_score.desc().nullslast())
        .limit(100)
        .all()
    )
    items = [
        {
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "source_name": j.source_name,
            "is_active": j.is_active,
            "availability_status": j.availability_status,
            "posted_at": j.posted_at.isoformat() if j.posted_at else None,
            "repost_count": j.repost_count or 0,
            "ghost_score": j.ghost_score,
            "ghost_classification": j.ghost_classification or "insufficient_evidence",
            "ghost_evidence": safe_json_loads(j.ghost_evidence_json, []),
        }
        for j in rows
    ]
    return {"total": len(items), "items": items}


@router.post("/ghost-jobs/recompute")
def recompute_ghost_jobs(db: Session = Depends(get_db)) -> dict[str, Any]:
    jobs = db.query(Job).filter(Job.is_test_fixture.is_(False)).all()
    counts: dict[str, int] = {}
    for j in jobs:
        res = evaluate_ghost_job(db, j)
        counts[res["ghost_classification"]] = counts.get(res["ghost_classification"], 0) + 1
    db.commit()
    return {"evaluated": len(jobs), "classifications": counts}


@router.post("/hidden-opportunities/scan")
async def scan_hidden(req: HiddenScanRequest = HiddenScanRequest(), db: Session = Depends(get_db)) -> dict[str, Any]:
    return await scan_hidden_opportunities(
        db, career_urls=req.career_urls, rss_feeds=req.rss_feeds, limit=req.limit
    )


@router.get("/skill-gaps")
def get_skill_gaps(
    resume_id: Optional[int] = Query(default=None),
    domain: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return compute_skill_gap_intelligence(db, resume_id=resume_id, domain=domain, user=current_user)


@router.get("/care/rankings")
def get_care_rankings(
    limit: int = Query(default=30, ge=1, le=100),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    jobs = (
        db.query(Job)
        .filter(Job.is_test_fixture.is_(False))
        .order_by(Job.care_score.desc().nullslast())
        .limit(limit)
        .all()
    )
    return {
        "calibration_note": "Heuristic composite CARE score (0–100); NOT a calibrated statistical hiring probability.",
        "feedback_status": suggest_care_weights_from_outcomes(db),
        "items": [
            {
                "job_id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "work_mode": j.work_mode,
                "care_score": j.care_score,
                "care_tier": j.care_tier,
                "care_recommendation": j.care_recommendation,
                "breakdown": safe_json_loads(j.care_breakdown_json, {}),
            }
            for j in jobs
        ],
    }


@router.post("/care/recompute")
def recompute_all_care(db: Session = Depends(get_db)) -> dict[str, Any]:
    jobs = db.query(Job).filter(Job.is_test_fixture.is_(False)).all()
    for j in jobs:
        evaluate_care_score(db, j)
    db.commit()
    return {"recomputed": len(jobs)}


@router.get("/care/feedback")
def care_feedback_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    return suggest_care_weights_from_outcomes(db)


@router.get("/interview-prep")
def list_interview_preps(
    job_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    q = db.query(InterviewPrep).filter(InterviewPrep.owner_user_id == current_user.id)
    if job_id is not None:
        q = q.filter(InterviewPrep.job_id == job_id)
    return [serialize_interview_prep(p) for p in q.order_by(InterviewPrep.created_at.desc()).limit(50).all()]


@router.post("/interview-prep/generate")
async def create_interview_prep(
    req: InterviewPrepRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    resume = db.query(Resume).filter(Resume.id == req.resume_id, Resume.owner_user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")
    prep = await generate_interview_prep(db, job=job, resume=resume)
    prep.owner_user_id = current_user.id
    db.commit()
    db.refresh(prep)
    return serialize_interview_prep(prep)


@router.get("/smart-inbox")
def list_inbox_messages(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = (
        db.query(InboxMessage)
        .filter(InboxMessage.is_test_fixture.is_(False), InboxMessage.owner_user_id == current_user.id)
        .order_by(InboxMessage.received_at.desc())
        .limit(100)
        .all()
    )
    return {
        "total": len(rows),
        "items": [
            {
                "id": m.id,
                "gmail_message_id": m.gmail_message_id,
                "application_id": m.application_id,
                "sender_email": m.sender_email,
                "subject": m.subject,
                "snippet": m.snippet,
                "classification": m.classification,
                "evidence_reason": m.evidence_reason,
                "received_at": m.received_at.isoformat(),
            }
            for m in rows
        ],
    }


@router.post("/smart-inbox/sync")
def sync_inbox(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return sync_smart_inbox_live(db, owner_user_id=current_user.id)


@router.post("/pipeline/{job_id}")
async def run_agents_on_job(job_id: int, req: PipelineRunRequest = PipelineRunRequest(), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return await run_job_intelligence_pipeline(
        db,
        job=job,
        perform_dns=req.perform_dns,
        check_website=req.check_website,
        generate_draft=req.generate_draft,
    )


@router.get("/safety-gate/{job_id}")
def get_safety_gate(job_id: int, recipient_email: Optional[str] = Query(default=None), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return run_application_safety_gate(db, job=job, recipient_email=recipient_email)


@router.get("/agent-traces")
def list_agent_traces(limit: int = Query(default=60, ge=1, le=200), _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(AgentTrace).order_by(AgentTrace.created_at.desc()).limit(limit).all()
    return [
        {
            "id": t.id,
            "run_id": t.run_id,
            "agent_name": t.agent_name,
            "entity_type": t.entity_type,
            "entity_id": t.entity_id,
            "status": t.status,
            "duration_ms": t.duration_ms,
            "permissions_used": safe_json_loads(t.permissions_used_json, []),
            "input_summary": t.input_summary,
            "output_summary": safe_json_loads(t.output_summary_json, {}),
            "error_message": t.error_message,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]
