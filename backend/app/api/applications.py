from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import APPLICATION_STATUSES, Application, Job
from app.models.schemas import ApplicationCreateRequest, ApplicationStatusUpdateRequest, BatchApproveRequest
from app.services.application_service import (
    batch_approve_applications,
    create_application,
    export_applications_csv,
    serialize_application,
    update_application_status,
)

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("")
def list_applications(
    status: str = Query(default="all"),
    q: str = Query(default=""),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(Application).join(Job, Job.id == Application.job_id).filter(Application.is_test_fixture.is_(False))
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
def create_app(req: ApplicationCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        app_row = create_application(
            db,
            job_id=req.job_id,
            resume_id=req.resume_id,
            recipient_email=req.recipient_email,
            application_channel=req.application_channel,
            status=req.status,
            notes=req.notes,
        )
        return serialize_application(app_row)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/export/csv")
def export_csv(status: Optional[str] = Query(default=None), db: Session = Depends(get_db)):
    csv_text = export_applications_csv(db, status_filter=status)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="careerpilot_applications.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/approve-batch")
def approve_batch(req: BatchApproveRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return batch_approve_applications(
            db, req.application_ids, confirm_explicit_approval=req.confirm_explicit_approval
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/{application_id}")
def get_app(application_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    a = db.query(Application).filter(Application.id == application_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Application not found.")
    return serialize_application(a)


@router.patch("/{application_id}/status")
def patch_status(
    application_id: int, req: ApplicationStatusUpdateRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        row = update_application_status(
            db,
            application_id,
            new_status=req.status,
            reason=req.reason,
            actor=req.actor,
            evidence=req.evidence,
        )
        return serialize_application(row)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
