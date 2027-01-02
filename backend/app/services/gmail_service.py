from __future__ import annotations

import base64
import logging
import mimetypes
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Optional, Protocol
from urllib.parse import urlencode

import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import Application, ApplicationEvent, EmailDraft, GmailAccount, RecruitmentContact, Resume, SendLog, utcnow
from app.security import decrypt_secret, encrypt_secret, ensure_within_directory, generate_oauth_state, verify_oauth_state
from app.utils import safe_json_dumps, safe_json_loads

logger = logging.getLogger(__name__)

# Minimal initial permission: send only!
SCOPE_GMAIL_SEND = "https://www.googleapis.com/auth/gmail.send"
# Separate optional upgrade permission for reply tracking:
SCOPE_GMAIL_READONLY = "https://www.googleapis.com/auth/gmail.readonly"
SCOPE_USERINFO_EMAIL = "https://www.googleapis.com/auth/userinfo.email"

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

_LAST_SEND_EPOCH: float = 0.0


class GmailTransport(Protocol):
    """Pluggable mail transport allowing mock Gmail delivery during automated tests."""

    def send_raw(self, raw_b64: str) -> tuple[str, str]:
        ...


class MockGmailTransport:
    """In-memory mock Gmail transport — guarantees zero real emails are ever transmitted."""

    def __init__(self, *, should_fail: bool = False, fail_reason: str = "Simulated 550 bounce"):
        self.sent_messages: list[str] = []
        self.should_fail = should_fail
        self.fail_reason = fail_reason

    def send_raw(self, raw_b64: str) -> tuple[str, str]:
        if self.should_fail:
            raise RuntimeError(self.fail_reason)
        self.sent_messages.append(raw_b64)
        idx = len(self.sent_messages)
        return f"MOCK-MSG-{idx}", f"MOCK-THREAD-{idx}"


class RealGmailTransport:
    def __init__(self, creds: Credentials):
        self._creds = creds

    def send_raw(self, raw_b64: str) -> tuple[str, str]:
        from googleapiclient.discovery import build

        service = build("gmail", "v1", credentials=self._creds, cache_discovery=False)
        sent = service.users().messages().send(userId="me", body={"raw": raw_b64}).execute()
        return str(sent.get("id") or ""), str(sent.get("threadId") or "")


def get_gmail_status(db: Session, *, owner_user_id: Optional[int] = None) -> dict[str, Any]:
    settings = get_settings()
    q = db.query(GmailAccount).filter(GmailAccount.is_active.is_(True))
    if owner_user_id is not None:
        q = q.filter(GmailAccount.owner_user_id == owner_user_id)
    acct = q.first()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    daily_sent = 0
    if acct:
        daily_sent = acct.daily_sent_count if acct.daily_sent_date == today else 0
    return {
        "oauth_configured": settings.gmail_oauth_configured,
        "redirect_uri": settings.google_redirect_uri,
        "dry_run": settings.gmail_dry_run,
        "daily_send_limit": settings.gmail_daily_send_limit,
        "min_seconds_between_sends": settings.gmail_min_seconds_between_sends,
        "connected": acct is not None,
        "account": (
            {
                "id": acct.id,
                "email": acct.email,
                "scopes": safe_json_loads(acct.scopes_json, []),
                "reply_tracking_enabled": acct.reply_tracking_enabled,
                "connected_at": acct.connected_at.isoformat(),
                "last_sync_at": acct.last_sync_at.isoformat() if acct.last_sync_at else None,
                "daily_sent_count": daily_sent,
                "daily_remaining": max(0, settings.gmail_daily_send_limit - daily_sent),
            }
            if acct
            else None
        ),
        "setup_note": (
            None
            if settings.gmail_oauth_configured
            else "Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env. See docs/gmail_oauth_setup.md."
        ),
    }


def build_oauth_authorization_url(*, include_reply_tracking: bool = False, owner_user_id: Optional[int] = None) -> dict[str, str]:
    settings = get_settings()
    if not settings.gmail_oauth_configured:
        raise ValueError("Google OAuth credentials are not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")
    scopes = [SCOPE_GMAIL_SEND, SCOPE_USERINFO_EMAIL]
    purpose = f"gmail_send_{owner_user_id}" if owner_user_id else "gmail_send"
    if include_reply_tracking:
        scopes.append(SCOPE_GMAIL_READONLY)
        purpose = f"gmail_reply_{owner_user_id}" if owner_user_id else "gmail_reply_upgrade"
    state = generate_oauth_state(purpose=purpose)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return {
        "authorization_url": f"{GOOGLE_AUTH_URL}?{urlencode(params)}",
        "state": state,
        "scopes": " ".join(scopes),
        "purpose": purpose,
    }


