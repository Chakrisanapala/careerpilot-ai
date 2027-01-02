from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.integrations.base import DiscoveredJobPayload
from app.models.entities import (
    Application,
    CompanyProfile,
    DiscoveryRun,
    EmailVerification,
    FraudAssessment,
    Job,
    JobResumeMatch,
    JobSourceEvidence,
    RecruitmentContact,
    User,
    UserJobMatch,
    UserSavedJob,
    utcnow,
)
from app.models.schemas import JobDiscoverRequest, ManualJobCreate
from app.services.auth_service import get_active_resume_for_user, get_current_user
from app.services.care_ranking import evaluate_care_score
from app.services.company_dna import normalize_company_key, refresh_company_profile, serialize_company_profile
from app.services.discovery_progress import get_run_state, register_run, request_cancel
from app.services.email_verification import extract_and_verify_job_contacts
from app.services.fraud_detection import check_website_reachable, evaluate_job_fraud
from app.services.ghost_detector import evaluate_ghost_job
from app.services.job_discovery import check_job_availability, get_all_connectors, run_discovery, upsert_discovered_job
from app.utils import extract_skills, safe_json_dumps, safe_json_loads

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _serialize_jobs_batched(db: Session, jobs: list[Job], *, user: Optional[User] = None) -> list[dict[str, Any]]:
    """Eliminates N+1 queries and overlays strictly user-scoped matches, saved state, and application status."""
    if not jobs:
        return []
    ids = [j.id for j in jobs]

    fa_map = {
        fa.job_id: fa
        for fa in db.query(FraudAssessment)
        .filter(FraudAssessment.job_id.in_(ids), FraudAssessment.is_latest.is_(True))
        .all()
    }

    contacts = db.query(RecruitmentContact).filter(RecruitmentContact.job_id.in_(ids)).all()
    contact_ids = [c.id for c in contacts]
    ver_map: dict[int, EmailVerification] = {}
    if contact_ids:
        for v in (
            db.query(EmailVerification)
            .filter(EmailVerification.contact_id.in_(contact_ids), EmailVerification.is_latest.is_(True))
            .all()
        ):
            ver_map[v.contact_id] = v

    contacts_by_job: dict[int, list[RecruitmentContact]] = {}
    for c in contacts:
        contacts_by_job.setdefault(c.job_id, []).append(c)

    # Strictly user-scoped match scores, saved IDs, and application statuses
    user_match_map: dict[int, UserJobMatch] = {}
    saved_set: set[int] = set()
    best_match_map: dict[int, float] = {}
    app_status_map: dict[int, str] = {}

    if user:
        active_res = get_active_resume_for_user(db, user)
        if active_res:
            for ujm in (
                db.query(UserJobMatch)
                .filter(
                    UserJobMatch.user_id == user.id,
                    UserJobMatch.resume_id == active_res.id,
                    UserJobMatch.job_id.in_(ids),
                )
                .all()
            ):
                user_match_map[ujm.job_id] = ujm
                best_match_map[ujm.job_id] = ujm.overall_score
        saved_set = {
            r.job_id
            for r in db.query(UserSavedJob.job_id)
            .filter(UserSavedJob.user_id == user.id, UserSavedJob.job_id.in_(ids))
            .all()
        }
        for a in (
            db.query(Application)
            .filter(Application.owner_user_id == user.id, Application.job_id.in_(ids))
            .order_by(Application.updated_at.desc())
            .all()
        ):
            app_status_map.setdefault(a.job_id, a.status)
    else:
        for m in (
            db.query(JobResumeMatch)
            .filter(JobResumeMatch.job_id.in_(ids))
            .order_by(JobResumeMatch.overall_score.desc())
            .all()
        ):
            best_match_map.setdefault(m.job_id, m.overall_score)
        for a in (
            db.query(Application)
            .filter(Application.job_id.in_(ids))
            .order_by(Application.updated_at.desc())
            .all()
        ):
            app_status_map.setdefault(a.job_id, a.status)

    src_count_map = dict(
        db.query(JobSourceEvidence.job_id, func.count(JobSourceEvidence.id))
        .filter(JobSourceEvidence.job_id.in_(ids))
        .group_by(JobSourceEvidence.job_id)
        .all()
    )

    items: list[dict[str, Any]] = []
    for job in jobs:
        fa = fa_map.get(job.id)
        ujm = user_match_map.get(job.id)
        verified_emails = 0
        best_email: Optional[str] = None
        for c in contacts_by_job.get(job.id, []):
            ver = ver_map.get(c.id)
            if ver and ver.verification_status == "verified_domain":
                verified_emails += 1
                best_email = c.email
            elif best_email is None and ver and ver.verification_status != "invalid":
                best_email = c.email

        items.append({
            "id": job.id,
            "source_name": job.source_name,
            "source_url": job.source_url,
            "apply_url": job.apply_url,
            "company_website": job.company_website,
            "title": job.title,
            "company": job.company,
            "domain": job.domain,
            "job_type": job.job_type,
            "work_mode": job.work_mode,
            "location": job.location,
            "location_scope": job.location_scope,
            "experience_level": job.experience_level,
            "is_senior_role": bool(job.is_senior_role),
            "is_paid": job.is_paid,
            "salary_text": job.salary_text,
            "skills": safe_json_loads(job.skills_json, []),
            "posted_at": job.posted_at.isoformat() if job.posted_at else None,
            "discovered_at": job.discovered_at.isoformat(),
            "is_active": job.is_active,
            "availability_status": job.availability_status,
            "repost_count": job.repost_count or 0,
            "ghost_score": job.ghost_score,
            "ghost_classification": job.ghost_classification,
            "care_score": job.care_score,
            "care_tier": job.care_tier,
            "care_recommendation": job.care_recommendation,
            "trust_score": fa.trust_score if fa else None,
            "classification": fa.classification if fa else "unverified",
            "insufficient_evidence": fa.insufficient_evidence if fa else True,
            "verified_email_count": verified_emails,
            "best_email": best_email,
            "best_match_score": best_match_map.get(job.id),
            "match_score": ujm.overall_score if ujm else best_match_map.get(job.id),
            "matching_skills": safe_json_loads(ujm.matching_skills_json, []) if ujm else [],
            "missing_skills": safe_json_loads(ujm.missing_skills_json, []) if ujm else [],
            "eligibility_concerns": safe_json_loads(ujm.eligibility_concerns_json, []) if ujm else [],
            "match_explanation": ujm.explanation if ujm else None,
            "is_relevant": bool(ujm.is_relevant) if ujm else False,
            "is_saved": job.id in saved_set,
            "application_status": app_status_map.get(job.id),
            "cross_source_count": max(int(src_count_map.get(job.id, 1)), 1),
            "prompt_injection_flagged": job.prompt_injection_flagged,
        })
    return items


