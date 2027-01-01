from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.entities import Job, Resume
from app.utils import safe_json_loads


def compute_skill_gap_intelligence(
    db: Session,
    *,
    resume_id: Optional[int] = None,
    domain: str = "",
) -> dict[str, Any]:
    """Analyze real discovered vacancies to rank recurring missing skills and learning priorities."""
    job_q = db.query(Job).filter(Job.is_test_fixture.is_(False), Job.is_active.is_(True))
    if domain.strip():
        job_q = job_q.filter(Job.domain.ilike(f"%{domain.strip()}%"))
    jobs = job_q.all()

    resume: Optional[Resume] = None
    if resume_id:
        resume = db.query(Resume).filter(Resume.id == resume_id).first()
    else:
        resume = db.query(Resume).filter(Resume.is_test_fixture.is_(False)).order_by(Resume.is_default.desc(), Resume.created_at.desc()).first()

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
        "missing_skill_priorities": missing_skills[:15],
        "note": (
            "Computed strictly from live discovered vacancies in the local database."
            if total_jobs > 0
            else "No active vacancies discovered yet. Run Discover Jobs to compute real market skill demand."
        ),
    }
