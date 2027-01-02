from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.entities import (
    AIConversationMessage,
    Application,
    AppSetting,
    CompanyProfile,
    DiscoveryRun,
    EmailDraft,
    EmailVerification,
    FraudAssessment,
    GmailAccount,
    InboxMessage,
    Job,
    JobResumeMatch,
    JobSourceEvidence,
    RecruitmentContact,
    Resume,
    User,
    UserHiddenJob,
    UserJobMatch,
    UserProfile,
    UserSavedJob,
    UserSavedSearch,
    utcnow,
)
from app.services.auth_service import get_active_resume_for_user, get_or_create_user_profile, serialize_profile
from app.services.company_dna import normalize_company_key, serialize_company_profile
from app.utils import COMMON_SKILLS, DOMAIN_KEYWORDS, INDIA_LOCATION_KEYWORDS, extract_skills, safe_json_dumps, safe_json_loads

GENERIC_PHRASES = (
    "i am writing to express my keen interest",
    "please find attached my resume for your perusal",
    "to whom it may concern",
    "i am a hardworking and dedicated",
    "hit the ground running",
    "synergy",
)


def parse_natural_language_search(query: str) -> dict[str, Any]:
    """Deterministic parser converting natural-language job queries into editable filter fields."""
    raw = (query or "").strip()
    low = raw.lower()
    notes: list[str] = []

    job_type = "all"
    if any(w in low for w in ("intern", "internship", "internships")):
        job_type = "internship"
    elif any(w in low for w in ("fresher", "entry level", "entry-level", "graduate", "new grad")):
        job_type = "fresher"
    elif "part-time" in low or "part time" in low:
        job_type = "contract"
    elif "full-time" in low or "full time" in low:
        job_type = "full_time"

    work_mode = "all"
    if any(w in low for w in ("remote", "work from home", "wfh")):
        work_mode = "remote"
    elif "hybrid" in low:
        work_mode = "hybrid"
    elif any(w in low for w in ("onsite", "on-site", "in-office", "office")):
        work_mode = "onsite"

    paid = "all"
    if "unpaid" in low:
        paid = "unpaid"
    elif any(w in low for w in ("paid", "stipend", "salary")):
        paid = "paid"

    posted_within_days: Optional[int] = None
    m_hrs = re.search(r"(\d+)\s*(?:hour|hr)s?", low)
    m_days = re.search(r"(\d+)\s*days?", low)
    if m_hrs:
        hrs = int(m_hrs.group(1))
        posted_within_days = 1 if hrs <= 24 else (3 if hrs <= 72 else 7)
        notes.append(f"Mapped '{hrs} hours' to posted within {posted_within_days} day(s).")
    elif m_days:
        d = int(m_days.group(1))
        posted_within_days = 1 if d <= 1 else (3 if d <= 3 else (7 if d <= 7 else (15 if d <= 15 else 30)))
    elif "today" in low or "24h" in low:
        posted_within_days = 1
    elif "week" in low:
        posted_within_days = 7
    elif "month" in low:
        posted_within_days = 30

    location = ""
    for city in INDIA_LOCATION_KEYWORDS:
        if city in ("ist", "apac"):
            continue
        if re.search(r"\b" + re.escape(city) + r"\b", low):
            location = city.title()
            break

    domain = ""
    for dom_name, kws in DOMAIN_KEYWORDS.items():
        if dom_name.lower() in low or any(kw.strip() in low for kw in kws if len(kw.strip()) >= 4):
            domain = dom_name
            break

    skills = [sk for sk in COMMON_SKILLS if re.search(r"(?<![a-z0-9])" + re.escape(sk) + r"(?![a-z0-9])", low)]
    year_note = None
    if any(w in low for w in ("third-year", "third year", "3rd year", "2027", "2028", "pre-final", "student")):
        year_note = "Student/pre-final year filter noted — verify graduation year eligibility in Opportunity Passport."

    min_stipend = None
    m_stip = re.search(r"(?:above|min|minimum|at least|>=?)\s*(?:₹|rs\.?|inr)?\s*(\d{4,6})", low)
    if m_stip:
        min_stipend = int(m_stip.group(1))

    keyword_clean = " ".join(skills) if skills else (domain if domain else raw[:80])
    return {
        "original_query": raw,
        "parsed_filters": {
            "q": keyword_clean,
            "domain": domain,
            "job_type": job_type,
            "work_mode": work_mode,
            "paid": paid,
            "location": location,
            "posted_within_days": posted_within_days or 30,
            "min_stipend": min_stipend,
            "skills": skills,
        },
        "notes": notes + ([year_note] if year_note else []),
    }


def _get_json_setting(db: Session, key: str, default: Any) -> Any:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    return safe_json_loads(row.value_json, default) if row else default


def _set_json_setting(db: Session, key: str, value: Any) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    enc = safe_json_dumps(value)
    if row:
        row.value_json = enc
    else:
        db.add(AppSetting(key=key, value_json=enc))
    db.commit()


def get_user_profile(db: Session, user: Optional[User] = None) -> dict[str, Any]:
    if user:
        prof = get_or_create_user_profile(db, user)
        return serialize_profile(user, prof)
    return _get_json_setting(
        db,
        "user_profile",
        {
            "onboarding_completed": False,
            "name": "",
            "education": "",
            "university": "",
            "graduation_year": "",
            "primary_interest": "",
            "secondary_interest": "",
            "additional_interests": [],
            "location": "India",
            "work_preferences": ["remote", "hybrid", "onsite"],
            "availability": "",
            "experience_level": "student_fresher",
            "min_stipend_inr": None,
            "min_salary_lpa": None,
        },
    )


