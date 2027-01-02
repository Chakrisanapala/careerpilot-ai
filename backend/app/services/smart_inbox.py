from __future__ import annotations

import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.entities import Application, ApplicationEvent, GmailAccount, InboxMessage, RecruitmentContact, utcnow
from app.services.gmail_service import SCOPE_GMAIL_READONLY, _build_credentials
from app.utils import safe_json_dumps, safe_json_loads

BOUNCE_PATTERN = re.compile(
    r"(?i)(mailer-daemon|delivery status notification|undeliverable|address not found|"
    r"mailbox unavailable|550\s+5\.1\.1|user unknown|message blocked|delivery failed)"
)
SELECTION_PATTERN = re.compile(
    r"(?i)(pleased to offer|offer letter|congratulations.{0,40}selected|welcome aboard|we are delighted to extend)"
)
INTERVIEW_PATTERN = re.compile(
    r"(?i)(schedule an? interview|interview invitation|technical round|hr round|zoom link|google meet|"
    r"calendar invite|availability for a call|panel interview)"
)
ASSESSMENT_PATTERN = re.compile(
    r"(?i)(online assessment|coding challenge|hackerrank|codility|take[- ]home assignment|"
    r"technical test|complete the assessment|aptitude test)"
)
REJECTION_PATTERN = re.compile(
    r"(?i)(unfortunately|regret to inform|not moving forward|other candidates|"
    r"decided not to proceed|position has been filled|unable to offer)"
)


def classify_reply_message(sender: str, subject: str, snippet: str) -> tuple[str, str]:
    """Deterministic explainable classifier for genuine recruitment emails."""
    combined = f"{sender}\n{subject}\n{snippet}"
    if BOUNCE_PATTERN.search(combined):
        return "bounce", "Matched delivery-failure / bounce pattern (e.g., mailer-daemon or 550 error)."
    if SELECTION_PATTERN.search(combined):
        return "selection", "Matched offer/selection language."
    if INTERVIEW_PATTERN.search(combined):
        return "interview", "Matched interview scheduling keywords."
    if ASSESSMENT_PATTERN.search(combined):
        return "assessment", "Matched assessment/coding-test keywords."
    if REJECTION_PATTERN.search(combined):
        return "rejection", "Matched polite rejection phrasing."
    if any(k in combined.lower() for k in ("application", "resume", "position", "role", "hiring", "thank you for applying")):
        return "reply_received", "Matched recruitment thread acknowledgment keywords."
    return "unrelated", "No recruitment-outcome keywords matched."