@router.get("")
def list_jobs(
    q: str = Query(default=""),
    domain: str = Query(default=""),
    job_type: str = Query(default="all"),
    work_mode: str = Query(default="all"),
    location: str = Query(default=""),
    location_scope: str = Query(default="all"),
    paid: str = Query(default="all"),
    classification: str = Query(default="all"),
    posted_within_days: Optional[int] = Query(default=None),
    include_unknown_dates: bool = Query(default=True),
    source: str = Query(default="all"),
    active_only: bool = Query(default=False),
    exclude_senior: bool = Query(default=False),
    matched_only: bool = Query(default=False),
    sort_by: str = Query(default="match_score"),
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    active_res = get_active_resume_for_user(db, current_user)
    query = db.query(Job).filter(Job.is_test_fixture.is_(False))
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Job.title.ilike(like),
                Job.company.ilike(like),
                Job.location.ilike(like),
                Job.skills_json.ilike(like),
                Job.description_text.ilike(like),
            )
        )
    if domain.strip() and domain != "all":
        query = query.filter(Job.domain.ilike(f"%{domain.strip()}%"))
    if job_type != "all":
        query = query.filter(Job.job_type == job_type)
    if work_mode != "all":
        query = query.filter(Job.work_mode == work_mode)
    if location.strip():
        query = query.filter(Job.location.ilike(f"%{location.strip()}%"))
    if location_scope != "all":
        query = query.filter(Job.location_scope == location_scope)
    if paid == "paid":
        query = query.filter(Job.is_paid.is_(True))
    elif paid == "unpaid":
        query = query.filter(Job.is_paid.is_(False))
    if source != "all":
        query = query.filter(Job.source_name == source)
    if active_only:
        query = query.filter(Job.is_active.is_(True))
    if exclude_senior:
        query = query.filter(Job.is_senior_role.is_(False))
    if posted_within_days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=int(posted_within_days))
        if include_unknown_dates:
            query = query.filter(or_(Job.posted_at >= cutoff, Job.posted_at.is_(None)))
        else:
            query = query.filter(Job.posted_at >= cutoff)

    joined_fa = False
    if classification != "all":
        allowed_classes = [c.strip() for c in classification.split(",") if c.strip()]
        query = query.join(
            FraudAssessment,
            (FraudAssessment.job_id == Job.id) & (FraudAssessment.is_latest.is_(True)),
        ).filter(FraudAssessment.classification.in_(allowed_classes))
        joined_fa = True

    joined_ujm = False
    if (matched_only or sort_by == "match_score") and active_res:
        if matched_only:
            query = query.join(
                UserJobMatch,
                (UserJobMatch.job_id == Job.id)
                & (UserJobMatch.user_id == current_user.id)
                & (UserJobMatch.resume_id == active_res.id),
            ).filter(UserJobMatch.is_relevant.is_(True))
        else:
            query = query.outerjoin(
                UserJobMatch,
                (UserJobMatch.job_id == Job.id)
                & (UserJobMatch.user_id == current_user.id)
                & (UserJobMatch.resume_id == active_res.id),
            )
        joined_ujm = True
    elif matched_only and not active_res:
        return {"total": 0, "limit": limit, "offset": offset, "has_more": False, "items": []}

    total = query.count()
    if sort_by == "match_score" and joined_ujm:
        query = query.order_by(UserJobMatch.is_relevant.desc().nullslast(), UserJobMatch.overall_score.desc().nullslast(), Job.discovered_at.desc())
    elif sort_by == "care_score":
        query = query.order_by(Job.care_score.desc().nullslast(), Job.discovered_at.desc())
    elif sort_by == "freshness":
        query = query.order_by(Job.posted_at.desc().nullslast(), Job.discovered_at.desc())
    elif sort_by == "trust_score":
        if not joined_fa:
            query = query.outerjoin(
                FraudAssessment,
                (FraudAssessment.job_id == Job.id) & (FraudAssessment.is_latest.is_(True)),
            )
        query = query.order_by(FraudAssessment.trust_score.desc().nullslast(), Job.discovered_at.desc())
    else:
        query = query.order_by(Job.discovered_at.desc())

    rows = query.offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": (offset + len(rows)) < total,
        "items": _serialize_jobs_batched(db, rows, user=current_user),
    }