def save_user_profile(db: Session, payload: dict[str, Any], user: Optional[User] = None) -> dict[str, Any]:
    if user:
        prof = get_or_create_user_profile(db, user)
        if "name" in payload or "display_name" in payload:
            nm = str(payload.get("display_name") or payload.get("name") or "").strip()
            if nm:
                prof.display_name = nm[:180]
                user.full_name = nm[:180]
        for f in ("education", "university", "graduation_year", "cgpa", "experience_level", "availability"):
            if f in payload:
                setattr(prof, f, str(payload[f] or "").strip()[:240])
        if "preferred_domains" in payload and isinstance(payload["preferred_domains"], list):
            prof.preferred_domains_json = safe_json_dumps(payload["preferred_domains"])
        elif any(k in payload for k in ("primary_interest", "secondary_interest", "additional_interests")):
            doms = [
                str(x).strip()
                for x in [payload.get("primary_interest"), payload.get("secondary_interest"), *(payload.get("additional_interests") or [])]
                if x and str(x).strip()
            ]
            prof.preferred_domains_json = safe_json_dumps(list(dict.fromkeys(doms)))
        if "preferred_locations" in payload and isinstance(payload["preferred_locations"], list):
            prof.preferred_locations_json = safe_json_dumps(payload["preferred_locations"])
        elif "location" in payload:
            prof.preferred_locations_json = safe_json_dumps([str(payload["location"]).strip() or "India"])
        if "preferred_work_modes" in payload and isinstance(payload["preferred_work_modes"], list):
            prof.preferred_work_modes_json = safe_json_dumps(payload["preferred_work_modes"])
        elif "work_preferences" in payload and isinstance(payload["work_preferences"], list):
            prof.preferred_work_modes_json = safe_json_dumps(payload["work_preferences"])
        if "preferred_job_types" in payload and isinstance(payload["preferred_job_types"], list):
            prof.preferred_job_types_json = safe_json_dumps(payload["preferred_job_types"])
        if "preferred_roles" in payload and isinstance(payload["preferred_roles"], list):
            prof.preferred_roles_json = safe_json_dumps(payload["preferred_roles"])
        if "min_stipend_inr" in payload:
            prof.min_stipend_inr = int(payload["min_stipend_inr"]) if payload["min_stipend_inr"] not in (None, "") else None
        if "min_salary_lpa" in payload:
            prof.min_salary_lpa = float(payload["min_salary_lpa"]) if payload["min_salary_lpa"] not in (None, "") else None
        for bf in ("willing_to_relocate", "exclude_paid_training", "exclude_registration_fee", "exclude_suspicious", "exclude_unpaid", "exclude_senior", "onboarding_completed"):
            if bf in payload:
                setattr(prof, bf, bool(payload[bf]))
        db.commit()
        db.refresh(prof)
        try:
            from app.services.matching import recompute_user_matches

            recompute_user_matches(db, user)
        except Exception:
            pass
        return serialize_profile(user, prof)
    current = get_user_profile(db)
    allowed = set(current.keys())
    for k, v in payload.items():
        if k in allowed:
            current[k] = v
    _set_json_setting(db, "user_profile", current)
    return current


def get_saved_searches(db: Session, user: Optional[User] = None) -> list[dict[str, Any]]:
    if user:
        rows = db.query(UserSavedSearch).filter(UserSavedSearch.user_id == user.id).order_by(UserSavedSearch.created_at.desc()).all()
        return [{"id": str(r.id), "name": r.name, "filters": safe_json_loads(r.filters_json, {}), "created_at": r.created_at.isoformat()} for r in rows]
    return _get_json_setting(db, "saved_searches", [])


def add_saved_search(db: Session, name: str, filters: dict[str, Any], user: Optional[User] = None) -> list[dict[str, Any]]:
    if user:
        db.add(UserSavedSearch(user_id=user.id, name=name[:80], filters_json=safe_json_dumps(filters)))
        db.commit()
        return get_saved_searches(db, user)
    items = get_saved_searches(db)
    items.insert(0, {"id": f"ss-{int(utcnow().timestamp()*1000)}", "name": name[:80], "filters": filters, "created_at": utcnow().isoformat()})
    items = items[:25]
    _set_json_setting(db, "saved_searches", items)
    return items


def delete_saved_search(db: Session, search_id: str, user: Optional[User] = None) -> list[dict[str, Any]]:
    if user:
        if search_id.isdigit():
            db.query(UserSavedSearch).filter(UserSavedSearch.user_id == user.id, UserSavedSearch.id == int(search_id)).delete()
            db.commit()
        return get_saved_searches(db, user)
    items = [x for x in get_saved_searches(db) if x.get("id") != search_id]
    _set_json_setting(db, "saved_searches", items)
    return items


def get_hidden_job_ids(db: Session, user: Optional[User] = None) -> list[int]:
    if user:
        return [r.job_id for r in db.query(UserHiddenJob).filter(UserHiddenJob.user_id == user.id).all()]
    return [int(x) for x in _get_json_setting(db, "hidden_job_ids", []) if str(x).isdigit()]


def toggle_hidden_job(db: Session, job_id: int, hide: bool = True, user: Optional[User] = None) -> list[int]:
    if user:
        existing = db.query(UserHiddenJob).filter(UserHiddenJob.user_id == user.id, UserHiddenJob.job_id == job_id).first()
        if hide and not existing:
            db.add(UserHiddenJob(user_id=user.id, job_id=job_id))
        elif not hide and existing:
            db.delete(existing)
        db.commit()
        return get_hidden_job_ids(db, user)
    ids = set(get_hidden_job_ids(db))
    if hide:
        ids.add(job_id)
    else:
        ids.discard(job_id)
    out = sorted(ids)
    _set_json_setting(db, "hidden_job_ids", out)
    return out


def get_saved_job_ids(db: Session, user: Optional[User] = None) -> list[int]:
    if user:
        return [r.job_id for r in db.query(UserSavedJob).filter(UserSavedJob.user_id == user.id).all()]
    return [int(x) for x in _get_json_setting(db, "saved_job_ids", []) if str(x).isdigit()]


def toggle_saved_job(db: Session, job_id: int, save: bool = True, user: Optional[User] = None) -> list[int]:
    if user:
        existing = db.query(UserSavedJob).filter(UserSavedJob.user_id == user.id, UserSavedJob.job_id == job_id).first()
        if save and not existing:
            db.add(UserSavedJob(user_id=user.id, job_id=job_id))
        elif not save and existing:
            db.delete(existing)
        db.commit()
        return get_saved_job_ids(db, user)
    ids = set(get_saved_job_ids(db))
    if save:
        ids.add(job_id)
    else:
        ids.discard(job_id)
    out = sorted(ids)
    _set_json_setting(db, "saved_job_ids", out)
    return out


