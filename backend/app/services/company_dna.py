from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.entities import (
    CompanyProfile,
    EmailVerification,
    FraudAssessment,
    Job,
    JobSourceEvidence,
    RecruitmentContact,
    utcnow,
)
from app.utils import extract_domain, safe_json_dumps, safe_json_loads


def normalize_company_key(company_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (company_name or "").lower()).strip()[:160] or "unknown"


def refresh_company_profile(db: Session, company_name: str) -> CompanyProfile:
    """Build or update an evidence-based Recruitment DNA profile from real DB records."""
    key = normalize_company_key(company_name)
    all_jobs = db.query(Job).filter(Job.is_test_fixture.is_(False)).all()
    matching_jobs = [j for j in all_jobs if normalize_company_key(j.company) == key]

    sources: set[str] = set()
    domains: set[str] = set()
    emails: set[str] = set()
    high_risk = 0
    suspicious = 0
    verified_emails = 0
    failures = 0
    official_website: str | None = None
    official_domain: str | None = None
    website_status = "not_checked"
    trust_scores: list[float] = []

    for j in matching_jobs:
        sources.add(j.source_name)
        if j.domain:
            domains.add(j.domain)
        if j.company_website and not official_website:
            official_website = j.company_website
            official_domain = extract_domain(j.company_website) or None
        fa = (
            db.query(FraudAssessment)
            .filter(FraudAssessment.job_id == j.id, FraudAssessment.is_latest.is_(True))
            .first()
        )
        if fa:
            trust_scores.append(fa.trust_score)
            if fa.classification == "high_risk":
                high_risk += 1
            elif fa.classification == "suspicious":
                suspicious += 1
            if fa.website_status and fa.website_status != "not_checked":
                website_status = fa.website_status

        for se in db.query(JobSourceEvidence).filter(JobSourceEvidence.job_id == j.id).all():
            sources.add(se.source_name)

        for c in db.query(RecruitmentContact).filter(RecruitmentContact.job_id == j.id).all():
            emails.add(c.email)
            failures += int(c.bounce_count or 0)
            ver = (
                db.query(EmailVerification)
                .filter(EmailVerification.contact_id == c.id, EmailVerification.is_latest.is_(True))
                .first()
            )
            if ver and ver.verification_status == "verified_domain":
                verified_emails += 1

    avg_trust = round(sum(trust_scores) / len(trust_scores), 1) if trust_scores else None
    now = utcnow()
    profile = db.query(CompanyProfile).filter(CompanyProfile.company_key == key).first()
    if not profile:
        profile = CompanyProfile(
            company_key=key,
            display_name=company_name[:220],
            first_observed_at=now,
        )
        db.add(profile)

    profile.display_name = company_name[:220]
    profile.official_website = official_website or profile.official_website
    profile.official_domain = official_domain or profile.official_domain
    profile.website_status = website_status
    profile.domain_trust_score = avg_trust
    profile.jobs_observed = len(matching_jobs)
    profile.high_risk_count = high_risk
    profile.suspicious_count = suspicious
    profile.verified_email_count = verified_emails
    profile.delivery_failure_count = failures
    profile.known_emails_json = safe_json_dumps(sorted(emails)[:20])
    profile.known_sources_json = safe_json_dumps(sorted(sources))
    profile.hiring_domains_json = safe_json_dumps(sorted(domains))
    profile.last_observed_at = now
    db.flush()
    return profile


def serialize_company_profile(p: CompanyProfile) -> dict[str, Any]:
    return {
        "id": p.id,
        "company_key": p.company_key,
        "display_name": p.display_name,
        "official_domain": p.official_domain,
        "official_website": p.official_website,
        "website_status": p.website_status,
        "domain_trust_score": p.domain_trust_score,
        "jobs_observed": p.jobs_observed,
        "high_risk_count": p.high_risk_count,
        "suspicious_count": p.suspicious_count,
        "verified_email_count": p.verified_email_count,
        "delivery_failure_count": p.delivery_failure_count,
        "known_emails": safe_json_loads(p.known_emails_json, []),
        "known_sources": safe_json_loads(p.known_sources_json, []),
        "hiring_domains": safe_json_loads(p.hiring_domains_json, []),
        "first_observed_at": p.first_observed_at.isoformat(),
        "last_observed_at": p.last_observed_at.isoformat(),
    }


def rebuild_all_company_profiles(db: Session) -> int:
    names = sorted({r[0] for r in db.query(Job.company).filter(Job.is_test_fixture.is_(False)).all() if r[0]})
    for name in names:
        refresh_company_profile(db, name)
    db.commit()
    return len(names)