@router.get("/discovery-runs")
def list_discovery_runs(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    runs = (
        db.query(DiscoveryRun)
        .filter(DiscoveryRun.owner_user_id == current_user.id)
        .order_by(DiscoveryRun.started_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "query": r.query,
            "filters": safe_json_loads(r.filters_json, {}),
            "sources_requested": safe_json_loads(r.sources_requested_json, []),
            "source_results": safe_json_loads(r.source_results_json, {}),
            "jobs_found": r.jobs_found,
            "jobs_added": r.jobs_added,
            "duplicates_skipped": r.duplicates_skipped,
            "status": r.status,
            "error_summary": r.error_summary,
            "started_at": r.started_at.isoformat(),
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }
        for r in runs
    ]


@router.post("/discover/start")
async def start_discovery_background(
    req: JobDiscoverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Launch live discovery asynchronously so frontend can display progress & cancel."""
    all_names = list(get_all_connectors().keys())
    selected = [s for s in (req.sources or all_names) if s in all_names] or all_names
    run = DiscoveryRun(
        owner_user_id=current_user.id,
        query=req.query,
        filters_json=safe_json_dumps({
            "location": req.location,
            "domain": req.domain,
            "job_type": req.job_type,
            "work_mode": req.work_mode,
            "paid_filter": req.paid_filter,
            "posted_within_days": req.posted_within_days,
        }),
        sources_requested_json=safe_json_dumps(selected),
        status="running",
        started_at=utcnow(),
    )
    db.add(run)
    db.commit()
    state = register_run(run.id, len(selected))

    async def _worker() -> None:
        bg_db = SessionLocal()
        try:
            await run_discovery(
                bg_db,
                query=req.query,
                location=req.location,
                domain=req.domain,
                job_type=req.job_type,
                work_mode=req.work_mode,
                paid_filter=req.paid_filter,
                posted_within_days=req.posted_within_days,
                sources=selected,
                greenhouse_boards=req.greenhouse_boards or None,
                lever_companies=req.lever_companies or None,
                career_urls=req.career_urls or None,
                max_per_source=req.max_per_source,
                auto_verify=req.auto_verify,
                progress_state=state,
                existing_run_id=run.id,
                owner_user_id=current_user.id,
            )
        except Exception as exc:
            state.status = "error"
            state.error_summary = str(exc)
        finally:
            bg_db.close()

    asyncio.create_task(_worker())
    return state.to_dict()


@router.get("/discovery-runs/{run_id}")
def get_discovery_run_progress(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = db.query(DiscoveryRun).filter(DiscoveryRun.id == run_id, DiscoveryRun.owner_user_id == current_user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Discovery run not found.")
    live = get_run_state(run_id)
    if live:
        return live.to_dict()
    return {
        "run_id": r.id,
        "status": r.status,
        "progress_pct": 100 if r.status != "running" else 0,
        "jobs_found": r.jobs_found,
        "jobs_added": r.jobs_added,
        "duplicates_skipped": r.duplicates_skipped,
        "sources": safe_json_loads(r.source_results_json, {}),
        "error_summary": r.error_summary,
    }


@router.post("/discovery-runs/{run_id}/cancel")
def cancel_discovery_run(
    run_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = db.query(DiscoveryRun).filter(DiscoveryRun.id == run_id, DiscoveryRun.owner_user_id == current_user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Discovery run not found.")
    cancelled = request_cancel(run_id)
    return {"run_id": run_id, "cancel_requested": cancelled}


@router.post("/discover")
async def discover_jobs(
    req: JobDiscoverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return await run_discovery(
        db,
        query=req.query,
        location=req.location,
        domain=req.domain,
        job_type=req.job_type,
        work_mode=req.work_mode,
        paid_filter=req.paid_filter,
        posted_within_days=req.posted_within_days,
        sources=req.sources or None,
        greenhouse_boards=req.greenhouse_boards or None,
        lever_companies=req.lever_companies or None,
        career_urls=req.career_urls or None,
        max_per_source=req.max_per_source,
        auto_verify=req.auto_verify,
        owner_user_id=current_user.id,
    )


@router.post("/manual")
def create_manual_job(
    req: ManualJobCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    payload = DiscoveredJobPayload(
        source_name="manual_import",
        source_url=req.source_url,
        apply_url=req.apply_url or req.source_url,
        company_website=req.company_website,
        title=req.title,
        company=req.company,
        domain=req.domain,
        job_type=req.job_type,
        work_mode=req.work_mode,
        location=req.location,
        is_paid=req.is_paid,
        salary_text=req.salary_text,
        description_text=req.description_text,
        skills=extract_skills(f"{req.title} {req.description_text}"),
        posted_at=req.posted_at,
    )
    job, is_new = upsert_discovered_job(db, payload, auto_verify=True, perform_dns=True)
    db.commit()
    return {"job": _serialize_jobs_batched(db, [job], user=current_user)[0], "is_new": is_new}


@router.get("/{job_id}")
def get_job_detail(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    base = _serialize_jobs_batched(db, [job], user=current_user)[0]
    fa = (
        db.query(FraudAssessment)
        .filter(FraudAssessment.job_id == job.id, FraudAssessment.is_latest.is_(True))
        .first()
    )
    contacts = db.query(RecruitmentContact).filter(RecruitmentContact.job_id == job.id).all()
    contact_items = []
    for c in contacts:
        ver = (
            db.query(EmailVerification)
            .filter(EmailVerification.contact_id == c.id, EmailVerification.is_latest.is_(True))
            .first()
        )
        contact_items.append({
            "id": c.id,
            "job_id": c.job_id,
            "email": c.email,
            "domain": c.domain,
            "source_type": c.source_type,
            "source_url": c.source_url,
            "published_evidence": c.published_evidence,
            "is_generic_role_inbox": c.is_generic_role_inbox,
            "bounce_count": c.bounce_count,
            "last_delivery_status": c.last_delivery_status,
            "discovered_at": c.discovered_at.isoformat(),
            "verification": (
                {
                    "id": ver.id,
                    "syntax_valid": ver.syntax_valid,
                    "dns_resolves": ver.dns_resolves,
                    "mx_valid": ver.mx_valid,
                    "mx_records": safe_json_loads(ver.mx_records_json, []),
                    "is_disposable": ver.is_disposable,
                    "is_free_email": ver.is_free_email,
                    "company_domain_match": ver.company_domain_match,
                    "company_domain_score": ver.company_domain_score,
                    "duplicate_across_companies_count": ver.duplicate_across_companies_count,
                    "verification_status": ver.verification_status,
                    "mailbox_caveat": ver.mailbox_caveat,
                    "notes": safe_json_loads(ver.notes_json, []),
                    "checked_at": ver.checked_at.isoformat(),
                }
                if ver
                else None
            ),
        })
    matches = (
        db.query(UserJobMatch)
        .filter(UserJobMatch.job_id == job.id, UserJobMatch.user_id == current_user.id)
        .order_by(UserJobMatch.overall_score.desc())
        .all()
    )
    sources = db.query(JobSourceEvidence).filter(JobSourceEvidence.job_id == job.id).all()
    apps = (
        db.query(Application)
        .filter(Application.job_id == job.id, Application.owner_user_id == current_user.id)
        .order_by(Application.updated_at.desc())
        .all()
    )
    comp_prof = db.query(CompanyProfile).filter(CompanyProfile.company_key == normalize_company_key(job.company)).first()

    return {
        **base,
        "description_text": job.description_text,
        "education_req": job.education_req,
        "experience_req": job.experience_req,
        "last_checked_at": job.last_checked_at.isoformat() if job.last_checked_at else None,
        "availability_http_status": job.availability_http_status,
        "ghost_evidence": safe_json_loads(job.ghost_evidence_json, []),
        "care_breakdown": safe_json_loads(job.care_breakdown_json, {}),
        "company_dna": serialize_company_profile(comp_prof) if comp_prof else None,
        "sources": [
            {"id": s.id, "source_name": s.source_name, "source_url": s.source_url, "discovered_at": s.discovered_at.isoformat()}
            for s in sources
        ],
        "fraud_assessment": (
            {
                "id": fa.id,
                "job_id": fa.job_id,
                "trust_score": fa.trust_score,
                "classification": fa.classification,
                "insufficient_evidence": fa.insufficient_evidence,
                "rule_score": fa.rule_score,
                "ml_fraud_probability": fa.ml_fraud_probability,
                "ml_model_name": fa.ml_model_name,
                "transformer_score": fa.transformer_score,
                "transformer_model_name": fa.transformer_model_name,
                "website_status": fa.website_status,
                "domain_match_score": fa.domain_match_score,
                "cross_source_count": fa.cross_source_count,
                "evidence": safe_json_loads(fa.evidence_json, []),
                "signals": safe_json_loads(fa.signals_json, {}),
                "summary": fa.summary,
                "evaluated_at": fa.evaluated_at.isoformat(),
            }
            if fa
            else None
        ),
        "contacts": contact_items,
        "matches": [
            {
                "id": m.id,
                "resume_id": m.resume_id,
                "overall_score": m.overall_score,
                "skills_score": m.skills_score,
                "role_domain_score": m.role_domain_score,
                "experience_score": m.experience_score,
                "education_score": m.education_score,
                "location_mode_score": m.location_mode_score,
                "salary_pref_score": m.salary_pref_score,
                "freshness_score": m.freshness_score,
                "semantic_score": m.semantic_score,
                "scoring_engine": m.scoring_engine,
                "matching_skills": safe_json_loads(m.matching_skills_json, []),
                "missing_skills": safe_json_loads(m.missing_skills_json, []),
                "eligibility_concerns": safe_json_loads(m.eligibility_concerns_json, []),
                "explanation": m.explanation,
                "is_recommended": m.is_recommended,
            }
            for m in matches
        ],
        "applications": [
            {
                "id": a.id,
                "status": a.status,
                "recipient_email": a.recipient_email,
                "application_channel": a.application_channel,
                "gmail_message_id": a.gmail_message_id,
                "updated_at": a.updated_at.isoformat(),
            }
            for a in apps
        ],
    }


@router.post("/{job_id}/check-availability")
async def recheck_job(job_id: int, _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return await check_job_availability(db, job)


@router.post("/{job_id}/verify")
async def verify_job_now(job_id: int, _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    extract_and_verify_job_contacts(db, job, perform_dns=True)
    website_status = await check_website_reachable(job.company_website)
    fa = evaluate_job_fraud(db, job, website_status=website_status)
    ghost = evaluate_ghost_job(db, job)
    refresh_company_profile(db, job.company)
    care = evaluate_care_score(db, job)
    db.commit()
    return {
        "job_id": job.id,
        "trust_score": fa.trust_score,
        "classification": fa.classification,
        "insufficient_evidence": fa.insufficient_evidence,
        "website_status": website_status,
        "ghost_score": ghost["ghost_score"],
        "ghost_classification": ghost["ghost_classification"],
        "care_score": care.total_score,
        "care_tier": care.tier,
        "summary": fa.summary,
        "evidence": safe_json_loads(fa.evidence_json, []),
    }


@router.delete("/{job_id}")
def delete_job(job_id: int, _current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if db.query(Application).filter(Application.job_id == job.id).first():
        raise HTTPException(status_code=409, detail="Cannot delete a job that has tracked applications.")
    db.delete(job)
    db.commit()
    return {"deleted": job_id}
