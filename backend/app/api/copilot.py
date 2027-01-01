from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Job
from app.services.copilot_service import (
    add_saved_search,
    answer_career_assistant,
    build_daily_career_brief,
    build_opportunity_passport,
    build_proof_of_fit,
    check_email_quality,
    compare_jobs,
    delete_saved_search,
    evaluate_application_readiness,
    get_hidden_job_ids,
    get_saved_job_ids,
    get_saved_searches,
    get_user_profile,
    parse_natural_language_search,
    save_user_profile,
    simulate_what_if,
    toggle_hidden_job,
    toggle_saved_job,
)

router = APIRouter(prefix="/copilot", tags=["copilot"])


class NLSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=400)


class SavedSearchRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    filters: dict[str, Any] = Field(default_factory=dict)


class CompareRequest(BaseModel):
    job_ids: list[int] = Field(min_length=1, max_length=4)
    priorities: dict[str, float] = Field(default_factory=dict)


class WhatIfRequest(BaseModel):
    added_skills: list[str] = Field(default_factory=list)
    allow_onsite_locations: list[str] = Field(default_factory=list)
    include_unpaid: bool = False
    resume_id: Optional[int] = None


class EmailQualityRequest(BaseModel):
    subject: str = ""
    body: str = ""
    company: str = ""
    job_title: str = ""
    has_attachment: bool = False
    recipient_email: str = ""


class AssistantRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=800)


class ProfileUpdateRequest(BaseModel):
    profile: dict[str, Any]


@router.post("/nl-search")
def nl_search(req: NLSearchRequest) -> dict[str, Any]:
    return parse_natural_language_search(req.query)


@router.get("/brief")
def career_brief(db: Session = Depends(get_db)) -> dict[str, Any]:
    return build_daily_career_brief(db)


@router.get("/passport/{job_id}")
def opportunity_passport(job_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return build_opportunity_passport(db, job)


@router.get("/proof-of-fit/{job_id}")
def proof_of_fit(job_id: int, resume_id: Optional[int] = Query(default=None), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return build_proof_of_fit(db, job, resume_id=resume_id)


@router.get("/readiness/{job_id}")
def readiness(
    job_id: int,
    resume_id: Optional[int] = Query(default=None),
    recipient_email: Optional[str] = Query(default=None),
    subject: Optional[str] = Query(default=None),
    body: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return evaluate_application_readiness(
        db, job, resume_id=resume_id, recipient_email=recipient_email, subject=subject, body=body
    )


@router.post("/compare")
def compare(req: CompareRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return compare_jobs(db, req.job_ids, priorities=req.priorities)


@router.post("/what-if")
def what_if(req: WhatIfRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return simulate_what_if(
        db,
        added_skills=req.added_skills,
        allow_onsite_locations=req.allow_onsite_locations,
        include_unpaid=req.include_unpaid,
        resume_id=req.resume_id,
    )


@router.post("/email-quality")
def email_quality(req: EmailQualityRequest) -> dict[str, Any]:
    return check_email_quality(
        subject=req.subject,
        body=req.body,
        company=req.company,
        job_title=req.job_title,
        has_attachment=req.has_attachment,
        recipient_email=req.recipient_email,
    )


@router.post("/assistant")
def assistant(req: AssistantRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return answer_career_assistant(db, req.prompt)


@router.get("/profile")
def get_profile(db: Session = Depends(get_db)) -> dict[str, Any]:
    return get_user_profile(db)


@router.put("/profile")
def update_profile(req: ProfileUpdateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return save_user_profile(db, req.profile)


@router.get("/saved-searches")
def list_saved_searches(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return get_saved_searches(db)


@router.post("/saved-searches")
def create_saved_search(req: SavedSearchRequest, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return add_saved_search(db, req.name, req.filters)


@router.delete("/saved-searches/{search_id}")
def remove_saved_search(search_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return delete_saved_search(db, search_id)


@router.get("/saved-jobs")
def list_saved_jobs(db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"ids": get_saved_job_ids(db)}


@router.post("/saved-jobs/{job_id}")
def set_saved_job(job_id: int, save: bool = Query(default=True), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"ids": toggle_saved_job(db, job_id, save=save)}


@router.get("/hidden-jobs")
def list_hidden_jobs(db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"ids": get_hidden_job_ids(db)}


@router.post("/hidden-jobs/{job_id}")
def set_hidden_job(job_id: int, hide: bool = Query(default=True), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"ids": toggle_hidden_job(db, job_id, hide=hide)}
