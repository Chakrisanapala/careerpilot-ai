from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import smtplib
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import (
    AIConversationMessage,
    Application,
    AuthToken,
    GmailAccount,
    Resume,
    User,
    UserHiddenJob,
    UserNotification,
    UserProfile,
    UserSavedJob,
    UserSavedSearch,
    UserSession,
    utcnow,
)
from app.utils import safe_json_dumps, safe_json_loads

logger = logging.getLogger(__name__)

_HASHER = PasswordHasher()  # Argon2id with library-recommended secure defaults

# Simple sliding-window in-memory rate limiter (safe for single-process local/Windows deployment)
_RL_LOCK = threading.Lock()
_RL_BUCKETS: dict[str, deque[float]] = defaultdict(deque)

LEGACY_OWNER_EMAIL = "legacy-owner@local.invalid"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> tuple[bool, bool]:
    """Return (is_valid, needs_rehash)."""
    if not password_hash or password_hash == "!LOCKED!":
        return False, False
    try:
        _HASHER.verify(password_hash, password)
        return True, _HASHER.check_needs_rehash(password_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False


def validate_password_strength(password: str) -> tuple[bool, int, list[str]]:
    issues: list[str] = []
    score = 0
    if len(password) >= 8:
        score += 1
    else:
        issues.append("Use at least 8 characters.")
    if re.search(r"[a-z]", password) and re.search(r"[A-Z]", password):
        score += 1
    else:
        issues.append("Include both uppercase and lowercase letters.")
    if re.search(r"\d", password):
        score += 1
    else:
        issues.append("Include at least one number.")
    if re.search(r"[^A-Za-z0-9]", password) or len(password) >= 12:
        score += 1
    else:
        issues.append("Include a special character or use 12+ characters.")
    return (len(password) >= 8 and score >= 2), score, issues


def hash_opaque_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def check_rate_limit(key: str, *, max_attempts: Optional[int] = None, window_seconds: Optional[int] = None) -> None:
    s = get_settings()
    limit = max_attempts or s.auth_rate_limit_max_attempts
    window = window_seconds or s.auth_rate_limit_window_seconds
    now = time.monotonic()
    with _RL_LOCK:
        dq = _RL_BUCKETS[key]
        while dq and now - dq[0] > window:
            dq.popleft()
        if len(dq) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Too many authentication attempts. Please wait a few minutes and try again.",
            )
        dq.append(now)


