from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.entities import Resume, User, UserSession, utcnow
from app.security import ensure_within_directory
from app.services.auth_service import (
    check_rate_limit,
    clear_auth_cookies,
    consume_auth_token,
    create_user_session,
    export_user_personal_data,
    get_active_resume_for_user,
    get_current_user,
    get_or_create_user_profile,
    hash_password,
    issue_auth_token,
    send_transactional_email,
    serialize_profile,
    serialize_user,
    set_auth_cookies,
    validate_password_strength,
    verify_password,
)
from app.utils import safe_json_dumps

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm_delete: bool = False


class AuthProfileUpdateRequest(BaseModel):
    profile: dict[str, Any]


@router.get("/config")
def auth_config() -> dict[str, Any]:
    s = get_settings()
    return {
        "smtp_configured": s.smtp_configured,
        "google_login_configured": s.google_login_configured,
        "cookie_secure": s.cookie_secure,
        "gmail_oauth_note": "Gmail OAuth for sending job applications is configured separately inside Settings → Connected Accounts.",
    }


@router.get("/google/status")
def google_login_status() -> dict[str, Any]:
    s = get_settings()
    return {
        "configured": s.google_login_configured,
        "status": "ready" if s.google_login_configured else "configuration_required",
        "detail": (
            "Google Sign-In is configured."
            if s.google_login_configured
            else "Set GOOGLE_LOGIN_CLIENT_ID and GOOGLE_LOGIN_CLIENT_SECRET in .env to enable Google Sign-In."
        ),
    }


