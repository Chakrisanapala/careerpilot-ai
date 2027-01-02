from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import APPLICATION_STATUSES, Application, Job, User
from app.models.schemas import ApplicationCreateRequest, ApplicationStatusUpdateRequest, BatchApproveRequest
from app.services.application_service import (
    batch_approve_applications,
    create_application,
    export_applications_csv,
    serialize_application,
    update_application_status,
)
from app.services.auth_service import get_current_user

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("")
def list_applications(
    status: str = Query(default="all"),
    q: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = (
        db.query(Application)
        .join(Job, Job.id == Application.job_id)
        .filter(Application.is_test_fixture.is_(False), Application.owner_user_id == current_user.id)
    )
    if status != "all":
        allowed = [s.strip() for s in status.split(",") if s.strip() in APPLICATION_STATUSES]
        if allowed:
            query = query.filter(Application.status.in_(allowed))
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter((Job.title.ilike(like)) | (Job.company.ilike(like)) | (Application.recipient_email.ilike(like)))
    rows = query.order_by(Application.updated_at.desc()).all()
    return {
        "statuses": APPLICATION_STATUSES,
        "total": len(rows),
        "items": [serialize_application(a) for a in rows],
    }


@router.post("")
def create_app(
    req: ApplicationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        app_row = create_application(
            db,
            job_id=req.job_id,
            resume_id=req.resume_id,
            recipient_email=req.recipient_email,
            application_channel=req.application_channel,
            status=req.status,
            notes=req.notes,
            owner_user_id=current_user.id,
        )
        return serialize_application(app_row)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/export/csv")
def export_csv(
    status: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    csv_text = export_applications_csv(db, status_filter=status, owner_user_id=current_user.id)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="careerpilot_applications.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/approve-batch")
def approve_batch(
    req: BatchApproveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return batch_approve_applications(
            db, req.application_ids, confirm_explicit_approval=req.confirm_explicit_approval, owner_user_id=current_user.id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/{application_id}")
def get_app(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    a = db.query(Application).filter(Application.id == application_id, Application.owner_user_id == current_user.id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Application not found.")
    return serialize_application(a)


@router.patch("/{application_id}/status")
def patch_status(
    application_id: int,
    req: ApplicationStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        row = update_application_status(
            db,
            application_id,
            new_status=req.status,
            reason=req.reason,
            actor=req.actor,
            evidence=req.evidence,
            owner_user_id=current_user.id,
        )
        return serialize_application(row)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