def reset_rate_limits() -> None:
    """Used by test suite only."""
    with _RL_LOCK:
        _RL_BUCKETS.clear()


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def create_user_session(
    db: Session,
    *,
    user: User,
    remember_me: bool = False,
    request: Optional[Request] = None,
) -> tuple[str, UserSession]:
    s = get_settings()
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    ttl = timedelta(days=s.remember_me_ttl_days) if remember_me else timedelta(hours=s.session_ttl_hours)
    ua = (request.headers.get("user-agent", "")[:250] if request else "") or None
    ip = (request.client.host if (request and request.client) else None)
    sess = UserSession(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        csrf_token=csrf_token,
        user_agent=ua,
        ip_address=ip,
        remember_me=remember_me,
        expires_at=utcnow() + ttl,
        created_at=utcnow(),
        last_seen_at=utcnow(),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return raw_token, sess


def set_auth_cookies(response: Response, *, raw_token: str, csrf_token: str, remember_me: bool = False) -> None:
    s = get_settings()
    max_age = (s.remember_me_ttl_days * 86400) if remember_me else (s.session_ttl_hours * 3600)
    response.set_cookie(
        key=s.session_cookie_name,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        path="/",
    )
    # Readable double-submit CSRF cookie matched against X-CSRF-Token header & DB session.csrf_token
    response.set_cookie(
        key=s.csrf_cookie_name,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        samesite="lax",
        secure=s.cookie_secure,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(key=s.session_cookie_name, path="/")
    response.delete_cookie(key=s.csrf_cookie_name, path="/")


def get_session_from_request(db: Session, request: Request) -> Optional[UserSession]:
    s = get_settings()
    raw_token = request.cookies.get(s.session_cookie_name)
    if not raw_token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header[7:].strip()
    if not raw_token:
        return None
    sess = (
        db.query(UserSession)
        .filter(UserSession.token_hash == hash_opaque_token(raw_token))
        .first()
    )
    if not sess or sess.revoked_at is not None:
        return None
    exp = _as_utc(sess.expires_at)
    if exp and exp < utcnow():
        return None
    return sess


def verify_csrf_if_cookie_auth(request: Request, session: UserSession) -> None:
    if request.method.upper() in SAFE_METHODS:
        return
    s = get_settings()
    # If authenticated strictly via Authorization Bearer header (no cookie), CSRF cookie isn't used.
    if not request.cookies.get(s.session_cookie_name):
        return
    header_tok = request.headers.get("x-csrf-token", "")
    if not header_tok or not hmac.compare_digest(header_tok, session.csrf_token):
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token.")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    sess = get_session_from_request(db, request)
    if not sess:
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")
    user = db.query(User).filter(User.id == sess.user_id).first()
    if not user or not user.is_active or user.role == "legacy_locked":
        raise HTTPException(status_code=401, detail="Account is inactive or unavailable.")
    verify_csrf_if_cookie_auth(request, sess)
    # Lightweight last_seen update
    last = _as_utc(sess.last_seen_at)
    if not last or (utcnow() - last).total_seconds() > 120:
        sess.last_seen_at = utcnow()
        db.commit()
    request.state.user_session = sess
    return user


def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    sess = get_session_from_request(db, request)
    if not sess:
        return None
    user = db.query(User).filter(User.id == sess.user_id).first()
    if not user or not user.is_active or user.role == "legacy_locked":
        return None
    request.state.user_session = sess
    return user


def issue_auth_token(db: Session, *, user: User, purpose: str, ttl_hours: int = 24) -> str:
    raw = secrets.token_urlsafe(32)
    db.query(AuthToken).filter(
        AuthToken.user_id == user.id,
        AuthToken.purpose == purpose,
        AuthToken.used_at.is_(None),
    ).update({"used_at": utcnow()})
    db.add(
        AuthToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_opaque_token(raw),
            expires_at=utcnow() + timedelta(hours=ttl_hours),
            created_at=utcnow(),
        )
    )
    db.commit()
    return raw


def consume_auth_token(db: Session, *, raw_token: str, purpose: str) -> Optional[User]:
    tok = (
        db.query(AuthToken)
        .filter(
            AuthToken.token_hash == hash_opaque_token(raw_token),
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
        )
        .first()
    )
    if not tok:
        return None
    exp = _as_utc(tok.expires_at)
    if exp and exp < utcnow():
        return None
    tok.used_at = utcnow()
    user = db.query(User).filter(User.id == tok.user_id).first()
    db.commit()
    return user


def send_transactional_email(*, to_email: str, subject: str, body: str) -> tuple[bool, str]:
    """Send account verification/reset emails via configured SMTP.

    Never simulates success when SMTP credentials are absent.
    """
    s = get_settings()
    if not s.smtp_configured:
        return False, "configuration_required"
    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as server:
            if s.smtp_use_tls:
                server.starttls()
            if s.smtp_user and s.smtp_password:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
        return True, "sent"
    except Exception as exc:
        logger.error("Transactional email delivery failed: %s", exc)
        return False, f"delivery_error:{type(exc).__name__}"


def get_or_create_user_profile(db: Session, user: User) -> UserProfile:
    prof = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if not prof:
        prof = UserProfile(
            user_id=user.id,
            display_name=user.full_name,
            preferred_job_types_json=safe_json_dumps(["internship", "fresher"]),
            preferred_locations_json=safe_json_dumps(["India"]),
            preferred_work_modes_json=safe_json_dumps(["remote", "hybrid", "onsite"]),
            preferred_roles_json="[]",
            preferred_domains_json="[]",
            preferred_industries_json="[]",
            exclude_paid_training=True,
            exclude_registration_fee=True,
            exclude_suspicious=True,
            exclude_unpaid=False,
            exclude_senior=True,
            onboarding_completed=False,
            onboarding_step=1,
        )
        db.add(prof)
        db.commit()
        db.refresh(prof)
    return prof


def serialize_profile(user: User, prof: UserProfile) -> dict[str, Any]:
    domains = safe_json_loads(prof.preferred_domains_json, [])
    locs = safe_json_loads(prof.preferred_locations_json, ["India"])
    return {
        "user_id": user.id,
        "name": prof.display_name or user.full_name,
        "display_name": prof.display_name or user.full_name,
        "education": prof.education,
        "university": prof.university,
        "graduation_year": prof.graduation_year,
        "cgpa": prof.cgpa,
        "experience_level": prof.experience_level,
        "primary_interest": domains[0] if len(domains) > 0 else "",
        "secondary_interest": domains[1] if len(domains) > 1 else "",
        "additional_interests": domains[2:] if len(domains) > 2 else [],
        "preferred_roles": safe_json_loads(prof.preferred_roles_json, []),
        "preferred_domains": domains,
        "preferred_industries": safe_json_loads(prof.preferred_industries_json, []),
        "preferred_job_types": safe_json_loads(prof.preferred_job_types_json, ["internship", "fresher"]),
        "location": locs[0] if locs else "India",
        "preferred_locations": locs,
        "work_preferences": safe_json_loads(prof.preferred_work_modes_json, ["remote", "hybrid", "onsite"]),
        "preferred_work_modes": safe_json_loads(prof.preferred_work_modes_json, ["remote", "hybrid", "onsite"]),
        "availability": prof.availability,
        "min_stipend_inr": prof.min_stipend_inr,
        "min_salary_lpa": prof.min_salary_lpa,
        "willing_to_relocate": prof.willing_to_relocate,
        "exclude_paid_training": prof.exclude_paid_training,
        "exclude_registration_fee": prof.exclude_registration_fee,
        "exclude_suspicious": prof.exclude_suspicious,
        "exclude_unpaid": prof.exclude_unpaid,
        "exclude_senior": prof.exclude_senior,
        "match_weights": safe_json_loads(prof.match_weights_json, {}),
        "notifications_enabled": prof.notifications_enabled,
        "onboarding_completed": prof.onboarding_completed,
        "onboarding_step": prof.onboarding_step,
        "updated_at": prof.updated_at.isoformat() if prof.updated_at else None,
    }


def serialize_user(user: User, prof: Optional[UserProfile] = None) -> dict[str, Any]:
    s = get_settings()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "display_name": (prof.display_name if prof and prof.display_name else user.full_name),
        "is_email_verified": user.is_email_verified,
        "role": user.role,
        "active_resume_id": user.active_resume_id,
        "onboarding_completed": prof.onboarding_completed if prof else False,
        "onboarding_step": prof.onboarding_step if prof else 1,
        "smtp_configured": s.smtp_configured,
        "google_login_configured": s.google_login_configured,
        "created_at": user.created_at.isoformat(),
    }


