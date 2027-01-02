from __future__ import annotations

import csv
import io
from typing import Any, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import APPLICATION_STATUSES, Application, ApplicationEvent, EmailDraft, Job, Resume, utcnow
from app.security import neutralize_csv_cell
from app.utils import safe_json_dumps, safe_json_loads

EXTERNAL_OUTCOME_STATUSES = {"reply_received", "assessment", "interview", "rejected", "selected"}


def create_application(
    db: Session,
    *,
    job_id: int,
    resume_id: Optional[int] = None,
    recipient_email: Optional[str] = None,
    application_channel: str = "email",
    status: Optional[str] = None,
    notes: Optional[str] = None,
    owner_user_id: Optional[int] = None,
) -> Application:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise ValueError("Job not found.")
    res_obj: Optional[Resume] = None
    if resume_id:
        rq = db.query(Resume).filter(Resume.id == resume_id)
        if owner_user_id is not None:
            rq = rq.filter(Resume.owner_user_id == owner_user_id)
        res_obj = rq.first()
        if not res_obj:
            raise ValueError("Resume not found.")

    norm_email = recipient_email.strip().lower() if recipient_email else None
    if application_channel == "email" and norm_email:
        dup_q = db.query(Application).filter(Application.job_id == job_id, Application.recipient_email == norm_email)
        if owner_user_id is not None:
            dup_q = dup_q.filter(Application.owner_user_id == owner_user_id)
        if dup_q.first():
            raise ValueError("Duplicate application prevented: an application already exists for this job and recipient.")
    if application_channel == "portal":
        dup_portal_q = db.query(Application).filter(Application.job_id == job_id, Application.application_channel == "portal")
        if owner_user_id is not None:
            dup_portal_q = dup_portal_q.filter(Application.owner_user_id == owner_user_id)
        if dup_portal_q.first():
            raise ValueError("Duplicate portal application prevented for this job.")

    init_status = status if status in APPLICATION_STATUSES else "shortlisted"
    if init_status in ("approved", "sent"):
        init_status = "draft_ready"

    app_row = Application(
        owner_user_id=owner_user_id,
        job_id=job_id,
        resume_id=resume_id,
        resume_filename_snapshot=res_obj.original_filename if res_obj else None,
        recipient_email=norm_email,
        application_channel=application_channel,
        status=init_status,
        notes=notes,
        is_test_fixture=False,
    )
    db.add(app_row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ValueError("Duplicate application prevented by database constraint.") from exc

    db.add(ApplicationEvent(
        application_id=app_row.id,
        from_status=None,
        to_status=init_status,
        actor="user",
        reason="Application record created.",
        evidence_json=safe_json_dumps({"channel": application_channel}),
    ))
    db.commit()
    db.refresh(app_row)
    return app_row


def update_application_status(
    db: Session,
    application_id: int,
    *,
    new_status: str,
    reason: str,
    actor: str = "user",
    evidence: dict[str, Any] | None = None,
    owner_user_id: Optional[int] = None,
) -> Application:
    if new_status not in APPLICATION_STATUSES:
        raise ValueError(f"Unsupported status '{new_status}'. Allowed: {', '.join(APPLICATION_STATUSES)}")
    aq = db.query(Application).filter(Application.id == application_id)
    if owner_user_id is not None:
        aq = aq.filter(Application.owner_user_id == owner_user_id)
    app_row = aq.first()
    if not app_row:
        raise ValueError("Application not found.")
    if new_status == "sent" and actor == "user" and not evidence:
        raise ValueError("External 'sent' status requires Gmail message evidence or must be triggered via the Send endpoint.")
    if new_status in EXTERNAL_OUTCOME_STATUSES and not (reason and reason.strip()):
        raise ValueError("Updating an external outcome requires a reason or evidence note.")

    prev = app_row.status
    app_row.status = new_status
    if new_status == "approved":
        app_row.approved_at = utcnow()
        app_row.approved_by = actor
    elif prev == "approved" and new_status in ("draft_ready", "shortlisted", "discovered"):
        app_row.approved_at = None
        app_row.approved_by = None
    app_row.last_evidence_note = reason
    app_row.updated_at = utcnow()

    db.add(ApplicationEvent(
        application_id=app_row.id,
        from_status=prev,
        to_status=new_status,
        actor=actor,
        reason=reason,
        evidence_json=safe_json_dumps(evidence or {}),
    ))
    db.commit()
    db.refresh(app_row)
    try:
        from app.services.care_ranking import record_outcome_feedback

        record_outcome_feedback(db, app_row)
    except Exception:
        pass
    return app_row


def batch_approve_applications(
    db: Session,
    application_ids: list[int],
    *,
    confirm_explicit_approval: bool,
    owner_user_id: Optional[int] = None,
) -> dict[str, Any]:
    if not confirm_explicit_approval:
        raise PermissionError("Explicit approval confirmation checkbox must be checked before approving emails.")
    approved: list[int] = []
    skipped: list[dict[str, Any]] = []
    for app_id in application_ids:
        rq = db.query(Application).filter(Application.id == app_id)
        if owner_user_id is not None:
            rq = rq.filter(Application.owner_user_id == owner_user_id)
        row = rq.first()
        if not row:
            skipped.append({"id": app_id, "reason": "not_found"})
            continue
        if row.status in ("sent", "approved"):
            skipped.append({"id": app_id, "reason": f"already_{row.status}"})
            continue
        if row.application_channel == "email" and not row.recipient_email:
            skipped.append({"id": app_id, "reason": "missing_recipient_email"})
            continue
        if row.application_channel == "email":
            dq = db.query(EmailDraft).filter(EmailDraft.job_id == row.job_id, EmailDraft.is_active.is_(True))
            if owner_user_id is not None:
                dq = dq.filter(EmailDraft.owner_user_id == owner_user_id)
            if not dq.first():
                skipped.append({"id": app_id, "reason": "missing_email_draft"})
                continue
        prev = row.status
        row.status = "approved"
        row.approved_at = utcnow()
        row.approved_by = "user_explicit_batch"
        row.last_evidence_note = "Explicitly approved by user after recipient & attachment preview."
        db.add(ApplicationEvent(
            application_id=row.id,
            from_status=prev,
            to_status="approved",
            actor="user",
            reason="Explicit user approval granted.",
            evidence_json=safe_json_dumps({"recipient": row.recipient_email, "resume_id": row.resume_id}),
        ))
        approved.append(app_id)
    db.commit()
    return {"approved_ids": approved, "skipped": skipped}


def export_applications_csv(db: Session, *, status_filter: Optional[str] = None, owner_user_id: Optional[int] = None) -> str:
    q = db.query(Application).filter(Application.is_test_fixture.is_(False))
    if owner_user_id is not None:
        q = q.filter(Application.owner_user_id == owner_user_id)
    if status_filter and status_filter in APPLICATION_STATUSES:
        q = q.filter(Application.status == status_filter)
    rows = q.order_by(Application.updated_at.desc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Application ID", "Job Title", "Company", "Location", "Source",
        "Channel", "Recipient Email", "Resume", "Status", "Approved At",
        "Sent At", "Gmail Message ID", "Source URL", "Last Evidence Note", "Updated At",
    ])
    for r in rows:
        job = r.job
        res = r.resume
        writer.writerow([
            neutralize_csv_cell(r.id),
            neutralize_csv_cell(job.title if job else ""),
            neutralize_csv_cell(job.company if job else ""),
            neutralize_csv_cell(job.location if job else ""),
            neutralize_csv_cell(job.source_name if job else ""),
            neutralize_csv_cell(r.application_channel),
            neutralize_csv_cell(r.recipient_email or ""),
            neutralize_csv_cell(res.original_filename if res else ""),
            neutralize_csv_cell(r.status),
            neutralize_csv_cell(r.approved_at.isoformat() if r.approved_at else ""),
            neutralize_csv_cell(r.sent_at.isoformat() if r.sent_at else ""),
            neutralize_csv_cell(r.gmail_message_id or ""),
            neutralize_csv_cell(job.source_url if job else ""),
            neutralize_csv_cell(r.last_evidence_note or ""),
            neutralize_csv_cell(r.updated_at.isoformat() if r.updated_at else ""),
        ])
    return buf.getvalue()


