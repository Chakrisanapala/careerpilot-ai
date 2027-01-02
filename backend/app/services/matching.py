from __future__ import annotations

import re
from datetime import timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.ml.embeddings import compute_text_similarity
from app.models.entities import (
    FraudAssessment,
    Job,
    Resume,
    User,
    UserJobMatch,
    UserProfile,
    utcnow,
)
from app.services.auth_service import get_active_resume_for_user, get_or_create_user_profile
from app.utils import detect_experience_level, extract_skills, safe_json_dumps, safe_json_loads

DEFAULT_MATCH_WEIGHTS: dict[str, float] = {
    "technical_skills": 0.35,
    "role_domain": 0.20,
    "experience": 0.15,
    "education": 0.10,
    "location_mode": 0.10,
    "salary_prefs": 0.05,
    "freshness": 0.05,
}

DEGREE_KEYWORDS = [
    "b.tech", "btech", "b.e", "b.sc", "bca", "mca", "m.tech", "mtech",
    "m.sc", "mba", "bba", "b.com", "bachelor", "master", "phd", "diploma",
]


def _normalize_weights(custom: Optional[dict[str, Any]]) -> dict[str, float]:
    merged = {}
    for k, base in DEFAULT_MATCH_WEIGHTS.items():
        try:
            v = float((custom or {}).get(k, base))
            merged[k] = max(0.0, v)
        except Exception:
            merged[k] = base
    total = sum(merged.values())
    if total <= 0:
        return dict(DEFAULT_MATCH_WEIGHTS)
    return {k: round(v / total, 4) for k, v in merged.items()}


