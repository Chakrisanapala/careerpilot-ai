from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Application, EmailDraft, Job, Resume, User
from app.models.schemas import EmailDraftGenerateRequest, EmailDraftUpdateRequest, ManualEmailVerifyRequest
from app.services.auth_service import get_current_user
from app.services.email_generator import generate_email_draft
from app.services.email_verification import verify_email_address

router = APIRouter(prefix="/emails", tags=["emails"])


def _serialize_draft(d: EmailDraft) -> dict[str, Any]:
    job = d.application.job if d.application else None
    return {
        "id": d.id,
        "application_id": d.application_id,
        "job_id": d.job_id,
        "job_title": job.title if job else None,
        "resume_id": d.resume_id,
        "recipient_email": d.recipient_email,
        "subject": d.subject,
        "body": d.body,
        "generator_provider": d.generator_provider,
        "model_name": d.model_name,
        "prompt_injection_flagged": d.prompt_injection_flagged,
        "user_edited": d.user_edited,
        "version": d.version,
        "is_active": d.is_active,
        "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(),
    }


@router.post("/verify")
def manual_verify_email(req: ManualEmailVerifyRequest, _current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return verify_email_address(
        req.email,
        company_website=req.company_website,
        company_name=req.company_name,
        perform_dns=True,
    )


@router.get("/drafts")
def list_drafts(
    job_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    q = db.query(EmailDraft).filter(EmailDraft.owner_user_id == current_user.id)
    if job_id is not None:
        q = q.filter(EmailDraft.job_id == job_id)
    drafts = q.order_by(EmailDraft.updated_at.desc()).limit(100).all()
    return [_serialize_draft(d) for d in drafts]


@router.post("/drafts/generate")
async def generate_draft(
    req: EmailDraftGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == req.job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    resume = db.query(Resume).filter(Resume.id == req.resume_id, Resume.owner_user_id == current_user.id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")

    app_row = (
        db.query(Application)
        .filter(
            Application.owner_user_id == current_user.id,
            Application.job_id == job.id,
            Application.application_channel == "email",
        )
        .first()
    )
    recipient = (req.recipient_email or (app_row.recipient_email if app_row else None) or "").strip().lower() or None

    draft = await generate_email_draft(
        db,
        job=job,
        resume=resume,
        recipient_email=recipient,
        application_id=app_row.id if app_row else None,
        custom_note=req.custom_note,
        tone=req.tone,
        provider_override=req.provider_override,
    )
    draft.owner_user_id = current_user.id
    if app_row and app_row.status in ("discovered", "unverified", "verified", "shortlisted"):
        app_row.status = "draft_ready"
        app_row.resume_id = resume.id
        app_row.resume_filename_snapshot = resume.original_filename
        if recipient:
            app_row.recipient_email = recipient
    db.commit()
    db.refresh(draft)
    from app.agents.orchestrator import run_application_safety_gate

    safety = run_application_safety_gate(db, job=job, recipient_email=recipient, draft=draft)
    out = _serialize_draft(draft)
    out["safety"] = safety
    return out


@router.put("/drafts/{draft_id}")
def update_draft(
    draft_id: int,
    req: EmailDraftUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    draft = db.query(EmailDraft).filter(EmailDraft.id == draft_id, EmailDraft.owner_user_id == current_user.id).first()
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    draft.subject = req.subject.strip()
    draft.body = req.body.strip()
    if req.recipient_email is not None:
        draft.recipient_email = req.recipient_email.strip().lower() or None
    draft.user_edited = True
    if draft.application_id:
        app_row = db.query(Application).filter(Application.id == draft.application_id, Application.owner_user_id == current_user.id).first()
        if app_row and req.recipient_email:
            app_row.recipient_email = draft.recipient_email
    db.commit()
    db.refresh(draft)
    return _serialize_draft(draft)
