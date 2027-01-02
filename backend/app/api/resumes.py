from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.ml.embeddings import get_embedding_engine_status
from app.models.entities import Application, Job, Resume, User, UserJobMatch
from app.models.schemas import MatchRequest
from app.security import ensure_within_directory
from app.services.auth_service import get_active_resume_for_user, get_current_user
from app.services.matching import recompute_user_matches
from app.services.resume_service import (
    compute_job_resume_match,
    preview_parse_resume_bytes,
    recommend_best_resume,
    replace_resume_file,
    save_uploaded_resume,
    serialize_resume,
)
from app.utils import safe_json_dumps, safe_json_loads

router = APIRouter(prefix="/resumes", tags=["resumes"])


class ResumeMetaUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=180)
    category: Optional[str] = Field(default=None, max_length=80)
    is_default: Optional[bool] = None
    is_active_selected: Optional[bool] = None
    candidate_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    university: Optional[str] = None
    graduation_year: Optional[str] = None
    cgpa: Optional[str] = None
    skills: Optional[list[str]] = None
    soft_skills: Optional[list[str]] = None
    education: Optional[list[str]] = None
    experience: Optional[list[str]] = None
    internships: Optional[list[str]] = None
    projects: Optional[list[str]] = None
    certifications: Optional[list[str]] = None
    achievements: Optional[list[str]] = None
    research_papers: Optional[list[str]] = None
    languages: Optional[list[str]] = None


