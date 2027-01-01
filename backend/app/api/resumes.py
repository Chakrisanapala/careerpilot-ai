from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.ml.embeddings import get_embedding_engine_status
from app.models.entities import Job, Resume
from app.models.schemas import MatchRequest, ResumeUpdateRequest
from app.security import ensure_within_directory
from app.services.resume_service import (
    compute_job_resume_match,
    recommend_best_resume,
    save_uploaded_resume,
    serialize_resume,
)
from app.utils import safe_json_loads

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.get("")
def list_resumes(db: Session = Depends(get_db)) -> dict[str, Any]:
    resumes = db.query(Resume).filter(Resume.is_test_fixture.is_(False)).order_by(Resume.is_default.desc(), Resume.created_at.desc()).all()
    return {
        "engine_status": get_embedding_engine_status(),
        "items": [serialize_resume(r) for r in resumes],
    }


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    category: str = Form(default="General"),
    is_default: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        content = await file.read()
        resume = save_uploaded_resume(
            db,
            filename=file.filename or "resume.pdf",
            content=content,
            title=title,
            category=category,
            is_default=is_default,
        )
        return serialize_resume(resume)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse resume: {exc}") from exc


@router.get("/{resume_id}")
def get_resume(resume_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return serialize_resume(r)


@router.put("/{resume_id}")
def update_resume(resume_id: int, req: ResumeUpdateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    if req.title is not None:
        r.title = req.title.strip()
    if req.category is not None:
        r.category = req.category.strip()
    if req.is_default is True:
        db.query(Resume).update({"is_default": False})
        r.is_default = True
    elif req.is_default is False:
        r.is_default = False
    db.commit()
    db.refresh(r)
    return serialize_resume(r)


@router.get("/{resume_id}/download")
def download_resume(resume_id: int, db: Session = Depends(get_db)):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    settings = get_settings()
    try:
        path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / r.stored_filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored resume file not found on disk.")
    media_type = "application/pdf" if r.file_extension == ".pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(
        path=str(path),
        filename=r.original_filename,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{resume_id}")
def delete_resume(resume_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found.")
    settings = get_settings()
    try:
        path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / r.stored_filename)
        if path.exists():
            path.unlink()
    except Exception:
        pass
    db.delete(r)
    db.commit()
    return {"deleted": resume_id}


@router.post("/match/{job_id}")
def match_resumes_for_job(job_id: int, req: MatchRequest = MatchRequest(), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if req.resume_id:
        r = db.query(Resume).filter(Resume.id == req.resume_id).first()
        if not r:
            raise HTTPException(status_code=404, detail="Resume not found.")
        matches = [compute_job_resume_match(db, job, r)]
        db.commit()
    else:
        matches = recommend_best_resume(db, job)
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
