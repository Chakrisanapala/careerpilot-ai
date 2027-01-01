from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import SendLog
from app.models.schemas import BatchSendRequest, SendEmailRequest
from app.services.gmail_service import (
    build_oauth_authorization_url,
    disconnect_gmail_account,
    exchange_oauth_callback,
    get_gmail_status,
    send_approved_application_email,
)

router = APIRouter(prefix="/gmail", tags=["gmail"])


@router.get("/status")
def gmail_status(db: Session = Depends(get_db)) -> dict[str, Any]:
    return get_gmail_status(db)


@router.get("/connect")
def connect_gmail(include_reply_tracking: bool = Query(default=False)) -> dict[str, str]:
    try:
        return build_oauth_authorization_url(include_reply_tracking=include_reply_tracking)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/callback")
async def gmail_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    redirect_base = f"{settings.frontend_origin}/gmail"
    if error:
        return RedirectResponse(url=f"{redirect_base}?oauth_error={error}")
    if not code or not state:
        return RedirectResponse(url=f"{redirect_base}?oauth_error=missing_code_or_state")
    try:
        acct = await exchange_oauth_callback(db, code=code, state=state)
        return RedirectResponse(url=f"{redirect_base}?connected={acct.email}")
    except Exception as exc:
        return RedirectResponse(url=f"{redirect_base}?oauth_error={type(exc).__name__}")


@router.post("/disconnect")
async def disconnect(db: Session = Depends(get_db)) -> dict[str, Any]:
    ok = await disconnect_gmail_account(db)
    return {"disconnected": ok}


@router.post("/send")
def send_single(req: SendEmailRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return send_approved_application_email(
            db, application_id=req.application_id, confirm_send=req.confirm_send
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gmail delivery error: {exc}") from exc


@router.post("/send-batch")
def send_batch(req: BatchSendRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not req.confirm_send:
        raise HTTPException(status_code=403, detail="Explicit confirmation required to send batch emails.")
    results: list[dict[str, Any]] = []
    for app_id in req.application_ids:
        try:
            res = send_approved_application_email(db, application_id=app_id, confirm_send=True)
            results.append({"application_id": app_id, "ok": True, **res})
        except Exception as exc:
            results.append({"application_id": app_id, "ok": False, "error": str(exc)})
    return {"results": results}


@router.get("/delivery-failures")
def delivery_failures(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (
        db.query(SendLog)
        .filter(SendLog.status.in_(["failed", "rate_limited", "blocked_unapproved"]))
        .order_by(SendLog.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "application_id": r.application_id,
            "recipient_email": r.recipient_email,
            "subject": r.subject,
            "status": r.status,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/logs")
def send_logs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(SendLog).order_by(SendLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "application_id": r.application_id,
            "recipient_email": r.recipient_email,
            "subject": r.subject,
            "attachment_filename": r.attachment_filename,
            "gmail_message_id": r.gmail_message_id,
            "gmail_thread_id": r.gmail_thread_id,
            "status": r.status,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