def _get_owned_resume(db: Session, resume_id: int, user: User) -> Resume:
    r = db.query(Resume).filter(Resume.id == resume_id, Resume.owner_user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return r


@router.get("")
def list_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    active = get_active_resume_for_user(db, current_user)
    resumes = (
        db.query(Resume)
        .filter(Resume.owner_user_id == current_user.id, Resume.is_active.is_(True), Resume.is_test_fixture.is_(False))
        .order_by(Resume.is_default.desc(), Resume.updated_at.desc())
        .all()
    )
    return {
        "engine_status": get_embedding_engine_status(),
        "active_resume_id": active.id if active else None,
        "items": [serialize_resume(r, active_resume_id=active.id if active else None) for r in resumes],
    }


@router.post("/preview-parse")
async def preview_parse(
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Extract and preview resume fields before persisting — allows manual corrections."""
    try:
        content = await file.read()
        return preview_parse_resume_bytes(file.filename or "resume.pdf", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read resume file: {type(exc).__name__}") from exc


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    category: str = Form(default="General"),
    is_default: bool = Form(default=False),
    set_active: bool = Form(default=True),
    manual_overrides_json: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        content = await file.read()
        overrides = json.loads(manual_overrides_json) if manual_overrides_json else None
        resume = save_uploaded_resume(
            db,
            filename=file.filename or "resume.pdf",
            content=content,
            title=title,
            category=category,
            is_default=is_default,
            set_active=set_active,
            owner_user=current_user,
            manual_overrides=overrides if isinstance(overrides, dict) else None,
        )
        return serialize_resume(resume, active_resume_id=current_user.active_resume_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse resume: {exc}") from exc


@router.put("/{resume_id}/replace")
async def replace_resume(
    resume_id: int,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    category: Optional[str] = Form(default=None),
    manual_overrides_json: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = _get_owned_resume(db, resume_id, current_user)
    try:
        content = await file.read()
        overrides = json.loads(manual_overrides_json) if manual_overrides_json else None
        updated = replace_resume_file(
            db,
            resume=r,
            filename=file.filename or r.original_filename,
            content=content,
            owner_user=current_user,
            category=category,
            title=title,
            manual_overrides=overrides if isinstance(overrides, dict) else None,
        )
        return serialize_resume(updated, active_resume_id=current_user.active_resume_id)
    except ValueError as exc:
        # Original resume remains untouched on validation/parse failure!
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to replace resume: {exc}") from exc


@router.post("/{resume_id}/activate")
def activate_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = _get_owned_resume(db, resume_id, current_user)
    current_user.active_resume_id = r.id
    db.commit()
    recompute = recompute_user_matches(db, current_user, resume=r)
    return {
        "resume": serialize_resume(r, active_resume_id=r.id),
        "recomputed": recompute,
    }


@router.get("/{resume_id}")
def get_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = _get_owned_resume(db, resume_id, current_user)
    return serialize_resume(r, active_resume_id=current_user.active_resume_id)


@router.put("/{resume_id}")
def update_resume(
    resume_id: int,
    req: ResumeMetaUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = _get_owned_resume(db, resume_id, current_user)
    if req.title is not None:
        r.title = req.title.strip()[:180]
    if req.category is not None:
        r.category = req.category.strip()[:80]
    if req.is_default is True:
        db.query(Resume).filter(Resume.owner_user_id == current_user.id).update({"is_default": False})
        r.is_default = True
    elif req.is_default is False:
        r.is_default = False
    if req.is_active_selected is True:
        current_user.active_resume_id = r.id

    for field in ("candidate_name", "email", "phone", "location", "linkedin_url", "github_url", "portfolio_url", "university", "graduation_year", "cgpa"):
        val = getattr(req, field)
        if val is not None:
            setattr(r, field, val.strip() or None)

    json_changed = False
    for lk in ("skills", "soft_skills", "education", "experience", "internships", "projects", "certifications", "achievements", "research_papers", "languages"):
        val = getattr(req, lk)
        if val is not None:
            setattr(r, f"{lk}_json", safe_json_dumps([x.strip() for x in val if x.strip()]))
            json_changed = True

    db.commit()
    db.refresh(r)

    if json_changed or req.is_active_selected:
        recompute_user_matches(db, current_user, resume=r if current_user.active_resume_id == r.id else None)
    return serialize_resume(r, active_resume_id=current_user.active_resume_id)


@router.get("/{resume_id}/download")
def download_resume(
    resume_id: int,
    inline: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    r = _get_owned_resume(db, resume_id, current_user)
    settings = get_settings()
    try:
        path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / r.stored_filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored resume file not found on disk.")
    media_type = (
        "application/pdf"
        if r.file_extension == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    disp = "inline" if inline and r.file_extension == ".pdf" else "attachment"
    return FileResponse(
        path=str(path),
        filename=r.original_filename,
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{disp}; filename="{r.original_filename}"',
        },
    )


@router.delete("/{resume_id}")
def delete_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = _get_owned_resume(db, resume_id, current_user)
    used_in_app = db.query(Application).filter(Application.resume_id == r.id).first() is not None
    if used_in_app:
        # Preserve historical application attachment snapshot & soft-archive resume row
        db.query(Application).filter(
            Application.resume_id == r.id,
            Application.resume_filename_snapshot.is_(None),
        ).update({"resume_filename_snapshot": r.original_filename})
        r.is_active = False
        r.is_default = False
    else:
        settings = get_settings()
        try:
            path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / r.stored_filename)
            if path.exists():
                path.unlink()
        except Exception:
            pass
        db.delete(r)

    db.query(UserJobMatch).filter(UserJobMatch.user_id == current_user.id, UserJobMatch.resume_id == resume_id).delete()
    if current_user.active_resume_id == resume_id:
        next_res = (
            db.query(Resume)
            .filter(Resume.owner_user_id == current_user.id, Resume.id != resume_id, Resume.is_active.is_(True))
            .order_by(Resume.is_default.desc(), Resume.updated_at.desc())
            .first()
        )
        current_user.active_resume_id = next_res.id if next_res else None
    db.commit()
    recompute_user_matches(db, current_user)
    return {"deleted": resume_id, "archived_for_history": used_in_app}


@router.post("/match/{job_id}")
def match_resumes_for_job(
    job_id: int,
    req: MatchRequest = MatchRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if req.resume_id:
        r = _get_owned_resume(db, req.resume_id, current_user)
        matches = [compute_job_resume_match(db, job, r)]
        db.commit()
    else:
        matches = recommend_best_resume(db, job, owner_user_id=current_user.id)
    return {
        "job_id": job_id,
        "matches": [
            {
                "id": m.id,
                "resume_id": m.resume_id,
                "resume_title": m.resume.title if m.resume else "",
                "resume_category": m.resume.category if m.resume else "",
                "overall_score": m.overall_score,
                "semantic_score": m.semantic_score,
                "skills_score": m.skills_score,
                "education_score": m.education_score,
                "eligibility_score": m.eligibility_score,
                "scoring_engine": m.scoring_engine,
                "matching_skills": safe_json_loads(m.matching_skills_json, []),
                "missing_skills": safe_json_loads(m.missing_skills_json, []),
                "eligibility_concerns": safe_json_loads(m.eligibility_concerns_json, []),
                "explanation": m.explanation,
                "is_recommended": m.is_recommended,
            }
            for m in matches
        ],
    }