def get_active_resume_for_user(db: Session, user: User) -> Optional[Resume]:
    if user.active_resume_id:
        r = (
            db.query(Resume)
            .filter(Resume.id == user.active_resume_id, Resume.owner_user_id == user.id, Resume.is_active.is_(True))
            .first()
        )
        if r:
            return r
    r = (
        db.query(Resume)
        .filter(Resume.owner_user_id == user.id, Resume.is_active.is_(True), Resume.is_test_fixture.is_(False))
        .order_by(Resume.is_default.desc(), Resume.updated_at.desc())
        .first()
    )
    if r and user.active_resume_id != r.id:
        user.active_resume_id = r.id
        db.commit()
    return r


def export_user_personal_data(db: Session, user: User) -> dict[str, Any]:
    prof = get_or_create_user_profile(db, user)
    resumes = db.query(Resume).filter(Resume.owner_user_id == user.id).all()
    apps = db.query(Application).filter(Application.owner_user_id == user.id).all()
    saved_ids = [r.job_id for r in db.query(UserSavedJob).filter(UserSavedJob.user_id == user.id).all()]
    hidden_ids = [r.job_id for r in db.query(UserHiddenJob).filter(UserHiddenJob.user_id == user.id).all()]
    searches = db.query(UserSavedSearch).filter(UserSavedSearch.user_id == user.id).all()
    gmails = db.query(GmailAccount).filter(GmailAccount.owner_user_id == user.id).all()
    notifs = db.query(UserNotification).filter(UserNotification.user_id == user.id).all()
    chats = db.query(AIConversationMessage).filter(AIConversationMessage.user_id == user.id).all()

    return {
        "exported_at": utcnow().isoformat(),
        "account": serialize_user(user, prof),
        "profile": serialize_profile(user, prof),
        "resumes": [
            {
                "id": r.id,
                "title": r.title,
                "category": r.category,
                "original_filename": r.original_filename,
                "version": r.version,
                "skills": safe_json_loads(r.skills_json, []),
                "education": safe_json_loads(r.education_json, []),
                "experience": safe_json_loads(r.experience_json, []),
                "projects": safe_json_loads(r.projects_json, []),
                "created_at": r.created_at.isoformat(),
            }
            for r in resumes
        ],
        "saved_job_ids": saved_ids,
        "hidden_job_ids": hidden_ids,
        "saved_searches": [{"id": s.id, "name": s.name, "filters": safe_json_loads(s.filters_json, {})} for s in searches],
        "applications": [
            {
                "id": a.id,
                "job_id": a.job_id,
                "recipient_email": a.recipient_email,
                "status": a.status,
                "is_dry_run": a.is_dry_run,
                "gmail_message_id": a.gmail_message_id,
                "resume_filename_snapshot": a.resume_filename_snapshot,
                "created_at": a.created_at.isoformat(),
            }
            for a in apps
        ],
        "connected_gmail_accounts": [{"email": g.email, "is_active": g.is_active} for g in gmails],
        "notifications_count": len(notifs),
        "ai_messages": [{"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()} for m in chats],
    }