def _score_single_job_for_user(
    *,
    job: Job,
    resume: Resume,
    profile: UserProfile,
    weights: dict[str, float],
    fraud: Optional[FraudAssessment],
) -> dict[str, Any]:
    job_text = f"{job.title}\n{job.domain}\n{job.description_text}"
    job_low = job_text.lower()
    title_low = (job.title or "").lower()

    # 1. Technical skills match (35%)
    resume_skills = {s.lower().strip(): s for s in safe_json_loads(resume.skills_json, []) if s.strip()}
    job_skills_raw = safe_json_loads(job.skills_json, []) or extract_skills(job_text)
    job_skills = {s.lower().strip(): s for s in job_skills_raw if s.strip()}
    matching = [orig for low, orig in job_skills.items() if low in resume_skills]
    missing = [orig for low, orig in job_skills.items() if low not in resume_skills]

    sim_01, engine_name = compute_text_similarity(
        f"{resume.title}\n{' '.join(resume_skills.values())}\n{resume.raw_text[:3000]}",
        job_text[:3500],
    )
    semantic_score = round(sim_01 * 100.0, 1)

    if job_skills:
        skills_score = round(min(100.0, (len(matching) / len(job_skills)) * 100.0), 1)
    else:
        skills_score = round(min(100.0, semantic_score * 0.85), 1)

    # 2. Role & domain relevance (20%)
    pref_roles = [r.lower() for r in safe_json_loads(profile.preferred_roles_json, []) if r.strip()]
    pref_domains = [d.lower() for d in safe_json_loads(profile.preferred_domains_json, []) if d.strip()]
    role_hit = any(tok in title_low or tok in job_low[:500] for r in pref_roles for tok in [r] if len(tok) >= 3)
    domain_hit = any(
        d in (job.domain or "").lower() or d in title_low
        for d in pref_domains
        if len(d) >= 3
    )
    role_domain_base = semantic_score
    if role_hit:
        role_domain_base = min(100.0, role_domain_base + 42.0)
    if domain_hit:
        role_domain_base = min(100.0, role_domain_base + 28.0)
    if (pref_roles or pref_domains) and not role_hit and not domain_hit and len(matching) == 0:
        role_domain_base = min(role_domain_base, 25.0)
    role_domain_score = round(role_domain_base, 1)

    # 3. Experience compatibility (15%)
    concerns: list[str] = []
    job_exp_level, is_senior = detect_experience_level(job.title, job.description_text, job.job_type)
    cand_level = (profile.experience_level or "student_fresher").lower()
    if cand_level in ("student_fresher", "student", "fresher"):
        if job_exp_level == "internship" or job.job_type == "internship":
            experience_score = 100.0
        elif job_exp_level == "fresher" or job.job_type == "fresher":
            experience_score = 95.0
        elif is_senior or job_exp_level == "senior":
            experience_score = 10.0
            concerns.append("Senior/lead role requires substantial prior experience.")
        elif job_exp_level == "mid":
            experience_score = 45.0
            concerns.append("Role appears to prefer 2–3 years of experience.")
        else:
            experience_score = 65.0
    else:
        experience_score = 85.0 if not job.job_type == "internship" else 40.0

    # 4. Education & eligibility (10%)
    edu_text = " ".join(safe_json_loads(resume.education_json, [])).lower() + " " + (profile.education or "").lower()
    req_degrees = [kw for kw in DEGREE_KEYWORDS if kw in job_low]
    if req_degrees:
        if any(kw in edu_text or kw in resume.raw_text.lower() for kw in req_degrees):
            education_score = 95.0
        else:
            education_score = 45.0
            concerns.append(f"Mentions degree ({', '.join(req_degrees[:2])}) not confirmed in resume.")
    else:
        education_score = 80.0

    # 5. Location & work mode (10%)
    pref_locs = [l.lower() for l in safe_json_loads(profile.preferred_locations_json, ["India"]) if l.strip()]
    pref_modes = [m.lower() for m in safe_json_loads(profile.preferred_work_modes_json, ["remote", "hybrid", "onsite"]) if m.strip()]
    prefers_india = any("india" in l or l in ("bengaluru", "bangalore", "hyderabad", "pune", "mumbai", "chennai", "delhi", "noida", "gurgaon", "gurugram", "kolkata", "kochi", "visakhapatnam") for l in pref_locs)

    loc_low = (job.location or "").lower()
    loc_exact = any(l in loc_low for l in pref_locs if l != "india")
    if loc_exact:
        loc_score = 100.0
    elif prefers_india and job.location_scope in ("india", "india_remote"):
        loc_score = 95.0
    elif job.location_scope == "global_remote" and "remote" in pref_modes:
        loc_score = 82.0
    elif job.location_scope == "other":
        loc_score = 25.0
        concerns.append(f"Location '{job.location}' may be outside your preferred location(s).")
    else:
        loc_score = 65.0

    if pref_modes and job.work_mode != "unknown" and job.work_mode not in pref_modes:
        loc_score = max(10.0, loc_score - 35.0)
        concerns.append(f"Work mode '{job.work_mode}' differs from your preference.")
    location_mode_score = round(loc_score, 1)

    # 6. Salary & job-type preferences (5%)
    pref_types = [t.lower() for t in safe_json_loads(profile.preferred_job_types_json, []) if t.strip()]
    sal_score = 75.0
    if pref_types and job.job_type not in pref_types and job.job_type != "unknown":
        sal_score -= 30.0
    if profile.exclude_unpaid and job.is_paid is False:
        sal_score = 10.0
        concerns.append("Unpaid role conflicts with your paid-only preference.")
    elif job.is_paid is True:
        sal_score = min(100.0, sal_score + 15.0)
    salary_pref_score = round(max(0.0, min(100.0, sal_score)), 1)

    # 7. Job freshness (5%)
    if not job.is_active:
        freshness_score = 0.0
    elif job.posted_at:
        posted = job.posted_at if job.posted_at.tzinfo else job.posted_at.replace(tzinfo=timezone.utc)
        age_days = max(0, (utcnow() - posted).days)
        if age_days <= 1:
            freshness_score = 100.0
        elif age_days <= 3:
            freshness_score = 92.0
        elif age_days <= 7:
            freshness_score = 80.0
        elif age_days <= 15:
            freshness_score = 65.0
        elif age_days <= 30:
            freshness_score = 50.0
        else:
            freshness_score = 20.0
    else:
        freshness_score = 45.0

    overall = round(
        max(
            0.0,
            min(
                100.0,
                skills_score * weights["technical_skills"]
                + role_domain_score * weights["role_domain"]
                + experience_score * weights["experience"]
                + education_score * weights["education"]
                + location_mode_score * weights["location_mode"]
                + salary_pref_score * weights["salary_prefs"]
                + freshness_score * weights["freshness"],
            ),
        ),
        1,
    )

    # Relevance gate (separates authenticity from candidate fit & honors user exclusions)
    excluded_by_pref = False
    if profile.exclude_senior and cand_level in ("student_fresher", "student", "fresher") and is_senior:
        excluded_by_pref = True
    if profile.exclude_unpaid and job.is_paid is False:
        excluded_by_pref = True
    if profile.exclude_suspicious and fraud and fraud.classification in ("suspicious", "high_risk"):
        excluded_by_pref = True
    if profile.exclude_registration_fee and re.search(r"registration fee|security deposit|pay to apply", job_low):
        excluded_by_pref = True
    if profile.exclude_paid_training and re.search(r"paid training|training fee|certificate fee|course fee", job_low):
        excluded_by_pref = True

    # Require real skill or role/domain relevance (never show unrelated roles as "Matched Jobs")
    is_relevant = bool(
        not excluded_by_pref
        and job.is_active
        and (
            (len(matching) >= 1 and overall >= 36.0)
            or (role_hit and overall >= 40.0)
            or (domain_hit and overall >= 45.0)
            or (overall >= 58.0)
        )
    )

    if job_skills:
        reason = (
            f"Matches {len(matching)} of {len(job_skills)} listed skill(s)"
            + (f" ({', '.join(matching[:4])})" if matching else "")
            + (f"; missing {', '.join(missing[:3])}." if missing else ".")
        )
    else:
        reason = f"Text similarity {semantic_score:.0f}% ({engine_name}); verify role requirements."
    if role_hit or domain_hit:
        reason += " Aligns with your preferred role/domain."
    if is_senior and cand_level in ("student_fresher", "student", "fresher"):
        reason += " Flagged as senior-level."

    return {
        "overall_score": overall,
        "skills_score": skills_score,
        "role_domain_score": role_domain_score,
        "experience_score": round(experience_score, 1),
        "education_score": round(education_score, 1),
        "location_mode_score": location_mode_score,
        "salary_pref_score": salary_pref_score,
        "freshness_score": round(freshness_score, 1),
        "semantic_score": semantic_score,
        "matching_skills": matching,
        "missing_skills": missing,
        "eligibility_concerns": concerns,
        "explanation": reason,
        "scoring_engine": engine_name,
        "is_relevant": is_relevant,
        "is_recommended": bool(is_relevant and overall >= 52.0),
    }


