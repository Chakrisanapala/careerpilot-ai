from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.entities import Job, Resume, User, UserJobMatch
from app.services.auth_service import get_active_resume_for_user, get_or_create_user_profile
from app.utils import safe_json_loads


def compute_skill_gap_intelligence(
    db: Session,
    *,
    resume_id: Optional[int] = None,
    domain: str = "",
    user: Optional[User] = None,
) -> dict[str, Any]:
    """Analyze discovered vacancies relevant to the authenticated user's active resume & domains."""
    resume: Optional[Resume] = None
    preferred_domains: list[str] = []
    if user:
        prof = get_or_create_user_profile(db, user)
        preferred_domains = [d.lower() for d in safe_json_loads(prof.preferred_domains_json, []) if d.strip()]
        if resume_id:
            resume = db.query(Resume).filter(Resume.id == resume_id, Resume.owner_user_id == user.id).first()
        else:
            resume = get_active_resume_for_user(db, user)
        # New account with no resume: zero personalized skill gap results!
        if not resume:
            return {
                "jobs_analyzed": 0,
                "resume_id": None,
                "resume_title": None,
                "candidate_skills_count": 0,
                "coverage_pct_of_top_demand": 0.0,
                "top_market_skills": [],
                "missing_skill_priorities": [],
                "note": "Upload a resume to analyze personalized skill gaps against relevant openings.",
            }
    else:
        if resume_id:
            resume = db.query(Resume).filter(Resume.id == resume_id).first()
        else:
            resume = db.query(Resume).filter(Resume.is_test_fixture.is_(False)).order_by(Resume.is_default.desc(), Resume.created_at.desc()).first()

    # Prefer user-relevant matched jobs when personalized matches exist
    jobs: list[Job] = []
    if user and resume:
        rel_ids = [
            m.job_id
            for m in db.query(UserJobMatch.job_id)
            .filter(UserJobMatch.user_id == user.id, UserJobMatch.resume_id == resume.id, UserJobMatch.is_relevant.is_(True))
            .all()
        ]
        if rel_ids:
            q = db.query(Job).filter(Job.id.in_(rel_ids), Job.is_active.is_(True))
            if domain.strip():
                q = q.filter(Job.domain.ilike(f"%{domain.strip()}%"))
            jobs = q.all()

    if not jobs:
        job_q = db.query(Job).filter(Job.is_test_fixture.is_(False), Job.is_active.is_(True))
        if domain.strip():
            job_q = job_q.filter(Job.domain.ilike(f"%{domain.strip()}%"))
        elif preferred_domains:
            from sqlalchemy import or_
            conds = [Job.domain.ilike(f"%{d}%") for d in preferred_domains] + [Job.title.ilike(f"%{d}%") for d in preferred_domains]
            scoped = job_q.filter(or_(*conds)).all()
            jobs = scoped
        if not jobs and not (user and preferred_domains):
            jobs = job_q.all()

    candidate_skills = {s.lower() for s in safe_json_loads(resume.skills_json, [])} if resume else set()
    demand = Counter()
    for j in jobs:
        for sk in set(s.lower().strip() for s in safe_json_loads(j.skills_json, []) if s.strip()):
            demand[sk] += 1

    total_jobs = len(jobs)
    top_skills: list[dict[str, Any]] = []
    missing_skills: list[dict[str, Any]] = []
    covered_count = 0

    for sk, count in demand.most_common(30):
        pct = round((count / max(total_jobs, 1)) * 100.0, 1)
        has_skill = sk in candidate_skills
        if has_skill:
            covered_count += 1
        item = {"skill": sk, "job_count": count, "demand_pct": pct, "candidate_has": has_skill}
        top_skills.append(item)
        if not has_skill:
            priority = "high" if pct >= 30 or count >= 5 else ("medium" if pct >= 15 or count >= 2 else "low")
            missing_skills.append({**item, "priority": priority})

    return {
        "jobs_analyzed": total_jobs,
        "resume_id": resume.id if resume else None,
        "resume_title": resume.title if resume else None,
        "candidate_skills_count": len(candidate_skills),
        "coverage_pct_of_top_demand": round((covered_count / max(len(top_skills), 1)) * 100.0, 1) if top_skills else 0.0,
        "top_market_skills": top_skills,
        "missing_skill_priorities": missing_skills[:12],
        "note": (
            f"Computed strictly from {total_jobs} opportunity(ies) matching your profile and active resume."
            if total_jobs > 0
            else "No matching active opportunities found for your current domains/resume yet."
        ),
    }