def build_daily_career_brief(db: Session, user: Optional[User] = None) -> dict[str, Any]:
    now = utcnow()
    cutoff_24h = now - timedelta(hours=24)
    live_jobs = db.query(Job).filter(Job.is_test_fixture.is_(False), Job.is_active.is_(True))
    total_external_jobs = live_jobs.count()

    if user:
        active_resume = get_active_resume_for_user(db, user)
        resumes_count = db.query(Resume).filter(Resume.owner_user_id == user.id, Resume.is_active.is_(True), Resume.is_test_fixture.is_(False)).count()
        saved_ids = get_saved_job_ids(db, user)
        hidden_ids = set(get_hidden_job_ids(db, user))
        apps = db.query(Application).filter(Application.owner_user_id == user.id, Application.is_test_fixture.is_(False)).all()
        replies = db.query(InboxMessage).filter(InboxMessage.owner_user_id == user.id, InboxMessage.is_test_fixture.is_(False), InboxMessage.classification != "unrelated").count()
        last_run = db.query(DiscoveryRun).filter(DiscoveryRun.owner_user_id == user.id).order_by(DiscoveryRun.started_at.desc()).first()
        if not last_run:
            last_run = db.query(DiscoveryRun).order_by(DiscoveryRun.started_at.desc()).first()

        # Personalized matches strictly scoped to this user & active resume!
        matched_rows: list[tuple[Job, UserJobMatch, Optional[FraudAssessment]]] = []
        matched_jobs_count = 0
        strong_matches = 0
        new_relevant_24h = 0
        high_conf_relevant = 0
        suspicious_blocked = 0

        if active_resume:
            m_query = (
                db.query(UserJobMatch, Job)
                .join(Job, Job.id == UserJobMatch.job_id)
                .filter(
                    UserJobMatch.user_id == user.id,
                    UserJobMatch.resume_id == active_resume.id,
                    Job.is_test_fixture.is_(False),
                    Job.is_active.is_(True),
                )
                .order_by(UserJobMatch.is_relevant.desc(), UserJobMatch.overall_score.desc())
                .all()
            )
            if not m_query and total_external_jobs > 0:
                from app.services.matching import recompute_user_matches

                recompute_user_matches(db, user, resume=active_resume)
                m_query = (
                    db.query(UserJobMatch, Job)
                    .join(Job, Job.id == UserJobMatch.job_id)
                    .filter(
                        UserJobMatch.user_id == user.id,
                        UserJobMatch.resume_id == active_resume.id,
                        Job.is_test_fixture.is_(False),
                        Job.is_active.is_(True),
                    )
                    .order_by(UserJobMatch.is_relevant.desc(), UserJobMatch.overall_score.desc())
                    .all()
                )

            fa_map = {
                fa.job_id: fa
                for fa in db.query(FraudAssessment).filter(FraudAssessment.is_latest.is_(True)).all()
            }
            for ujm, j in m_query:
                fa = fa_map.get(j.id)
                if fa and fa.classification in ("suspicious", "high_risk"):
                    suspicious_blocked += 1
                if ujm.is_relevant:
                    matched_jobs_count += 1
                    if ujm.overall_score >= 65.0:
                        strong_matches += 1
                    disc = j.discovered_at if j.discovered_at.tzinfo else j.discovered_at.replace(tzinfo=timezone.utc)
                    if disc >= cutoff_24h:
                        new_relevant_24h += 1
                    if fa and fa.classification == "high_confidence":
                        high_conf_relevant += 1
                    if j.id not in hidden_ids:
                        matched_rows.append((j, ujm, fa))

        # Count REAL submitted applications only (never dry-run simulations!)
        sent_real = sum(1 for a in apps if a.status == "sent" and not a.is_dry_run)
        pending_apps = sum(1 for a in apps if a.status in ("shortlisted", "draft_ready", "approved"))
        interviews = sum(1 for a in apps if a.status == "interview")
        status_counts = Counter(a.status for a in apps if not (a.status == "sent" and a.is_dry_run))
        funnel = [
            {"stage": "Matched", "count": matched_jobs_count},
            {"stage": "Saved", "count": len(saved_ids)},
            {"stage": "Applied", "count": sent_real},
            {"stage": "Responses", "count": status_counts["reply_received"] + replies},
            {"stage": "Interviews", "count": interviews},
            {"stage": "Offers", "count": status_counts["selected"]},
        ]

        if not active_resume:
            next_action = {"label": "Upload your resume to unlock personalized matches", "to": "/resumes"}
            summary_lines = [
                f"Upload a resume to match against {total_external_jobs} collected external job(s)."
                if total_external_jobs > 0
                else "Upload your resume and run Discover Jobs to start finding opportunities."
            ]
        elif matched_jobs_count == 0:
            next_action = {"label": "Run Discover Jobs for your target role & location", "to": "/discover"}
            summary_lines = [
                f"0 roles matched your active resume ({active_resume.title}) across {total_external_jobs} external listing(s). Try refreshing discovery for your skills."
            ]
        else:
            next_action = {"label": "Review top matched opportunities", "to": "/discover"}
            summary_lines = [
                f"{matched_jobs_count} opportunity(ies) match your active resume ({active_resume.title}); {high_conf_relevant} high-confidence."
            ]

        best_opportunities = [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "work_mode": j.work_mode,
                "job_type": j.job_type,
                "salary_text": j.salary_text,
                "posted_at": j.posted_at.isoformat() if j.posted_at else None,
                "discovered_at": j.discovered_at.isoformat(),
                "match_score": ujm.overall_score,
                "matching_skills": safe_json_loads(ujm.matching_skills_json, [])[:4],
                "missing_skills": safe_json_loads(ujm.missing_skills_json, [])[:3],
                "classification": fa.classification if fa else "unverified",
                "trust_score": fa.trust_score if fa else None,
                "care_score": j.care_score,
                "care_tier": j.care_tier,
                "source_name": j.source_name,
            }
            for j, ujm, fa in matched_rows[:5]
        ]

        recent_apps = [
            {
                "id": a.id,
                "job_id": a.job_id,
                "job_title": a.job.title if a.job else "",
                "company": a.job.company if a.job else "",
                "status": a.status,
                "is_dry_run": bool(a.is_dry_run),
                "updated_at": a.updated_at.isoformat(),
            }
            for a in sorted(apps, key=lambda x: x.updated_at, reverse=True)[:5]
        ]

        deadlines = (
            live_jobs.filter(Job.expires_at.isnot(None), Job.expires_at >= now, Job.expires_at <= now + timedelta(days=14))
            .order_by(Job.expires_at.asc())
            .limit(5)
            .all()
        )

        return {
            "metrics": {
                "total_external_jobs": total_external_jobs,
                "total_jobs": matched_jobs_count,
                "matched_jobs": matched_jobs_count,
                "saved_jobs": len(saved_ids),
                "applications_sent": sent_real,
                "newly_discovered_24h": new_relevant_24h,
                "high_confidence": high_conf_relevant,
                "strong_matches": strong_matches,
                "pending_applications": pending_apps,
                "interviews_scheduled": interviews,
                "suspicious_blocked": suspicious_blocked,
                "recruiter_replies": replies,
                "resumes_uploaded": resumes_count,
            },
            "last_updated_at": (last_run.finished_at or last_run.started_at).isoformat() if last_run else None,
            "summary_lines": summary_lines,
            "next_action": next_action,
            "funnel": funnel,
            "recent_applications": recent_apps,
            "upcoming_deadlines": [
                {"id": j.id, "title": j.title, "company": j.company, "expires_at": j.expires_at.isoformat() if j.expires_at else None}
                for j in deadlines
            ],
            "best_opportunities": best_opportunities,
            "active_resume": (
                {
                    "id": active_resume.id,
                    "title": active_resume.title,
                    "original_filename": active_resume.original_filename,
                    "category": active_resume.category,
                    "skills": safe_json_loads(active_resume.skills_json, [])[:10],
                    "updated_at": active_resume.updated_at.isoformat() if active_resume.updated_at else None,
                }
                if active_resume
                else None
            ),
            "generated_at": now.isoformat(),
        }

    # Legacy fallback path when called without user context (kept for unit tests)
    total_jobs = total_external_jobs
    new_24h = live_jobs.filter(Job.discovered_at >= cutoff_24h).count()

    high_conf = (
        db.query(FraudAssessment)
        .join(Job, Job.id == FraudAssessment.job_id)
        .filter(FraudAssessment.is_latest.is_(True), FraudAssessment.classification == "high_confidence", Job.is_test_fixture.is_(False))
        .count()
    )
    strong_matches = (
        db.query(JobResumeMatch)
        .join(Job, Job.id == JobResumeMatch.job_id)
        .filter(Job.is_test_fixture.is_(False), JobResumeMatch.is_recommended.is_(True), JobResumeMatch.overall_score >= 70.0)
        .count()
    )
    suspicious_blocked = (
        db.query(FraudAssessment)
        .join(Job, Job.id == FraudAssessment.job_id)
        .filter(FraudAssessment.is_latest.is_(True), FraudAssessment.classification.in_(["suspicious", "high_risk"]), Job.is_test_fixture.is_(False))
        .count()
    )

    apps = db.query(Application).filter(Application.is_test_fixture.is_(False)).all()
    pending_apps = sum(1 for a in apps if a.status in ("shortlisted", "draft_ready", "approved"))
    interviews = sum(1 for a in apps if a.status == "interview")
    replies = db.query(InboxMessage).filter(InboxMessage.is_test_fixture.is_(False), InboxMessage.classification != "unrelated").count()
    resumes_count = db.query(Resume).filter(Resume.is_test_fixture.is_(False)).count()

    # Upcoming deadlines within 14 days
    deadlines = (
        live_jobs.filter(Job.expires_at.isnot(None), Job.expires_at >= now, Job.expires_at <= now + timedelta(days=14))
        .order_by(Job.expires_at.asc())
        .limit(5)
        .all()
    )

    # Best current opportunities (by CARE score)
    hidden = set(get_hidden_job_ids(db))
    best_rows = [
        j for j in live_jobs.filter(Job.is_active.is_(True)).order_by(Job.care_score.desc().nullslast(), Job.discovered_at.desc()).limit(12).all()
        if j.id not in hidden
    ][:6]

    if resumes_count == 0:
        next_action = {"label": "Upload your resume to unlock Proof of Fit & CARE matching", "to": "/resumes"}
    elif total_jobs == 0:
        next_action = {"label": "Run Live Discovery to find verified recent opportunities", "to": "/discover"}
    elif pending_apps > 0:
        next_action = {"label": f"Review {pending_apps} pending application(s) in the Application Queue", "to": "/queue"}
    else:
        next_action = {"label": "Inspect your top-ranked opportunities in Discover Jobs", "to": "/discover"}

    # Funnel matching requested stages
    status_counts = Counter(a.status for a in apps)
    funnel = [
        {"stage": "Discovered", "count": total_jobs},
        {"stage": "Shortlisted", "count": status_counts["shortlisted"] + status_counts["draft_ready"] + status_counts["approved"]},
        {"stage": "Applied", "count": status_counts["sent"]},
        {"stage": "Responses", "count": status_counts["reply_received"] + replies},
        {"stage": "Assessments", "count": status_counts["assessment"]},
        {"stage": "Interviews", "count": status_counts["interview"]},
        {"stage": "Offers", "count": status_counts["selected"]},
    ]

    summary_lines = []
    if total_jobs == 0:
        summary_lines.append("No jobs have been discovered yet. Launch a live discovery scan to populate today's brief.")
    else:
        summary_lines.append(f"{new_24h} newly discovered opportunity(ies) in the last 24 hours ({total_jobs} total in workspace).")
        if high_conf:
            summary_lines.append(f"{high_conf} role(s) reached high-confidence verification.")
        if suspicious_blocked:
            summary_lines.append(f"ScamShield flagged {suspicious_blocked} suspicious/high-risk posting(s) for review.")
        if interviews:
            summary_lines.append(f"{interviews} interview(s) currently tracked.")

    return {
        "metrics": {
            "total_jobs": total_jobs,
            "newly_discovered_24h": new_24h,
            "high_confidence": high_conf,
            "strong_matches": strong_matches,
            "pending_applications": pending_apps,
            "interviews_scheduled": interviews,
            "suspicious_blocked": suspicious_blocked,
            "recruiter_replies": replies,
            "resumes_uploaded": resumes_count,
        },
        "summary_lines": summary_lines,
        "next_action": next_action,
        "funnel": funnel,
        "upcoming_deadlines": [
            {"id": j.id, "title": j.title, "company": j.company, "expires_at": j.expires_at.isoformat() if j.expires_at else None}
            for j in deadlines
        ],
        "best_opportunities": [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "work_mode": j.work_mode,
                "salary_text": j.salary_text,
                "posted_at": j.posted_at.isoformat() if j.posted_at else None,
                "discovered_at": j.discovered_at.isoformat(),
                "care_score": j.care_score,
                "care_tier": j.care_tier,
                "care_recommendation": j.care_recommendation,
                "source_name": j.source_name,
            }
            for j in best_rows
        ],
        "generated_at": now.isoformat(),
    }


