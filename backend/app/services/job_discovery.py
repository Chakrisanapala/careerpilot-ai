from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.integrations.adzuna import AdzunaConnector
from app.integrations.arbeitnow import ArbeitnowConnector
from app.integrations.ashby import AshbyConnector
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.integrations.company_careers import CompanyCareersConnector
from app.integrations.greenhouse import GreenhouseConnector
from app.integrations.jsearch import JSearchConnector
from app.integrations.lever import LeverConnector
from app.integrations.remoteok import RemoteOKConnector
from app.integrations.remotive import RemotiveConnector
from app.integrations.serpapi_jobs import SerpApiJobsConnector
from app.models.entities import DiscoveryRun, Job, JobSourceEvidence, utcnow
from app.security import sanitize_untrusted_text
from app.services.care_ranking import evaluate_care_score
from app.services.company_dna import refresh_company_profile
from app.services.discovery_progress import DiscoveryProgressState, register_run
from app.services.email_verification import extract_and_verify_job_contacts
from app.services.fraud_detection import check_website_reachable, evaluate_job_fraud
from app.services.ghost_detector import evaluate_ghost_job
from app.services.preferences import get_effective_preferences
from app.utils import (
    canonicalize_url,
    classify_location_scope,
    compute_job_dedup_hash,
    detect_experience_level,
    extract_skills,
    infer_domain,
    infer_is_paid,
    infer_job_type,
    infer_work_mode,
    safe_json_dumps,
)

logger = logging.getLogger(__name__)


def get_all_connectors() -> dict[str, JobSourceConnector]:
    connectors: list[JobSourceConnector] = [
        RemotiveConnector(),
        ArbeitnowConnector(),
        RemoteOKConnector(),
        GreenhouseConnector(),
        LeverConnector(),
        AshbyConnector(),
        CompanyCareersConnector(),
        AdzunaConnector(),
        JSearchConnector(),
        SerpApiJobsConnector(),
    ]
    return {c.name: c for c in connectors}


def _passes_post_filters(
    payload: DiscoveredJobPayload,
    *,
    domain: str = "",
    job_type: str = "all",
    work_mode: str = "all",
    paid_filter: str = "all",
    posted_within_days: Optional[int] = None,
) -> bool:
    if domain and domain.lower() not in (payload.domain or "").lower():
        if domain.lower() not in f"{payload.title} {payload.description_text[:400]}".lower():
            return False
    inferred_type = payload.job_type or infer_job_type(payload.title, payload.description_text)
    if job_type != "all" and inferred_type != job_type:
        return False
    inferred_mode = payload.work_mode or infer_work_mode(payload.location, payload.title, payload.description_text)
    if work_mode != "all" and inferred_mode != work_mode:
        return False
    inferred_paid = payload.is_paid if payload.is_paid is not None else infer_is_paid(payload.salary_text, payload.description_text)
    if paid_filter == "paid" and inferred_paid is not True:
        return False
    if paid_filter == "unpaid" and inferred_paid is not False:
        return False
    if posted_within_days and payload.posted_at is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=int(posted_within_days))
        posted = payload.posted_at if payload.posted_at.tzinfo else payload.posted_at.replace(tzinfo=timezone.utc)
        if posted < cutoff:
            return False
    return True