def recompute_user_matches(
    db: Session,
    user: User,
    *,
    resume: Optional[Resume] = None,
) -> dict[str, Any]:
    """Recompute ALL personalized UserJobMatch rows for one user + active resume.

    Clears stale scores for this user when resume or preferences change.
    Never modifies shared Job rows or another user's matches.
    """
    active_resume = resume or get_active_resume_for_user(db, user)
    if not active_resume:
        db.query(UserJobMatch).filter(UserJobMatch.user_id == user.id).delete()
        db.commit()
        return {"user_id": user.id, "resume_id": None, "evaluated": 0, "relevant": 0}

    profile = get_or_create_user_profile(db, user)
    weights = _normalize_weights(safe_json_loads(profile.match_weights_json, {}))

    jobs = db.query(Job).filter(Job.is_test_fixture.is_(False), Job.is_active.is_(True)).all()
    fa_map = {
        fa.job_id: fa
        for fa in db.query(FraudAssessment)
        .filter(FraudAssessment.is_latest.is_(True))
        .all()
    }

    # Drop outdated matches for this user + resume before writing fresh results
    db.query(UserJobMatch).filter(
        UserJobMatch.user_id == user.id,
        UserJobMatch.resume_id == active_resume.id,
    ).delete()

    now = utcnow()
    relevant_count = 0
    rows_to_add: list[UserJobMatch] = []
    for job in jobs:
        scored = _score_single_job_for_user(
            job=job,
            resume=active_resume,
            profile=profile,
            weights=weights,
            fraud=fa_map.get(job.id),
        )
        if scored["is_relevant"]:
            relevant_count += 1
        rows_to_add.append(
            UserJobMatch(
                user_id=user.id,
                job_id=job.id,
                resume_id=active_resume.id,
                overall_score=scored["overall_score"],
                skills_score=scored["skills_score"],
                role_domain_score=scored["role_domain_score"],
                experience_score=scored["experience_score"],
                education_score=scored["education_score"],
                location_mode_score=scored["location_mode_score"],
                salary_pref_score=scored["salary_pref_score"],
                freshness_score=scored["freshness_score"],
                semantic_score=scored["semantic_score"],
                matching_skills_json=safe_json_dumps(scored["matching_skills"]),
                missing_skills_json=safe_json_dumps(scored["missing_skills"]),
                eligibility_concerns_json=safe_json_dumps(scored["eligibility_concerns"]),
                explanation=scored["explanation"],
                scoring_engine=scored["scoring_engine"],
                is_relevant=scored["is_relevant"],
                is_recommended=scored["is_recommended"],
                computed_at=now,
            )
        )

    db.bulk_save_objects(rows_to_add)
    db.commit()
    return {
        "user_id": user.id,
        "resume_id": active_resume.id,
        "evaluated": len(jobs),
        "relevant": relevant_count,
        "weights": weights,
    }


def backfill_job_seniority_flags(db: Session) -> int:
    jobs = db.query(Job).all()
    updated = 0
    for j in jobs:
        lvl, is_sr = detect_experience_level(j.title, j.description_text, j.job_type)
        if j.experience_level != lvl or bool(j.is_senior_role) != is_sr:
            j.experience_level = lvl
            j.is_senior_role = is_sr
            updated += 1
    if updated:
        db.commit()
    return updated