@router.post("/register")
def register(req: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    ip = request.client.host if request.client else "unknown"
    check_rate_limit(f"register:{ip}")

    if req.password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")
    ok_pw, _score, issues = validate_password_strength(req.password)
    if not ok_pw:
        raise HTTPException(status_code=400, detail=" ".join(issues) or "Password is too weak.")

    norm_email = req.email.strip().lower()
    if db.query(User).filter(User.email == norm_email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=norm_email,
        full_name=req.full_name.strip(),
        password_hash=hash_password(req.password),
        is_email_verified=False,
        role="user",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    prof = get_or_create_user_profile(db, user)
    verify_raw = issue_auth_token(db, user=user, purpose="email_verify", ttl_hours=24)
    s = get_settings()
    verify_url = f"{s.frontend_origin}/verify-email?token={verify_raw}"
    sent_ok, mail_status = send_transactional_email(
        to_email=user.email,
        subject="Verify your CareerPilot AI email address",
        body=f"Hi {user.full_name},\n\nVerify your email by opening this link (valid for 24 hours):\n{verify_url}\n\nIf you did not create this account, ignore this message.",
    )

    raw_sess, sess = create_user_session(db, user=user, remember_me=False, request=request)
    set_auth_cookies(response, raw_token=raw_sess, csrf_token=sess.csrf_token, remember_me=False)

    return {
        "user": serialize_user(user, prof),
        "profile": serialize_profile(user, prof),
        "csrf_token": sess.csrf_token,
        "email_verification_sent": sent_ok,
        "email_delivery_status": mail_status,
        "email_delivery_note": (
            "Verification email sent."
            if sent_ok
            else "SMTP email delivery is not configured on this server. Set SMTP_HOST and SMTP_FROM in .env to send verification emails."
        ),
    }


@router.post("/login")
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    ip = request.client.host if request.client else "unknown"
    norm_email = req.email.strip().lower()
    check_rate_limit(f"login:{ip}:{norm_email}")

    user = db.query(User).filter(User.email == norm_email).first()
    if not user or not user.is_active or user.role == "legacy_locked":
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    valid, needs_rehash = verify_password(user.password_hash, req.password)
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if needs_rehash:
        user.password_hash = hash_password(req.password)
        db.commit()

    prof = get_or_create_user_profile(db, user)
    raw_sess, sess = create_user_session(db, user=user, remember_me=req.remember_me, request=request)
    set_auth_cookies(response, raw_token=raw_sess, csrf_token=sess.csrf_token, remember_me=req.remember_me)

    active_res = get_active_resume_for_user(db, user)
    return {
        "user": serialize_user(user, prof),
        "profile": serialize_profile(user, prof),
        "active_resume_id": active_res.id if active_res else None,
        "csrf_token": sess.csrf_token,
    }


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.services.auth_service import get_session_from_request

    sess = get_session_from_request(db, request)
    if sess:
        sess.revoked_at = utcnow()
        db.commit()
    clear_auth_cookies(response)
    return {"logged_out": True}


@router.post("/logout-all")
def logout_all(response: Response, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    db.query(UserSession).filter(
        UserSession.user_id == current_user.id,
        UserSession.revoked_at.is_(None),
    ).update({"revoked_at": utcnow()})
    db.commit()
    clear_auth_cookies(response)
    return {"logged_out_all": True}


@router.get("/me")
def get_me(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    prof = get_or_create_user_profile(db, current_user)
    sess: Optional[UserSession] = getattr(request.state, "user_session", None)
    active_res = get_active_resume_for_user(db, current_user)
    return {
        "user": serialize_user(current_user, prof),
        "profile": serialize_profile(current_user, prof),
        "active_resume_id": active_res.id if active_res else None,
        "csrf_token": sess.csrf_token if sess else None,
    }


@router.put("/profile")
def update_my_profile(
    req: AuthProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prof = get_or_create_user_profile(db, current_user)
    data = req.profile or {}

    if "name" in data or "display_name" in data:
        new_name = str(data.get("display_name") or data.get("name") or "").strip()
        if new_name:
            prof.display_name = new_name[:180]
            current_user.full_name = new_name[:180]

    for field in ("education", "university", "graduation_year", "cgpa", "experience_level", "availability"):
        if field in data:
            setattr(prof, field, str(data[field] or "").strip()[:240])

    # Domain fields (accept legacy primary/secondary/additional or list)
    if "preferred_domains" in data and isinstance(data["preferred_domains"], list):
        prof.preferred_domains_json = safe_json_dumps([str(x).strip() for x in data["preferred_domains"] if str(x).strip()])
    elif any(k in data for k in ("primary_interest", "secondary_interest", "additional_interests")):
        merged = [
            x
            for x in [
                str(data.get("primary_interest") or "").strip(),
                str(data.get("secondary_interest") or "").strip(),
                *[str(a).strip() for a in (data.get("additional_interests") or []) if str(a).strip()],
            ]
            if x
        ]
        prof.preferred_domains_json = safe_json_dumps(list(dict.fromkeys(merged)))

    if "preferred_roles" in data and isinstance(data["preferred_roles"], list):
        prof.preferred_roles_json = safe_json_dumps([str(x).strip() for x in data["preferred_roles"] if str(x).strip()])
    if "preferred_industries" in data and isinstance(data["preferred_industries"], list):
        prof.preferred_industries_json = safe_json_dumps([str(x).strip() for x in data["preferred_industries"] if str(x).strip()])
    if "preferred_job_types" in data and isinstance(data["preferred_job_types"], list):
        prof.preferred_job_types_json = safe_json_dumps([str(x).strip().lower() for x in data["preferred_job_types"] if str(x).strip()])

    if "preferred_locations" in data and isinstance(data["preferred_locations"], list):
        prof.preferred_locations_json = safe_json_dumps([str(x).strip() for x in data["preferred_locations"] if str(x).strip()])
    elif "location" in data:
        loc_str = str(data["location"] or "").strip()
        locs = [x.strip() for x in loc_str.split(",") if x.strip()] or ["India"]
        prof.preferred_locations_json = safe_json_dumps(locs)

    if "preferred_work_modes" in data and isinstance(data["preferred_work_modes"], list):
        prof.preferred_work_modes_json = safe_json_dumps([str(x).strip().lower() for x in data["preferred_work_modes"] if str(x).strip()])
    elif "work_preferences" in data and isinstance(data["work_preferences"], list):
        prof.preferred_work_modes_json = safe_json_dumps([str(x).strip().lower() for x in data["work_preferences"] if str(x).strip()])

    if "min_stipend_inr" in data:
        prof.min_stipend_inr = int(data["min_stipend_inr"]) if data["min_stipend_inr"] not in (None, "") else None
    if "min_salary_lpa" in data:
        prof.min_salary_lpa = float(data["min_salary_lpa"]) if data["min_salary_lpa"] not in (None, "") else None

    for bfield in (
        "willing_to_relocate",
        "exclude_paid_training",
        "exclude_registration_fee",
        "exclude_suspicious",
        "exclude_unpaid",
        "exclude_senior",
        "notifications_enabled",
        "onboarding_completed",
    ):
        if bfield in data:
            setattr(prof, bfield, bool(data[bfield]))

    if "onboarding_step" in data and data["onboarding_step"] in (1, 2, 3):
        prof.onboarding_step = int(data["onboarding_step"])
    if "match_weights" in data and isinstance(data["match_weights"], dict):
        prof.match_weights_json = safe_json_dumps(data["match_weights"])

    db.commit()
    db.refresh(prof)
    db.refresh(current_user)

    # Recompute personalized matches whenever preferences change!
    try:
        from app.services.matching import recompute_user_matches

        recompute_user_matches(db, current_user)
    except Exception:
        pass

    return {"user": serialize_user(current_user, prof), "profile": serialize_profile(current_user, prof)}


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if req.new_password != req.confirm_password:
        raise HTTPException(status_code=400, detail="New passwords do not match.")
    valid, _ = verify_password(current_user.password_hash, req.current_password)
    if not valid:
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    ok_pw, _score, issues = validate_password_strength(req.new_password)
    if not ok_pw:
        raise HTTPException(status_code=400, detail=" ".join(issues))

    current_user.password_hash = hash_password(req.new_password)
    cur_sess: Optional[UserSession] = getattr(request.state, "user_session", None)
    q = db.query(UserSession).filter(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
    if cur_sess:
        q = q.filter(UserSession.id != cur_sess.id)
    q.update({"revoked_at": utcnow()})
    db.commit()
    return {"password_updated": True}


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    ip = request.client.host if request.client else "unknown"
    check_rate_limit(f"forgot:{ip}")
    s = get_settings()
    if not s.smtp_configured:
        return {
            "email_sent": False,
            "email_delivery_status": "configuration_required",
            "message": "Password reset email delivery is not configured (set SMTP_HOST and SMTP_FROM in .env). No email was sent.",
        }
    user = db.query(User).filter(User.email == req.email.strip().lower(), User.is_active.is_(True)).first()
    if user and user.role != "legacy_locked":
        raw_tok = issue_auth_token(db, user=user, purpose="password_reset", ttl_hours=1)
        reset_url = f"{s.frontend_origin}/reset-password?token={raw_tok}"
        send_transactional_email(
            to_email=user.email,
            subject="Reset your CareerPilot AI password",
            body=f"Hi {user.full_name},\n\nReset your password using this link (expires in 1 hour):\n{reset_url}\n\nIf you did not request this, ignore this email.",
        )
    # Neutral response prevents user enumeration
    return {
        "email_sent": True,
        "email_delivery_status": "sent_if_account_exists",
        "message": "If an account exists for that email address, a password reset link has been sent.",
    }


@router.post("/reset-password")
def reset_password(req: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if req.new_password != req.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")
    ok_pw, _score, issues = validate_password_strength(req.new_password)
    if not ok_pw:
        raise HTTPException(status_code=400, detail=" ".join(issues))
    user = consume_auth_token(db, raw_token=req.token, purpose="password_reset")
    if not user:
        raise HTTPException(status_code=400, detail="Reset link is invalid or has expired.")
    user.password_hash = hash_password(req.new_password)
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).update({"revoked_at": utcnow()})
    db.commit()
    return {"password_reset": True}


@router.post("/verify-email")
def verify_email(req: VerifyEmailRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = consume_auth_token(db, raw_token=req.token, purpose="email_verify")
    if not user:
        raise HTTPException(status_code=400, detail="Verification link is invalid or has expired.")
    user.is_email_verified = True
    db.commit()
    return {"email_verified": True}


@router.post("/resend-verification")
def resend_verification(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    check_rate_limit(f"verify:{current_user.id}", max_attempts=5, window_seconds=600)
    if current_user.is_email_verified:
        return {"email_sent": False, "email_delivery_status": "already_verified", "message": "Email is already verified."}
    s = get_settings()
    if not s.smtp_configured:
        return {
            "email_sent": False,
            "email_delivery_status": "configuration_required",
            "message": "SMTP email delivery is not configured. Configure SMTP_HOST and SMTP_FROM in .env.",
        }
    raw_tok = issue_auth_token(db, user=current_user, purpose="email_verify", ttl_hours=24)
    verify_url = f"{s.frontend_origin}/verify-email?token={raw_tok}"
    sent_ok, mail_status = send_transactional_email(
        to_email=current_user.email,
        subject="Verify your CareerPilot AI email address",
        body=f"Hi {current_user.full_name},\n\nVerify your email address here:\n{verify_url}",
    )
    return {
        "email_sent": sent_ok,
        "email_delivery_status": mail_status,
        "message": "Verification email sent." if sent_ok else "Failed to deliver verification email.",
    }


@router.get("/sessions")
def list_sessions(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    cur_sess: Optional[UserSession] = getattr(request.state, "user_session", None)
    rows = (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.last_seen_at.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "user_agent": s.user_agent or "Browser session",
            "ip_address": s.ip_address or "local",
            "remember_me": s.remember_me,
            "is_current": bool(cur_sess and s.id == cur_sess.id),
            "created_at": s.created_at.isoformat(),
            "last_seen_at": s.last_seen_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
        }
        for s in rows
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    s = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.user_id == current_user.id)
        .first()
    )
    if not s:
        raise HTTPException(status_code=404, detail="Session not found.")
    s.revoked_at = utcnow()
    db.commit()
    return {"revoked": session_id}


@router.get("/export-data")
def export_my_data(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return export_user_personal_data(db, current_user)


@router.delete("/account")
def delete_account(
    req: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not req.confirm_delete:
        raise HTTPException(status_code=400, detail="Explicit account deletion confirmation is required.")
    valid, _ = verify_password(current_user.password_hash, req.password)
    if not valid:
        raise HTTPException(status_code=400, detail="Password is incorrect.")

    # Remove stored resume files belonging strictly to this user
    settings = get_settings()
    for r in db.query(Resume).filter(Resume.owner_user_id == current_user.id).all():
        try:
            p = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / r.stored_filename)
            if p.exists():
                p.unlink()
        except Exception:
            pass

    db.delete(current_user)
    db.commit()
    clear_auth_cookies(response)
    return {"deleted": True}