def ingest_inbox_message(
    db: Session,
    *,
    gmail_message_id: str,
    sender_email: str,
    subject: str,
    snippet: str,
    gmail_thread_id: Optional[str] = None,
    apply_status_update: bool = True,
    is_test_fixture: bool = False,
    owner_user_id: Optional[int] = None,
) -> InboxMessage:
    existing = db.query(InboxMessage).filter(InboxMessage.gmail_message_id == gmail_message_id).first()
    if existing:
        return existing

    classification, reason = classify_reply_message(sender_email, subject, snippet)

    # Match to tracked application by thread_id first, then sender email,
    # and for mailer-daemon bounces extract referenced recipient email from subject/snippet!
    app_row: Optional[Application] = None
    if gmail_thread_id:
        app_row = db.query(Application).filter(Application.gmail_thread_id == gmail_thread_id).first()
    if not app_row and sender_email and classification != "bounce":
        app_row = (
            db.query(Application)
            .filter(Application.recipient_email == sender_email.strip().lower())
            .order_by(Application.updated_at.desc())
            .first()
        )
    if not app_row and classification == "bounce":
        mentioned = re.findall(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b", f"{subject} {snippet}")
        for em in mentioned:
            low_em = em.lower()
            if "mailer-daemon" in low_em or "postmaster" in low_em:
                continue
            cand = (
                db.query(Application)
                .filter(Application.recipient_email == low_em)
                .order_by(Application.updated_at.desc())
                .first()
            )
            if cand:
                app_row = cand
                break

    msg = InboxMessage(
        owner_user_id=owner_user_id,
        gmail_message_id=gmail_message_id,
        gmail_thread_id=gmail_thread_id,
        application_id=app_row.id if app_row else None,
        sender_email=sender_email[:254],
        subject=subject[:320],
        snippet=snippet[:2000],
        classification=classification,
        confidence_note="rule_based_evidence",
        evidence_reason=reason,
        is_test_fixture=is_test_fixture,
        received_at=utcnow(),
    )
    db.add(msg)
    db.flush()

    status_map = {
        "bounce": "delivery_failed",
        "selection": "selected",
        "interview": "interview",
        "assessment": "assessment",
        "rejection": "rejected",
        "reply_received": "reply_received",
    }
    target_status = status_map.get(classification)
    if apply_status_update and app_row and target_status:
        prev = app_row.status
        if prev != target_status:
            app_row.status = target_status
            app_row.last_evidence_note = f"Smart Inbox ({classification}): {reason}"
            db.add(ApplicationEvent(
                application_id=app_row.id,
                from_status=prev,
                to_status=target_status,
                actor="gmail_api",
                reason=f"Classified reply '{subject[:120]}' as {classification}.",
                evidence_json=safe_json_dumps({"gmail_message_id": gmail_message_id, "classification": classification}),
            ))
        if classification == "bounce" and app_row.recipient_email:
            contact = (
                db.query(RecruitmentContact)
                .filter(RecruitmentContact.job_id == app_row.job_id, RecruitmentContact.email == app_row.recipient_email)
                .first()
            )
            if contact:
                contact.bounce_count += 1
                contact.last_delivery_status = "bounced"

    db.commit()
    db.refresh(msg)
    return msg


def sync_smart_inbox_live(db: Session, *, max_messages: int = 20, owner_user_id: Optional[int] = None) -> dict[str, Any]:
    """Read-only Smart Inbox sync using Gmail API.

    Strictly requires separate gmail.readonly scope authorization.
    """
    q = db.query(GmailAccount).filter(GmailAccount.is_active.is_(True))
    if owner_user_id is not None:
        q = q.filter(GmailAccount.owner_user_id == owner_user_id)
    acct = q.first()
    if not acct:
        return {"status": "configuration_required", "synced": 0, "message": "No Gmail account connected."}
    scopes = safe_json_loads(acct.scopes_json, [])
    if not acct.reply_tracking_enabled and SCOPE_GMAIL_READONLY not in scopes:
        return {
            "status": "authorization_required",
            "synced": 0,
            "message": "Separate read-only permission (gmail.readonly) has not been authorized. Use 'Authorize Reply Tracking' on the Gmail Connection page.",
        }

    try:
        from googleapiclient.discovery import build

        creds = _build_credentials(acct)
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        listing = service.users().messages().list(
            userId="me",
            q="newer_than:30d",
            maxResults=min(max_messages, 50),
        ).execute()
        messages = listing.get("messages") or []
        synced = 0
        for ref in messages:
            msg_id = ref["id"]
            if db.query(InboxMessage).filter(InboxMessage.gmail_message_id == msg_id).first():
                continue
            full = service.users().messages().get(
                userId="me", id=msg_id, format="metadata", metadataHeaders=["From", "Subject"]
            ).execute()
            hdrs = {h["name"].lower(): h["value"] for h in (full.get("payload", {}).get("headers") or [])}
            sender_raw = hdrs.get("from", "")
            em_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}", sender_raw)
            sender = em_match.group(0).lower() if em_match else sender_raw[:200]
            ingest_inbox_message(
                db,
                gmail_message_id=msg_id,
                gmail_thread_id=full.get("threadId"),
                sender_email=sender,
                subject=hdrs.get("subject", ""),
                snippet=full.get("snippet", ""),
                apply_status_update=True,
                is_test_fixture=False,
                owner_user_id=acct.owner_user_id,
            )
            synced += 1
        acct.last_sync_at = utcnow()
        db.commit()
        return {"status": "ok", "synced": synced, "checked": len(messages)}
    except Exception as exc:
        return {"status": "error", "synced": 0, "message": str(exc)}