def build_opportunity_passport(db: Session, job: Job) -> dict[str, Any]:
    fa = db.query(FraudAssessment).filter(FraudAssessment.job_id == job.id, FraudAssessment.is_latest.is_(True)).first()
    contacts = db.query(RecruitmentContact).filter(RecruitmentContact.job_id == job.id).all()
    contact_evidence = []
    for c in contacts:
        v = db.query(EmailVerification).filter(EmailVerification.contact_id == c.id, EmailVerification.is_latest.is_(True)).first()
        contact_evidence.append({
            "email": c.email,
            "published_evidence": c.published_evidence,
            "source_type": c.source_type,
            "verification_status": v.verification_status if v else "unverified",
            "mx_valid": v.mx_valid if v else None,
            "caveat": v.mailbox_caveat if v else "MX checks do not prove mailbox existence.",
        })
    comp = db.query(CompanyProfile).filter(CompanyProfile.company_key == normalize_company_key(job.company)).first()
    sources = db.query(JobSourceEvidence).filter(JobSourceEvidence.job_id == job.id).all()
    evidence = safe_json_loads(fa.evidence_json, []) if fa else []

    why_recommended = [e["detail"] for e in evidence if e.get("severity") == "positive"]
    why_suspicious = [e["detail"] for e in evidence if e.get("severity") in ("critical", "high", "medium")]
    missing_info: list[str] = []
    if not job.posted_at:
        missing_info.append("Original posting date not published by source.")
    if not job.expires_at:
        missing_info.append("Application deadline not specified.")
    if not job.salary_text:
        missing_info.append("Stipend / salary range not disclosed.")
    if not job.company_website:
        missing_info.append("Official company website URL not provided by source.")
    if not contacts:
        missing_info.append("No public recruitment email published — use official application URL instead.")
    if not job.education_req:
        missing_info.append("Explicit graduation/degree requirement not structured in listing.")

    return {
        "job_id": job.id,
        "company_identity": {
            "name": job.company,
            "official_website": job.company_website or (comp.official_website if comp else None),
            "official_domain": comp.official_domain if comp else None,
            "website_status": fa.website_status if fa else "not_checked",
            "dna": serialize_company_profile(comp) if comp else None,
        },
        "source_evidence": [
            {"source_name": s.source_name, "source_url": s.source_url, "discovered_at": s.discovered_at.isoformat()}
            for s in sources
        ],
        "contact_evidence": contact_evidence,
        "timestamps": {
            "posted_at": job.posted_at.isoformat() if job.posted_at else None,
            "discovered_at": job.discovered_at.isoformat(),
            "last_checked_at": job.last_checked_at.isoformat() if job.last_checked_at else None,
            "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        },
        "compensation": {"is_paid": job.is_paid, "salary_text": job.salary_text},
        "qualifications": {"education_req": job.education_req, "experience_req": job.experience_req, "skills": safe_json_loads(job.skills_json, [])},
        "application_method": "email_and_portal" if contacts else "official_portal_only",
        "apply_url": job.apply_url or job.source_url,
        "verification_status": fa.classification if fa else "unverified",
        "trust_score": fa.trust_score if fa else None,
        "why_recommended": why_recommended,
        "why_suspicious": why_suspicious,
        "could_not_verify": missing_info,
        "missing_evidence_disclaimer": "Missing evidence does NOT prove fraud; verify independently before applying or sharing sensitive details.",
    }


def build_proof_of_fit(db: Session, job: Job, resume_id: Optional[int] = None, user: Optional[User] = None) -> dict[str, Any]:
    resume: Optional[Resume] = None
    if user:
        if resume_id:
            resume = db.query(Resume).filter(Resume.id == resume_id, Resume.owner_user_id == user.id).first()
        else:
            resume = get_active_resume_for_user(db, user)
    elif resume_id:
        resume = db.query(Resume).filter(Resume.id == resume_id).first()
    else:
        best_match = (
            db.query(JobResumeMatch)
            .filter(JobResumeMatch.job_id == job.id)
            .order_by(JobResumeMatch.overall_score.desc())
            .first()
        )
        if best_match:
            resume = db.query(Resume).filter(Resume.id == best_match.resume_id).first()
        else:
            resume = db.query(Resume).filter(Resume.is_test_fixture.is_(False)).order_by(Resume.is_default.desc(), Resume.created_at.desc()).first()

    if not resume:
        return {"status": "resume_required", "rows": [], "note": "Upload a resume to generate grounded Proof of Fit comparisons."}

    skills_job = safe_json_loads(job.skills_json, []) or extract_skills(f"{job.title} {job.description_text}")
    res_skills = [s.lower() for s in safe_json_loads(resume.skills_json, [])]
    res_projects = safe_json_loads(resume.projects_json, [])
    res_exp = safe_json_loads(resume.experience_json, [])
    res_edu = safe_json_loads(resume.education_json, [])
    corpus = res_projects + res_exp + res_edu

    rows: list[dict[str, str]] = []
    matched_projects: list[str] = []
    missing_skills: list[str] = []
    for req in skills_job[:12]:
        rl = req.lower()
        ev_matches = [line for line in corpus if re.search(r"(?<![a-z0-9])" + re.escape(rl) + r"(?![a-z0-9])", line.lower())]
        if ev_matches:
            rows.append({"requirement": req, "evidence": ev_matches[0][:180], "status": "proven_in_project"})
            if ev_matches[0] not in matched_projects:
                matched_projects.append(ev_matches[0][:180])
        elif rl in res_skills:
            rows.append({"requirement": req, "evidence": f"Listed in resume skills section ({req}).", "status": "listed_skill"})
        else:
            rows.append({"requirement": req, "evidence": "Not found in uploaded resume text.", "status": "missing"})
            missing_skills.append(req)

    return {
        "status": "ok",
        "job_id": job.id,
        "recommended_resume": {"id": resume.id, "title": resume.title, "category": resume.category, "filename": resume.original_filename},
        "rows": rows,
        "highlight_projects": matched_projects[:3] or res_projects[:2],
        "highlight_experience": res_exp[:2],
        "missing_skills": missing_skills,
        "interview_topics": (skills_job[:4] + missing_skills[:3])[:6],
        "grounding_note": "Strictly derived from uploaded resume text. Zero fabricated projects or credentials.",
    }


def evaluate_application_readiness(
    db: Session,
    job: Job,
    *,
    resume_id: Optional[int] = None,
    recipient_email: Optional[str] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
    user: Optional[User] = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    def add(key: str, label: str, state: str, detail: str, fix_to: str):
        checks.append({"key": key, "label": label, "state": state, "detail": detail, "fix_to": fix_to})

    if user:
        resume = db.query(Resume).filter(Resume.id == resume_id, Resume.owner_user_id == user.id).first() if resume_id else get_active_resume_for_user(db, user)
    else:
        resume = db.query(Resume).filter(Resume.id == resume_id).first() if resume_id else db.query(Resume).filter(Resume.is_test_fixture.is_(False)).order_by(Resume.is_default.desc()).first()
    if resume:
        add("resume_selected", "Resume selected", "pass", f"{resume.title} ({resume.original_filename})", "/resumes")
    else:
        add("resume_selected", "Resume selected", "fail", "No resume uploaded or selected.", "/resumes")

    if user and resume:
        ujm = db.query(UserJobMatch).filter(UserJobMatch.user_id == user.id, UserJobMatch.job_id == job.id, UserJobMatch.resume_id == resume.id).first()
        match_score = ujm.overall_score if ujm else None
        match_eng = ujm.scoring_engine if ujm else None
    else:
        match = db.query(JobResumeMatch).filter(JobResumeMatch.job_id == job.id, JobResumeMatch.resume_id == resume.id).first() if resume else None
        match_score = match.overall_score if match else None
        match_eng = match.scoring_engine if match else None
    if match_score is not None and match_score >= 55:
        add("resume_match", "Resume compatibility", "pass", f"Match score {match_score}/100 ({match_eng}).", f"/jobs/{job.id}")
    elif match_score is not None:
        add("resume_match", "Resume compatibility", "warn", f"Low match score ({match_score}/100). Review match breakdown.", f"/jobs/{job.id}")
    else:
        add("resume_match", "Resume compatibility", "warn", "Resume has not been matched against this job yet.", f"/jobs/{job.id}")

    profile = get_user_profile(db, user=user)
    grad = str(profile.get("graduation_year") or "").strip()
    if grad and job.description_text:
        if "no freshers" in job.description_text.lower():
            add("graduation_eligible", "Graduation eligibility", "fail", "Listing discourages fresher applicants.", f"/jobs/{job.id}")
        else:
            add("graduation_eligible", "Graduation eligibility", "pass", f"Profile graduation year ({grad}) noted; verify JD specifics.", "/profile")
    else:
        add("graduation_eligible", "Graduation eligibility", "warn", "Set graduation year in My Profile for eligibility checks.", "/profile")

    fa = db.query(FraudAssessment).filter(FraudAssessment.job_id == job.id, FraudAssessment.is_latest.is_(True)).first()
    if fa and fa.classification == "high_risk":
        add("authenticity", "Authenticity & safety", "block", "High-risk scam indicators detected — application blocked.", "/scamshield")
    elif fa and fa.classification == "suspicious":
        add("authenticity", "Authenticity & safety", "warn", "Suspicious indicators present — verify company independently.", "/scamshield")
    else:
        add("authenticity", "Authenticity & safety", "pass", f"Status: {fa.classification if fa else 'unverified'}.", f"/jobs/{job.id}")

    if job.is_active:
        add("job_active", "Vacancy still active", "pass", f"Availability: {job.availability_status}.", f"/jobs/{job.id}")
    else:
        add("job_active", "Vacancy still active", "block", "Vacancy appears expired or inactive.", f"/jobs/{job.id}")

    dup_q = db.query(Application).filter(Application.job_id == job.id, Application.status == "sent", Application.is_dry_run.is_(False))
    if user:
        dup_q = dup_q.filter(Application.owner_user_id == user.id)
    sent_dup = dup_q.first()
    if sent_dup:
        add("duplicate_check", "Duplicate prevention", "block", "Already sent an application for this job.", "/applications")
    else:
        add("duplicate_check", "Duplicate prevention", "pass", "No previously sent application found.", "/applications")

    target_email = (recipient_email or "").strip().lower()
    if target_email:
        contact = db.query(RecruitmentContact).filter(RecruitmentContact.job_id == job.id, RecruitmentContact.email == target_email).first()
        if contact and contact.bounce_count == 0:
            add("contact_evidence", "Recruitment contact evidence", "pass", f"Published evidence found for {target_email}.", f"/jobs/{job.id}")
        elif contact and contact.bounce_count > 0:
            add("contact_evidence", "Recruitment contact evidence", "block", "Previous delivery bounce recorded for this email.", "/queue")
        else:
            add("contact_evidence", "Recruitment contact evidence", "warn", "Recipient not found in published job evidence.", f"/jobs/{job.id}")
    else:
        add("contact_evidence", "Recruitment contact evidence", "warn", "No email recipient — consider applying via official URL.", f"/jobs/{job.id}")

    if subject and len(subject.strip()) >= 5:
        add("subject_ok", "Subject line present", "pass", f"Subject length: {len(subject.strip())} chars.", "/queue")
    else:
        add("subject_ok", "Subject line present", "warn", "Draft subject not yet finalized.", "/queue")

    if body and len(body.strip()) >= 60:
        add("body_ok", "Personalized email body", "pass", f"{len(body.strip().split())} words.", "/queue")
    else:
        add("body_ok", "Personalized email body", "warn", "Generate or write a personalized application email.", "/queue")

    gq = db.query(GmailAccount).filter(GmailAccount.is_active.is_(True))
    if user:
        gq = gq.filter(GmailAccount.owner_user_id == user.id)
    gmail = gq.first()
    if gmail:
        add("gmail_connected", "Gmail connected", "pass", f"Connected as {gmail.email}.", "/settings")
    else:
        add("gmail_connected", "Gmail connected", "warn", "Gmail OAuth not connected (drafting still works).", "/settings")

    has_block = any(c["state"] in ("block", "fail") for c in checks)
    has_warn = any(c["state"] == "warn" for c in checks)
    outcome = "APPLICATION BLOCKED" if has_block else ("NEEDS ATTENTION" if has_warn else "READY TO REVIEW")
    return {"outcome": outcome, "checks": checks}


def compare_jobs(db: Session, job_ids: list[int], priorities: Optional[dict[str, float]] = None, user: Optional[User] = None) -> dict[str, Any]:
    clean_ids = list(dict.fromkeys(job_ids))[:4]
    jobs = db.query(Job).filter(Job.id.in_(clean_ids)).all()
    if not jobs:
        return {"items": [], "recommendation": None, "note": "Select 2 to 4 opportunities to compare."}

    active_res = get_active_resume_for_user(db, user) if user else None
    items: list[dict[str, Any]] = []
    for j in jobs:
        fa = db.query(FraudAssessment).filter(FraudAssessment.job_id == j.id, FraudAssessment.is_latest.is_(True)).first()
        if user and active_res:
            ujm = db.query(UserJobMatch).filter(UserJobMatch.user_id == user.id, UserJobMatch.resume_id == active_res.id, UserJobMatch.job_id == j.id).first()
            match_val = ujm.overall_score if ujm else None
        else:
            bm = db.query(JobResumeMatch).filter(JobResumeMatch.job_id == j.id).order_by(JobResumeMatch.overall_score.desc()).first()
            match_val = bm.overall_score if bm else None
        items.append({
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "salary_text": j.salary_text or "Not disclosed",
            "salary_max": j.salary_max or 0.0,
            "location": j.location,
            "work_mode": j.work_mode,
            "skills": safe_json_loads(j.skills_json, [])[:10],
            "match_score": match_val,
            "trust_score": fa.trust_score if fa else None,
            "classification": fa.classification if fa else "unverified",
            "care_score": j.care_score,
            "expires_at": j.expires_at.isoformat() if j.expires_at else "Not disclosed",
            "apply_url": j.apply_url or j.source_url,
            "application_method": "Email / Portal" if j.contacts else "Official Portal",
        })

    def score_for_pref(it: dict[str, Any]) -> float:
        p = priorities or {}
        w_auth = float(p.get("authenticity", 1.0))
        w_match = float(p.get("relevance", 1.0))
        w_sal = float(p.get("stipend", 0.5))
        w_rem = float(p.get("remote", 0.5))
        val = (it["trust_score"] or 45) * w_auth + (it["match_score"] or 45) * w_match
        val += (min(it["salary_max"] / 1000.0, 100.0) if it["salary_max"] else 0.0) * w_sal * 0.5
        if it["work_mode"] == "remote":
            val += 25.0 * w_rem
        return val

    ranked = sorted(items, key=score_for_pref, reverse=True)
    return {
        "items": items,
        "best_match_id": max(items, key=lambda x: x["match_score"] or -1)["id"],
        "best_trust_id": max(items, key=lambda x: x["trust_score"] or -1)["id"],
        "best_salary_id": max(items, key=lambda x: x["salary_max"] or -1)["id"],
        "recommended": {
            "job_id": ranked[0]["id"],
            "title": ranked[0]["title"],
            "company": ranked[0]["company"],
            "reason": "Highest weighted score across your selected comparison priorities (missing values never invented).",
        },
    }


def simulate_what_if(
    db: Session,
    *,
    added_skills: list[str],
    allow_onsite_locations: list[str],
    include_unpaid: bool = False,
    resume_id: Optional[int] = None,
    user: Optional[User] = None,
) -> dict[str, Any]:
    """Hypothetical Career What-If simulation over real discovered vacancies."""
    jobs = db.query(Job).filter(Job.is_test_fixture.is_(False), Job.is_active.is_(True)).all()
    if user:
        resume = db.query(Resume).filter(Resume.id == resume_id, Resume.owner_user_id == user.id).first() if resume_id else get_active_resume_for_user(db, user)
    else:
        resume = db.query(Resume).filter(Resume.id == resume_id).first() if resume_id else db.query(Resume).filter(Resume.is_test_fixture.is_(False)).order_by(Resume.is_default.desc()).first()
    base_skills = {s.lower() for s in safe_json_loads(resume.skills_json, [])} if resume else set()
    sim_skills = base_skills | {s.strip().lower() for s in added_skills if s.strip()}
    extra_locs = [l.strip().lower() for l in allow_onsite_locations if l.strip()]

    def _eligible(j: Job, skills_set: set[str], relaxed: bool) -> tuple[bool, float]:
        if not include_unpaid and relaxed and j.is_paid is False:
            pass
        if not relaxed and j.is_paid is False:
            return False, 0.0
        if not relaxed and j.work_mode == "onsite" and extra_locs:
            pass
        j_skills = [s.lower() for s in safe_json_loads(j.skills_json, [])]
        overlap = (sum(1 for s in j_skills if s in skills_set) / len(j_skills) * 100.0) if j_skills else 50.0
        loc_ok = j.location_scope in ("india", "india_remote", "global_remote")
        if relaxed and not loc_ok and extra_locs:
            loc_ok = any(l in j.location.lower() for l in extra_locs)
        return (loc_ok and overlap >= 40.0), overlap

    current_ok = 0
    sim_ok = 0
    current_scores: list[float] = []
    sim_scores: list[float] = []
    newly_unlocked: list[dict[str, Any]] = []
    missing_counter = Counter()

    for j in jobs:
        c_ok, c_sc = _eligible(j, base_skills, False)
        s_ok, s_sc = _eligible(j, sim_skills, True)
        current_scores.append(c_sc)
        sim_scores.append(s_sc)
        if c_ok:
            current_ok += 1
        if s_ok:
            sim_ok += 1
        if s_ok and not c_ok:
            newly_unlocked.append({"id": j.id, "title": j.title, "company": j.company, "new_skill_match_pct": round(s_sc, 1)})
        for sk in safe_json_loads(j.skills_json, []):
            if sk.lower() not in sim_skills:
                missing_counter[sk.lower()] += 1

    return {
        "hypothetical_disclaimer": "Hypothetical simulation using existing discovered vacancies — does NOT guarantee interviews or offers.",
        "total_active_jobs": len(jobs),
        "current_eligible_count": current_ok,
        "simulated_eligible_count": sim_ok,
        "additional_matches": max(0, sim_ok - current_ok),
        "avg_skill_compat_before": round(sum(current_scores) / max(len(current_scores), 1), 1) if current_scores else 0.0,
        "avg_skill_compat_after": round(sum(sim_scores) / max(len(sim_scores), 1), 1) if sim_scores else 0.0,
        "newly_unlocked_jobs": newly_unlocked[:10],
        "remaining_top_missing_skills": [{"skill": k, "jobs": v} for k, v in missing_counter.most_common(8)],
    }


def check_email_quality(
    *,
    subject: str,
    body: str,
    company: str,
    job_title: str,
    has_attachment: bool,
    recipient_email: str,
) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    if company and company.lower() not in f"{subject} {body}".lower():
        issues.append({"severity": "warning", "code": "missing_company", "message": f"Company name '{company}' not mentioned."})
    if job_title and job_title.split()[0].lower() not in f"{subject} {body}".lower():
        issues.append({"severity": "warning", "code": "missing_title", "message": f"Role '{job_title}' not referenced clearly."})
    if not has_attachment:
        issues.append({"severity": "error", "code": "missing_attachment", "message": "No resume attachment selected."})
    if not recipient_email or "@" not in recipient_email:
        issues.append({"severity": "error", "code": "missing_recipient", "message": "No valid recruitment email specified."})
    words = len(body.split())
    if words > 360:
        issues.append({"severity": "warning", "code": "too_long", "message": f"Email is {words} words; concise 120–260 words perform best."})
    elif words < 45:
        issues.append({"severity": "warning", "code": "too_short", "message": "Email body may be too brief."})

    low_body = body.lower()
    for ph in GENERIC_PHRASES:
        if ph in low_body:
            issues.append({"severity": "info", "code": "generic_phrase", "message": f"Generic phrasing detected: '{ph}'."})
    # Duplicate sentence check
    sents = [s.strip().lower() for s in re.split(r"[.!?]\s+", body) if len(s.strip()) > 25]
    if len(sents) != len(set(sents)):
        issues.append({"severity": "warning", "code": "repeated_sentence", "message": "Repeated sentence detected in body."})

    return {
        "word_count": words,
        "ready": not any(i["severity"] == "error" for i in issues),
        "issues": issues,
    }


def answer_career_assistant(db: Session, prompt: str, user: Optional[User] = None) -> dict[str, Any]:
    """Grounded AI Career Command Center using actual user-scoped DB records — never sends emails."""
    low = (prompt or "").lower().strip()
    refs: list[dict[str, Any]] = []
    if user:
        db.add(AIConversationMessage(user_id=user.id, role="user", content=prompt[:800], references_json="[]"))
        db.flush()

    def _finish(reply: str, references: list[dict[str, Any]]) -> dict[str, Any]:
        if user:
            db.add(AIConversationMessage(user_id=user.id, role="assistant", content=reply, references_json=safe_json_dumps(references)))
            db.commit()
        return {"reply": reply, "references": references}

    if any(w in low for w in ("flag", "scam", "suspicious", "risk", "fake")):
        flagged = (
            db.query(Job, FraudAssessment)
            .join(FraudAssessment, (FraudAssessment.job_id == Job.id) & (FraudAssessment.is_latest.is_(True)))
            .filter(Job.is_test_fixture.is_(False), FraudAssessment.classification.in_(["suspicious", "high_risk"]))
            .limit(8)
            .all()
        )
        if not flagged:
            return _finish("No jobs are currently flagged as suspicious or high risk in the catalog.", [])
        lines = ["Here are the postings currently flagged by ScamShield:"]
        for j, fa in flagged:
            lines.append(f"• {j.title} at {j.company} ({fa.classification}, score {fa.trust_score}/100): {fa.summary}")
            refs.append({"label": f"{j.title} — {j.company}", "to": f"/jobs/{j.id}"})
        return _finish("\n".join(lines), refs)

    if any(w in low for w in ("repl", "inbox", "interview", "assessment")):
        iq = db.query(InboxMessage).filter(InboxMessage.is_test_fixture.is_(False))
        if user:
            iq = iq.filter(InboxMessage.owner_user_id == user.id)
        msgs = iq.order_by(InboxMessage.received_at.desc()).limit(6).all()
        if not msgs:
            return _finish("No classified recruiter replies are recorded yet for your account. Connect Gmail with separate `gmail.readonly` consent in Settings → Connected Accounts.", [{"label": "Settings", "to": "/settings"}])
        lines = ["Recent classified recruiter messages:"]
        for m in msgs:
            lines.append(f"• [{m.classification}] {m.subject} from {m.sender_email}")
        return _finish("\n".join(lines), [{"label": "Applications", "to": "/applications"}])

    if any(w in low for w in ("contacted", "applied", "sent", "company history", "already")):
        aq = db.query(Application).filter(Application.is_test_fixture.is_(False))
        if user:
            aq = aq.filter(Application.owner_user_id == user.id)
        apps = aq.order_by(Application.updated_at.desc()).limit(10).all()
        if not apps:
            return _finish("You have not recorded any applications yet on this account.", [{"label": "Discover Jobs", "to": "/discover"}])
        lines = ["Companies in your application history:"]
        for a in apps:
            j = a.job
            dry = " (dry-run)" if a.is_dry_run else ""
            lines.append(f"• {j.company if j else 'Company'} — {j.title if j else ''} [{a.status}{dry}]")
            if j:
                refs.append({"label": j.company, "to": f"/jobs/{j.id}"})
        return _finish("\n".join(lines), refs)

    if any(w in low for w in ("skill", "learn", "gap")):
        from app.services.skill_gap import compute_skill_gap_intelligence

        sg = compute_skill_gap_intelligence(db, user=user)
        missing = sg["missing_skill_priorities"][:6]
        if not missing:
            return _finish("Upload a resume and discover matching jobs so I can compute your real skill gaps.", [{"label": "My Resumes", "to": "/resumes"}])
        lines = [f"Based on {sg['jobs_analyzed']} job(s) matching your profile & active resume, top missing skills:"]
        for m in missing:
            lines.append(f"• {m['skill']} — requested in {m['job_count']} job(s) ({m['demand_pct']}%, priority: {m['priority']})")
        return _finish("\n".join(lines), [{"label": "My Resumes", "to": "/resumes"}])

    if any(w in low for w in ("compare", "best", "top", "match", "internship", "find")):
        if user:
            ar = get_active_resume_for_user(db, user)
            if not ar:
                return _finish("Upload your resume first so I can find jobs tailored specifically to your skills and preferences.", [{"label": "My Resumes", "to": "/resumes"}])
            matched = (
                db.query(UserJobMatch, Job)
                .join(Job, Job.id == UserJobMatch.job_id)
                .filter(UserJobMatch.user_id == user.id, UserJobMatch.resume_id == ar.id, UserJobMatch.is_relevant.is_(True), Job.is_active.is_(True))
                .order_by(UserJobMatch.overall_score.desc())
                .limit(5)
                .all()
            )
            if not matched:
                return _finish(f"No matching jobs found yet for resume '{ar.title}'. Run Discover Jobs to search for your target roles.", [{"label": "Discover Jobs", "to": "/discover"}])
            lines = [f"Top opportunities matching your active resume ({ar.title}):"]
            for ujm, j in matched:
                lines.append(f"• {j.title} at {j.company} ({j.location}, Match: {ujm.overall_score}%)")
                refs.append({"label": f"{j.title} — {j.company}", "to": f"/jobs/{j.id}"})
            return _finish("\n".join(lines), refs)
        jobs = db.query(Job).filter(Job.is_test_fixture.is_(False), Job.is_active.is_(True)).order_by(Job.care_score.desc().nullslast()).limit(5).all()
        if not jobs:
            return _finish("No active jobs discovered yet. Launch Live Discovery first.", [{"label": "Discover Jobs", "to": "/discover"}])
        lines = ["Top active opportunities ranked by CARE score (heuristic, uncalibrated):"]
        for j in jobs:
            lines.append(f"• {j.title} at {j.company} ({j.location}, CARE: {j.care_score or '—'})")
            refs.append({"label": f"{j.title} — {j.company}", "to": f"/jobs/{j.id}"})
        return _finish("\n".join(lines), refs)

    return _finish(
        "I answer strictly from your account's real workspace records and never send emails automatically. Try asking:\n"
        "• \"Show my best 5 opportunities\"\n"
        "• \"Why were jobs flagged as suspicious?\"\n"
        "• \"Which skills should I learn next?\"\n"
        "• \"Show companies I already contacted\"\n"
        "• \"Which applications have received replies?\"",
        [{"label": "Discover Jobs", "to": "/discover"}, {"label": "Applications", "to": "/applications"}],
    )
