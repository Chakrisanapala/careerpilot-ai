from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ml.train_fraud_model import get_dataset_and_model_status
from app.models.entities import (
    APPLICATION_STATUSES,
    Application,
    DiscoveryRun,
    EmailVerification,
    FraudAssessment,
    Job,
    JobResumeMatch,
    RecruitmentContact,
    Resume,
    SendLog,
    User,
    UserJobMatch,
    UserSavedJob,
)
from app.services.auth_service import get_active_resume_for_user


def get_dashboard_summary(db: Session, user: Optional[User] = None) -> dict[str, Any]:
    live_jobs = db.query(Job).filter(Job.is_test_fixture.is_(False))
    total_jobs = live_jobs.count()
    active_jobs = live_jobs.filter(Job.is_active.is_(True)).count()

    class_counts = dict(
        db.query(FraudAssessment.classification, func.count(FraudAssessment.id))
        .join(Job, Job.id == FraudAssessment.job_id)
        .filter(FraudAssessment.is_latest.is_(True), Job.is_test_fixture.is_(False))
        .group_by(FraudAssessment.classification)
        .all()
    )
    verified_jobs = int(class_counts.get("high_confidence", 0))
    suspicious_jobs = int(class_counts.get("suspicious", 0) + class_counts.get("high_risk", 0))
    unverified_jobs = int(class_counts.get("unverified", 0) + class_counts.get("needs_manual_verification", 0))

    if user:
        resumes_count = db.query(Resume).filter(Resume.owner_user_id == user.id, Resume.is_active.is_(True), Resume.is_test_fixture.is_(False)).count()
        apps_base = db.query(Application).filter(Application.owner_user_id == user.id, Application.is_test_fixture.is_(False))
        recent_runs = db.query(DiscoveryRun).filter(DiscoveryRun.owner_user_id == user.id).order_by(DiscoveryRun.started_at.desc()).limit(5).all()
        active_res = get_active_resume_for_user(db, user)
        matched_count = (
            db.query(UserJobMatch)
            .filter(UserJobMatch.user_id == user.id, UserJobMatch.resume_id == active_res.id, UserJobMatch.is_relevant.is_(True))
            .count()
            if active_res
            else 0
        )
        saved_count = db.query(UserSavedJob).filter(UserSavedJob.user_id == user.id).count()
        sent_count = apps_base.filter(Application.status == "sent", Application.is_dry_run.is_(False)).count()
    else:
        resumes_count = db.query(Resume).filter(Resume.is_test_fixture.is_(False)).count()
        apps_base = db.query(Application).filter(Application.is_test_fixture.is_(False))
        recent_runs = db.query(DiscoveryRun).order_by(DiscoveryRun.started_at.desc()).limit(5).all()
        matched_count = total_jobs
        saved_count = 0
        sent_count = apps_base.filter(Application.status == "sent", Application.is_dry_run.is_(False)).count()

    total_apps = apps_base.count()
    approved_queue = apps_base.filter(Application.status == "approved").count()
    draft_ready = apps_base.filter(Application.status == "draft_ready").count()
    recent_jobs = (
        live_jobs.order_by(Job.discovered_at.desc()).limit(8).all()
    )
    recent_job_items: list[dict[str, Any]] = []
    for j in recent_jobs:
        fa = (
            db.query(FraudAssessment)
            .filter(FraudAssessment.job_id == j.id, FraudAssessment.is_latest.is_(True))
            .first()
        )
        recent_job_items.append({
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "source_name": j.source_name,
            "work_mode": j.work_mode,
            "trust_score": fa.trust_score if fa else None,
            "classification": fa.classification if fa else "unverified",
            "discovered_at": j.discovered_at.isoformat(),
        })

    return {
        "kpis": {
            "total_jobs": total_jobs,
            "total_external_jobs": total_jobs,
            "matched_jobs": matched_count,
            "saved_jobs": saved_count,
            "active_jobs": active_jobs,
            "verified_jobs": verified_jobs,
            "suspicious_and_high_risk": suspicious_jobs,
            "unverified_or_manual": unverified_jobs,
            "resumes_uploaded": resumes_count,
            "total_applications": total_apps,
            "draft_ready_count": draft_ready,
            "approved_queue_count": approved_queue,
            "emails_sent": sent_count,
        },
        "trust_distribution": [
            {"name": "High Confidence", "key": "high_confidence", "count": int(class_counts.get("high_confidence", 0))},
            {"name": "Needs Verification", "key": "needs_manual_verification", "count": int(class_counts.get("needs_manual_verification", 0))},
            {"name": "Unverified", "key": "unverified", "count": int(class_counts.get("unverified", 0))},
            {"name": "Suspicious", "key": "suspicious", "count": int(class_counts.get("suspicious", 0))},
            {"name": "High Risk", "key": "high_risk", "count": int(class_counts.get("high_risk", 0))},
        ],
        "recent_discovery_runs": [
            {
                "id": r.id,
                "query": r.query,
                "status": r.status,
                "jobs_found": r.jobs_found,
                "jobs_added": r.jobs_added,
                "duplicates_skipped": r.duplicates_skipped,
                "started_at": r.started_at.isoformat(),
            }
            for r in recent_runs
        ],
        "recent_jobs": recent_job_items,
        "ml_status": get_dataset_and_model_status(),
    }