def upsert_discovered_job(
    db: Session,
    payload: DiscoveredJobPayload,
    *,
    auto_verify: bool = True,
    perform_dns: bool = True,
) -> tuple[Job, bool]:
    """Insert new job or record repost/cross-source evidence on existing duplicate."""
    canon_url = canonicalize_url(payload.source_url)
    dedup_hash = compute_job_dedup_hash(payload.company, payload.title, payload.location, canon_url)
    now = utcnow()

    existing = db.query(Job).filter(Job.dedup_hash == dedup_hash).first()
    if existing:
        existing.repost_count = int(existing.repost_count or 0) + 1
        existing.last_seen_at = now
        src_exists = (
            db.query(JobSourceEvidence)
            .filter(
                JobSourceEvidence.job_id == existing.id,
                JobSourceEvidence.source_name == payload.source_name,
                JobSourceEvidence.source_url == canon_url,
            )
            .first()
        )
        if not src_exists:
            db.add(JobSourceEvidence(job_id=existing.id, source_name=payload.source_name, source_url=canon_url))
        db.flush()
        if auto_verify:
            evaluate_job_fraud(db, existing)
            evaluate_ghost_job(db, existing)
            refresh_company_profile(db, existing.company)
            evaluate_care_score(db, existing)
        return existing, False

    clean_desc, flagged, _matched = sanitize_untrusted_text(payload.description_text, max_len=16000)
    work_mode = payload.work_mode or infer_work_mode(payload.location, payload.title, clean_desc)
    loc_scope = classify_location_scope(payload.location, clean_desc, work_mode)
    j_type = payload.job_type or infer_job_type(payload.title, clean_desc)
    exp_lvl, is_sr = detect_experience_level(payload.title, clean_desc, j_type)
    job = Job(
        dedup_hash=dedup_hash,
        source_name=payload.source_name,
        source_job_id=payload.source_job_id or None,
        source_url=canon_url,
        apply_url=canonicalize_url(payload.apply_url) if payload.apply_url else canon_url,
        company_website=payload.company_website,
        title=payload.title[:280],
        company=payload.company[:220],
        domain=(payload.domain or infer_domain(payload.title, clean_desc, payload.skills))[:120],
        job_type=j_type,
        work_mode=work_mode,
        location=(payload.location or "Not specified")[:220],
        location_scope=loc_scope,
        experience_level=exp_lvl,
        is_senior_role=is_sr,
        is_paid=payload.is_paid if payload.is_paid is not None else infer_is_paid(payload.salary_text, clean_desc),
        salary_text=payload.salary_text[:180] if payload.salary_text else None,
        salary_min=payload.salary_min,
        salary_max=payload.salary_max,
        salary_currency=payload.salary_currency,
        description_raw=payload.description_raw,
        description_text=clean_desc,
        skills_json=safe_json_dumps(payload.skills or extract_skills(f"{payload.title} {clean_desc}")),
        education_req=payload.education_req,
        experience_req=payload.experience_req,
        posted_at=payload.posted_at,
        discovered_at=now,
        first_seen_at=now,
        last_seen_at=now,
        repost_count=0,
        expires_at=payload.expires_at,
        is_active=True,
        availability_status="unchecked",
        prompt_injection_flagged=flagged,
        is_test_fixture=False,
    )
    db.add(job)
    db.flush()
    db.add(JobSourceEvidence(job_id=job.id, source_name=payload.source_name, source_url=canon_url))
    db.flush()

    if auto_verify:
        extract_and_verify_job_contacts(db, job, extra_emails=payload.extracted_emails, perform_dns=perform_dns)
        evaluate_job_fraud(db, job)
        evaluate_ghost_job(db, job)
        refresh_company_profile(db, job.company)
        evaluate_care_score(db, job)
    return job, True