def serialize_application(a: Application) -> dict[str, Any]:
    job = a.job
    res = a.resume
    draft = next((d for d in a.drafts if d.is_active), None)
    return {
        "id": a.id,
        "job_id": a.job_id,
        "job_title": job.title if job else "",
        "company": job.company if job else "",
        "location": job.location if job else "",
        "source_name": job.source_name if job else "",
        "source_url": job.source_url if job else "",
        "apply_url": job.apply_url if job else None,
        "resume_id": a.resume_id,
        "resume_filename": a.resume_filename_snapshot or (res.original_filename if res else None),
        "resume_title": res.title if res else None,
        "recipient_email": a.recipient_email,
        "application_channel": a.application_channel,
        "status": a.status,
        "is_dry_run": bool(a.is_dry_run),
        "approved_at": a.approved_at.isoformat() if a.approved_at else None,
        "approved_by": a.approved_by,
        "sent_at": a.sent_at.isoformat() if a.sent_at else None,
        "gmail_message_id": a.gmail_message_id,
        "gmail_thread_id": a.gmail_thread_id,
        "last_evidence_note": a.last_evidence_note,
        "last_error": a.last_error,
        "notes": a.notes,
        "has_draft": draft is not None,
        "draft_subject": draft.subject if draft else None,
        "draft_id": draft.id if draft else None,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
        "events": [
            {
                "id": e.id,
                "from_status": e.from_status,
                "to_status": e.to_status,
                "actor": e.actor,
                "reason": e.reason,
                "evidence": safe_json_loads(e.evidence_json, {}),
                "created_at": e.created_at.isoformat(),
            }
            for e in a.events
        ],
    }