async def exchange_oauth_callback(db: Session, *, code: str, state: str) -> GmailAccount:
    settings = get_settings()
    if not settings.gmail_oauth_configured:
        raise ValueError("Google OAuth credentials are not configured.")
    ok, purpose_or_err = verify_oauth_state(state)
    if not ok:
        raise ValueError(f"Invalid or expired OAuth state parameter ({purpose_or_err}).")

    async with httpx.AsyncClient(timeout=20.0) as client:
        tok_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        tok_resp.raise_for_status()
        tok = tok_resp.json()
        access_token = tok["access_token"]
        refresh_token = tok.get("refresh_token")
        expires_in = int(tok.get("expires_in") or 3600)
        granted_scopes = str(tok.get("scope") or "").split()

        info_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        info_resp.raise_for_status()
        email = str(info_resp.json().get("email") or "").strip().lower()
        if not email:
            raise ValueError("Google userinfo response did not include an email address.")

    reply_enabled = SCOPE_GMAIL_READONLY in granted_scopes
    owner_user_id: Optional[int] = None
    if "_" in purpose_or_err:
        tail = purpose_or_err.rsplit("_", 1)[-1]
        if tail.isdigit():
            owner_user_id = int(tail)
    q_all = db.query(GmailAccount)
    q_one = db.query(GmailAccount).filter(GmailAccount.email == email)
    if owner_user_id is not None:
        q_all = q_all.filter(GmailAccount.owner_user_id == owner_user_id)
        q_one = q_one.filter(GmailAccount.owner_user_id == owner_user_id)
    q_all.update({"is_active": False})
    acct = q_one.first()
    expiry = datetime.now(timezone.utc) + __import__("datetime").timedelta(seconds=expires_in)

    if acct:
        acct.scopes_json = safe_json_dumps(granted_scopes)
        acct.reply_tracking_enabled = reply_enabled or acct.reply_tracking_enabled
        acct.encrypted_access_token = encrypt_secret(access_token)
        if refresh_token:
            acct.encrypted_refresh_token = encrypt_secret(refresh_token)
        acct.token_expiry = expiry
        acct.is_active = True
        acct.connected_at = utcnow()
    else:
        acct = GmailAccount(
            owner_user_id=owner_user_id,
            email=email,
            scopes_json=safe_json_dumps(granted_scopes),
            reply_tracking_enabled=reply_enabled,
            encrypted_access_token=encrypt_secret(access_token),
            encrypted_refresh_token=encrypt_secret(refresh_token),
            token_expiry=expiry,
            is_active=True,
            connected_at=utcnow(),
        )
        db.add(acct)
    db.commit()
    db.refresh(acct)
    return acct


async def disconnect_gmail_account(db: Session, *, owner_user_id: Optional[int] = None) -> bool:
    q = db.query(GmailAccount).filter(GmailAccount.is_active.is_(True))
    if owner_user_id is not None:
        q = q.filter(GmailAccount.owner_user_id == owner_user_id)
    acct = q.first()
    if not acct:
        return False
    token_to_revoke = decrypt_secret(acct.encrypted_refresh_token) or decrypt_secret(acct.encrypted_access_token)
    if token_to_revoke:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(GOOGLE_REVOKE_URL, params={"token": token_to_revoke})
        except Exception as exc:
            logger.warning("Token revocation request failed during disconnect (continuing local wipe): %s", exc)
    acct.encrypted_access_token = None
    acct.encrypted_refresh_token = None
    acct.is_active = False
    acct.reply_tracking_enabled = False
    db.commit()
    return True


def _build_credentials(acct: GmailAccount) -> Credentials:
    settings = get_settings()
    access = decrypt_secret(acct.encrypted_access_token)
    refresh = decrypt_secret(acct.encrypted_refresh_token)
    if not access and not refresh:
        raise RuntimeError("Stored Gmail credentials could not be decrypted. Reconnect your Gmail account.")
    creds = Credentials(
        token=access,
        refresh_token=refresh,
        token_uri=GOOGLE_TOKEN_URL,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=safe_json_loads(acct.scopes_json, [SCOPE_GMAIL_SEND]),
    )
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        acct.encrypted_access_token = encrypt_secret(creds.token)
        acct.token_expiry = creds.expiry
    return creds