async def run_discovery(
    db: Session,
    *,
    query: str = "software intern fresher",
    location: str = "India",
    domain: str = "",
    job_type: str = "all",
    work_mode: str = "all",
    paid_filter: str = "all",
    posted_within_days: Optional[int] = 30,
    sources: list[str] | None = None,
    greenhouse_boards: list[str] | None = None,
    lever_companies: list[str] | None = None,
    career_urls: list[str] | None = None,
    max_per_source: int = 25,
    auto_verify: bool = True,
    progress_state: Optional[DiscoveryProgressState] = None,
    existing_run_id: Optional[int] = None,
    owner_user_id: Optional[int] = None,
) -> dict[str, Any]:
    """Execute bounded parallel async discovery with saved DB preferences, progress, and cancel support."""
    settings = get_settings()
    prefs = get_effective_preferences(db)
    eff_location = location or prefs["default_location"]
    eff_domain = domain if domain != "" else ""
    eff_gh = greenhouse_boards or prefs["greenhouse_boards"]
    eff_lever = lever_companies or prefs["lever_companies"]
    eff_urls = career_urls or prefs["company_career_urls"]

    all_connectors = get_all_connectors()
    selected_names = [s for s in (sources or list(all_connectors.keys())) if s in all_connectors]
    if not selected_names:
        selected_names = list(all_connectors.keys())

    if existing_run_id:
        run = db.query(DiscoveryRun).filter(DiscoveryRun.id == existing_run_id).first()
    else:
        run = None
    if not run:
        run = DiscoveryRun(
            owner_user_id=owner_user_id,
            query=query,
            filters_json=safe_json_dumps({
                "location": eff_location,
                "domain": eff_domain,
                "job_type": job_type,
                "work_mode": work_mode,
                "paid_filter": paid_filter,
                "posted_within_days": posted_within_days,
            }),
            sources_requested_json=safe_json_dumps(selected_names),
            status="running",
            started_at=utcnow(),
        )
        db.add(run)
        db.commit()

    state = progress_state or register_run(run.id, len(selected_names))
    state.total_sources = len(selected_names)
    semaphore = asyncio.Semaphore(settings.discovery_max_concurrency)

    async def _fetch_one(client: PoliteHttpClient, connector: JobSourceConnector) -> tuple[str, SourceFetchResult | Exception]:
        if state.cancel_event.is_set():
            return connector.name, SourceFetchResult(source_name=connector.name, status="cancelled", note="Cancelled by user.")
        async with semaphore:
            if state.cancel_event.is_set():
                return connector.name, SourceFetchResult(source_name=connector.name, status="cancelled", note="Cancelled by user.")
            state.current_source = connector.name
            try:
                res = await connector.fetch_jobs(
                    client,
                    query=query,
                    location=eff_location,
                    limit=max_per_source,
                    posted_within_days=posted_within_days,
                    boards=eff_gh,
                    companies=eff_lever,
                    career_urls=eff_urls,
                )
                return connector.name, res
            except Exception as exc:
                return connector.name, exc

    source_summary: dict[str, Any] = {}
    jobs_found = 0
    jobs_added = 0
    duplicates_skipped = 0
    errors: list[str] = []

    async with PoliteHttpClient() as client:
        tasks = [asyncio.create_task(_fetch_one(client, all_connectors[name])) for name in selected_names]
        for coro in asyncio.as_completed(tasks):
            name, res = await coro
            state.completed_sources += 1
            if isinstance(res, Exception):
                info = {"status": "error", "count": 0, "error": str(res)}
                source_summary[name] = info
                state.source_results[name] = info
                errors.append(f"{name}: {res}")
                continue
            info = {"status": res.status, "count": len(res.jobs), "note": res.note, "error": res.error}
            source_summary[name] = info
            state.source_results[name] = info
            if res.error:
                errors.append(f"{name}: {res.error}")
            for payload in res.jobs:
                if state.cancel_event.is_set():
                    break
                jobs_found += 1
                if not _passes_post_filters(
                    payload,
                    domain=eff_domain,
                    job_type=job_type,
                    work_mode=work_mode,
                    paid_filter=paid_filter,
                    posted_within_days=posted_within_days,
                ):
                    continue
                try:
                    _job, is_new = upsert_discovered_job(db, payload, auto_verify=auto_verify, perform_dns=True)
                    if is_new:
                        jobs_added += 1
                    else:
                        duplicates_skipped += 1
                except Exception as exc:
                    logger.warning("Failed persisting job from %s: %s", name, exc)
                    db.rollback()
            state.jobs_found = jobs_found
            state.jobs_added = jobs_added
            state.duplicates_skipped = duplicates_skipped

    final_status = (
        "cancelled"
        if state.cancel_event.is_set()
        else ("completed_with_errors" if errors and jobs_added == 0 else "completed")
    )
    run.source_results_json = safe_json_dumps(source_summary)
    run.jobs_found = jobs_found
    run.jobs_added = jobs_added
    run.duplicates_skipped = duplicates_skipped
    run.status = final_status
    run.error_summary = "; ".join(errors[:10]) if errors else None
    run.finished_at = utcnow()
    db.commit()

    if owner_user_id is not None:
        try:
            from app.models.entities import User
            from app.services.matching import recompute_user_matches

            u = db.query(User).filter(User.id == owner_user_id).first()
            if u:
                recompute_user_matches(db, u)
        except Exception as exc:
            logger.warning("Post-discovery match recompute failed: %s", exc)

    state.status = final_status
    state.error_summary = run.error_summary

    return {
        "run_id": run.id,
        "status": final_status,
        "jobs_found": jobs_found,
        "jobs_added": jobs_added,
        "duplicates_skipped": duplicates_skipped,
        "sources": source_summary,
        "error_summary": run.error_summary,
    }


async def check_job_availability(db: Session, job: Job) -> dict[str, Any]:
    """SSRF-safe, throttled availability probe + Ghost Job + CARE refresh."""
    now = utcnow()
    http_status: Optional[int] = None
    avail_status = "unknown"
    is_active = job.is_active

    if job.expires_at and job.expires_at < now:
        avail_status = "expired_by_date"
        is_active = False
    else:
        try:
            async with PoliteHttpClient() as client:
                resp = await client.head_or_get_status(job.source_url, respect_robots=False)
                http_status = resp.status_code
                if 200 <= resp.status_code < 400:
                    avail_status = "active"
                    is_active = True
                elif resp.status_code in (404, 410):
                    avail_status = "expired_not_found"
                    is_active = False
                elif resp.status_code == 403:
                    avail_status = "access_restricted"
                else:
                    avail_status = f"http_{resp.status_code}"
        except ValueError as exc:
            avail_status = f"blocked_unsafe:{exc}"
        except Exception as exc:
            avail_status = f"check_failed:{type(exc).__name__}"

    website_status = await check_website_reachable(job.company_website)
    job.availability_status = avail_status
    job.availability_http_status = http_status
    job.is_active = is_active
    job.last_checked_at = now
    db.flush()

    extract_and_verify_job_contacts(db, job, perform_dns=True)
    assessment = evaluate_job_fraud(db, job, website_status=website_status)
    ghost = evaluate_ghost_job(db, job)
    refresh_company_profile(db, job.company)
    care = evaluate_care_score(db, job)
    db.commit()
    return {
        "job_id": job.id,
        "availability_status": avail_status,
        "http_status": http_status,
        "is_active": is_active,
        "website_status": website_status,
        "trust_score": assessment.trust_score,
        "classification": assessment.classification,
        "ghost_score": ghost["ghost_score"],
        "ghost_classification": ghost["ghost_classification"],
        "care_score": care.total_score,
        "care_tier": care.tier,
    }