def get_full_analytics(db: Session, user: Optional[User] = None) -> dict[str, Any]:
    live_jobs = db.query(Job).filter(Job.is_test_fixture.is_(False))

    by_domain = [
        {"name": name, "count": int(cnt)}
        for name, cnt in db.query(Job.domain, func.count(Job.id))
        .filter(Job.is_test_fixture.is_(False))
        .group_by(Job.domain)
        .order_by(func.count(Job.id).desc())
        .limit(12)
        .all()
    ]
    by_source = [
        {"name": name, "count": int(cnt)}
        for name, cnt in db.query(Job.source_name, func.count(Job.id))
        .filter(Job.is_test_fixture.is_(False))
        .group_by(Job.source_name)
        .all()
    ]
    by_work_mode = [
        {"name": name, "count": int(cnt)}
        for name, cnt in db.query(Job.work_mode, func.count(Job.id))
        .filter(Job.is_test_fixture.is_(False))
        .group_by(Job.work_mode)
        .all()
    ]
    by_location_scope = [
        {"name": name, "count": int(cnt)}
        for name, cnt in db.query(Job.location_scope, func.count(Job.id))
        .filter(Job.is_test_fixture.is_(False))
        .group_by(Job.location_scope)
        .all()
    ]
    by_classification = [
        {"name": name, "count": int(cnt)}
        for name, cnt in db.query(FraudAssessment.classification, func.count(FraudAssessment.id))
        .join(Job, Job.id == FraudAssessment.job_id)
        .filter(FraudAssessment.is_latest.is_(True), Job.is_test_fixture.is_(False))
        .group_by(FraudAssessment.classification)
        .all()
    ]

    app_q = db.query(Application.status, func.count(Application.id)).filter(Application.is_test_fixture.is_(False))
    if user:
        app_q = app_q.filter(Application.owner_user_id == user.id)
    app_counts = dict(app_q.group_by(Application.status).all())
    funnel = [{"status": s, "count": int(app_counts.get(s, 0))} for s in APPLICATION_STATUSES]

    email_ver_counts = [
        {"status": st, "count": int(cnt)}
        for st, cnt in db.query(EmailVerification.verification_status, func.count(EmailVerification.id))
        .join(RecruitmentContact, RecruitmentContact.id == EmailVerification.contact_id)
        .join(Job, Job.id == RecruitmentContact.job_id)
        .filter(EmailVerification.is_latest.is_(True), Job.is_test_fixture.is_(False))
        .group_by(EmailVerification.verification_status)
        .all()
    ]

    send_q = db.query(SendLog.status, func.count(SendLog.id))
    if user:
        send_q = send_q.filter(SendLog.owner_user_id == user.id)
    send_counts = [{"status": st, "count": int(cnt)} for st, cnt in send_q.group_by(SendLog.status).all()]

    # Match score histogram scoped to active user when authenticated
    if user:
        ar = get_active_resume_for_user(db, user)
        match_scores = (
            [
                float(m[0])
                for m in db.query(UserJobMatch.overall_score)
                .filter(UserJobMatch.user_id == user.id, UserJobMatch.resume_id == ar.id)
                .all()
            ]
            if ar
            else []
        )
    else:
        match_scores = [
            float(m[0])
            for m in db.query(JobResumeMatch.overall_score)
            .join(Job, Job.id == JobResumeMatch.job_id)
            .filter(Job.is_test_fixture.is_(False), JobResumeMatch.is_recommended.is_(True))
            .all()
        ]
    buckets = {"0-39": 0, "40-59": 0, "60-79": 0, "80-100": 0}
    for s in match_scores:
        if s < 40:
            buckets["0-39"] += 1
        elif s < 60:
            buckets["40-59"] += 1
        elif s < 80:
            buckets["60-79"] += 1
        else:
            buckets["80-100"] += 1

    return {
        "total_jobs": live_jobs.count(),
        "by_domain": by_domain,
        "by_source": by_source,
        "by_work_mode": by_work_mode,
        "by_location_scope": by_location_scope,
        "by_classification": by_classification,
        "application_funnel": funnel,
        "email_verification_breakdown": email_ver_counts,
        "send_outcomes": send_counts,
        "match_score_distribution": [{"range": k, "count": v} for k, v in buckets.items()],
        "ml_evaluation": get_dataset_and_model_status(),
    }