def _build_mime_message(
    *,
    sender: str,
    recipient: str,
    subject: str,
    body: str,
    resume: Optional[Resume] = None,
) -> tuple[str, Optional[str]]:
    msg = EmailMessage()
    msg["To"] = recipient
    msg["From"] = sender
    msg["Subject"] = subject
    msg.set_content(body)
    attachment_name: Optional[str] = None
    if resume:
        settings = get_settings()
        path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / resume.stored_filename)
        if path.exists():
            data = path.read_bytes()
            mime_type, _ = mimetypes.guess_type(resume.original_filename)
            maintype, subtype = (mime_type or "application/octet-stream").split("/", 1)
            msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=resume.original_filename)
            attachment_name = resume.original_filename
    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    return raw_b64, attachment_name


def send_approved_application_email(
    db: Session,
    *,
    application_id: int,
    confirm_send: bool = False,
    transport: Optional[GmailTransport] = None,
    owner_user_id: Optional[int] = None,
) -> dict[str, Any]:
    """Send ONE explicitly approved application email via Gmail API (or dry-run safeguard).

    Blocks unapproved applications, duplicate sends, missing recipients, and quota violations.
    Never counts dry_run simulations as real submitted applications.
    """
    global _LAST_SEND_EPOCH
    settings = get_settings()
    app_q = db.query(Application).filter(Application.id == application_id)
    if owner_user_id is not None:
        app_q = app_q.filter(Application.owner_user_id == owner_user_id)
    app_row = app_q.first()
    if not app_row:
        raise ValueError("Application not found.")

    if not confirm_send:
        db.add(SendLog(
            owner_user_id=app_row.owner_user_id,
            application_id=app_row.id,
            recipient_email=app_row.recipient_email or "",
            subject="(send blocked)",
            status="blocked_unapproved",
            error_message="Explicit send confirmation flag was false.",
        ))
        db.commit()
        raise PermissionError("Explicit user send confirmation is required before sending any email.")

    if app_row.gmail_message_id or (app_row.status == "sent" and not app_row.is_dry_run):
        raise ValueError("Duplicate send prevented: this application has already been sent or previewed.")

    if app_row.status != "approved" or not app_row.approved_at:
        db.add(SendLog(
            owner_user_id=app_row.owner_user_id,
            application_id=app_row.id,
            recipient_email=app_row.recipient_email or "",
            subject="(send blocked)",
            status="blocked_unapproved",
            error_message=f"Application status is '{app_row.status}'; only explicitly approved emails can be sent.",
        ))
        db.commit()
        raise PermissionError("Only explicitly approved applications may be sent.")

    if not app_row.recipient_email:
        raise ValueError("No verified recipient email is attached to this application.")

    draft = (
        db.query(EmailDraft)
        .filter(EmailDraft.application_id == app_row.id, EmailDraft.is_active.is_(True))
        .first()
    )
    if not draft:
        draft_q = db.query(EmailDraft).filter(EmailDraft.job_id == app_row.job_id, EmailDraft.is_active.is_(True))
        if app_row.owner_user_id is not None:
            draft_q = draft_q.filter(EmailDraft.owner_user_id == app_row.owner_user_id)
        draft = draft_q.first()
    if not draft:
        raise ValueError("No active email draft found for this application.")

    resume = db.query(Resume).filter(Resume.id == (app_row.resume_id or draft.resume_id)).first()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Dry-run safety path — NEVER counted as a real submitted application!
    if settings.gmail_dry_run and transport is None:
        attachment_name = resume.original_filename if resume else None
        fake_msg_id = f"DRYRUN-{app_row.id}-{int(time.time())}"
        app_row.is_dry_run = True
        app_row.gmail_message_id = fake_msg_id
        app_row.last_evidence_note = "Dry-run preview recorded (GMAIL_DRY_RUN=true — NO real email transmitted; NOT counted as submitted)."
        db.add(SendLog(
            owner_user_id=app_row.owner_user_id,
            application_id=app_row.id,
            draft_id=draft.id,
            recipient_email=app_row.recipient_email,
            subject=draft.subject,
            attachment_filename=attachment_name,
            gmail_message_id=fake_msg_id,
            status="dry_run",
            is_dry_run=True,
        ))
        db.add(ApplicationEvent(
            application_id=app_row.id,
            from_status="approved",
            to_status="approved",
            actor="system",
            reason="Dry-run send preview completed (GMAIL_DRY_RUN=true; no real email sent; not counted as sent).",
            evidence_json=safe_json_dumps({"gmail_message_id": fake_msg_id, "dry_run": True}),
        ))
        db.commit()
        return {
            "status": "dry_run",
            "counted_as_sent": False,
            "gmail_message_id": fake_msg_id,
            "recipient": app_row.recipient_email,
            "attachment": attachment_name,
        }

    acct_q = db.query(GmailAccount).filter(GmailAccount.is_active.is_(True))
    if owner_user_id is not None:
        acct_q = acct_q.filter(GmailAccount.owner_user_id == owner_user_id)
    acct = acct_q.first()
    if transport is None and not acct:
        raise RuntimeError("No Gmail account connected. Connect Gmail OAuth first.")

    # Quota & rate-limit enforcement (skip sleep/token check only when explicit test transport supplied)
    if acct:
        if acct.daily_sent_date != today:
            acct.daily_sent_count = 0
            acct.daily_sent_date = today
        if acct.daily_sent_count >= settings.gmail_daily_send_limit:
            db.add(SendLog(
                application_id=app_row.id,
                gmail_account_id=acct.id,
                draft_id=draft.id,
                recipient_email=app_row.recipient_email,
                subject=draft.subject,
                status="rate_limited",
                error_message=f"Daily send limit ({settings.gmail_daily_send_limit}) reached.",
            ))
            db.commit()
            raise RuntimeError(f"Daily Gmail send limit ({settings.gmail_daily_send_limit}) reached.")

    if transport is None:
        elapsed = time.monotonic() - _LAST_SEND_EPOCH
        if _LAST_SEND_EPOCH > 0 and elapsed < settings.gmail_min_seconds_between_sends:
            raise RuntimeError(
                f"Rate limit active. Wait {settings.gmail_min_seconds_between_sends - elapsed:.1f}s before sending the next email."
            )

    try:
        sender_email = acct.email if acct else "mock-sender@example.test"
        active_transport = transport or RealGmailTransport(_build_credentials(acct))  # type: ignore[arg-type]
        raw_b64, attachment_name = _build_mime_message(
            sender=sender_email,
            recipient=app_row.recipient_email,
            subject=draft.subject,
            body=draft.body,
            resume=resume,
        )
        msg_id, thread_id = active_transport.send_raw(raw_b64)

        if transport is None:
            _LAST_SEND_EPOCH = time.monotonic()
        if acct:
            acct.daily_sent_count += 1
        app_row.is_dry_run = isinstance(active_transport, MockGmailTransport)
        app_row.status = "sent"
        app_row.sent_at = utcnow()
        app_row.gmail_message_id = msg_id
        app_row.gmail_thread_id = thread_id
        app_row.last_error = None
        if resume and not app_row.resume_filename_snapshot:
            app_row.resume_filename_snapshot = resume.original_filename
        send_status = "mock_sent" if isinstance(active_transport, MockGmailTransport) else "sent"
        app_row.last_evidence_note = f"Sent via {send_status} (message ID: {msg_id})."
        db.add(SendLog(
            owner_user_id=app_row.owner_user_id,
            application_id=app_row.id,
            gmail_account_id=acct.id if acct else None,
            draft_id=draft.id,
            recipient_email=app_row.recipient_email,
            subject=draft.subject,
            attachment_filename=attachment_name,
            gmail_message_id=msg_id,
            gmail_thread_id=thread_id,
            status=send_status,
            is_dry_run=isinstance(active_transport, MockGmailTransport),
        ))
        db.add(ApplicationEvent(
            application_id=app_row.id,
            from_status="approved",
            to_status="sent",
            actor="gmail_api",
            reason=f"Approved application email transmitted ({send_status}).",
            evidence_json=safe_json_dumps({"gmail_message_id": msg_id, "gmail_thread_id": thread_id}),
        ))
        db.commit()
        return {"status": send_status, "gmail_message_id": msg_id, "gmail_thread_id": thread_id, "recipient": app_row.recipient_email, "attachment": attachment_name}
    except Exception as exc:
        app_row.status = "delivery_failed"
        app_row.last_error = str(exc)
        contact = (
            db.query(RecruitmentContact)
            .filter(RecruitmentContact.job_id == app_row.job_id, RecruitmentContact.email == app_row.recipient_email)
            .first()
        )
        if contact:
            contact.bounce_count += 1
            contact.last_delivery_status = "send_failed"
        db.add(SendLog(
            owner_user_id=app_row.owner_user_id,
            application_id=app_row.id,
            gmail_account_id=acct.id if acct else None,
            draft_id=draft.id,
            recipient_email=app_row.recipient_email,
            subject=draft.subject,
            status="failed",
            error_message=str(exc),
        ))
        db.add(ApplicationEvent(
            application_id=app_row.id,
            from_status="approved",
            to_status="delivery_failed",
            actor="gmail_api",
            reason=f"Gmail send failed: {exc}",
        ))
        db.commit()
        raise
