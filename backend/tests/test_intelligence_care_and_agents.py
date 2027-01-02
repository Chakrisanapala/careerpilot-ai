from __future__ import annotations

import io
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx
from docx import Document

from app.agents.orchestrator import run_application_safety_gate, run_job_intelligence_pipeline
from app.integrations.base import DiscoveredJobPayload, PoliteHttpClient
from app.integrations.remotive import RemotiveConnector
from app.ml.train_fraud_model import train_and_evaluate_emscad
from app.models.entities import AgentTrace, Application, CompanyProfile, Job, OutcomeFeedback
from app.security import validate_external_url
from app.services.care_ranking import CALIBRATION_NOTE, evaluate_care_score, suggest_care_weights_from_outcomes
from app.services.company_dna import refresh_company_profile
from app.services.discovery_progress import register_run, request_cancel
from app.services.ghost_detector import evaluate_ghost_job
from app.services.gmail_service import MockGmailTransport, send_approved_application_email
from app.services.hidden_opportunities import parse_hiring_rss
from app.services.interview_intel import generate_interview_prep
from app.services.job_discovery import run_discovery, upsert_discovered_job
from app.services.resume_service import save_uploaded_resume
from app.services.skill_gap import compute_skill_gap_intelligence
from app.services.smart_inbox import classify_reply_message, ingest_inbox_message


def _make_docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_ssrf_url_validation_blocks_internal_targets():
    blocked = [
        "http://127.0.0.1:8000/api/v1/settings",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/router",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "javascript:alert(1)",
    ]
    for url in blocked:
        ok, reason = validate_external_url(url, resolve_dns=False)
        assert ok is False, f"Expected SSRF block for {url}, got ok"
        assert reason != "ok"

    ok, _ = validate_external_url("https://boards.greenhouse.io/example", resolve_dns=False)
    assert ok is True


def test_ghost_job_detector_flags_stale_and_preserves_uncertainty(db_session):
    old_job = Job(
        dedup_hash="ghost_old_1",
        source_name="manual_import",
        source_url="https://example.org/old",
        title="Evergreen Talent Pool Engineer",
        company="ExampleOrg",
        location="Bengaluru",
        description_text="We are always hiring for our evergreen talent pool. Future openings.",
        posted_at=datetime.now(timezone.utc) - timedelta(days=120),
        repost_count=5,
        is_active=True,
        availability_status="active",
        is_test_fixture=True,
    )
    db_session.add(old_job)
    db_session.flush()
    res_old = evaluate_ghost_job(db_session, old_job)
    assert res_old["ghost_classification"] == "potential_ghost"
    assert res_old["ghost_score"] >= 50

    sparse_job = Job(
        dedup_hash="ghost_sparse_2",
        source_name="manual_import",
        source_url="https://example.org/sparse",
        title="Intern",
        company="UnknownCo",
        location="Pune",
        description_text="Short text",
        posted_at=None,
        repost_count=0,
        is_active=True,
        availability_status="unchecked",
        is_test_fixture=True,
    )
    db_session.add(sparse_job)
    db_session.flush()
    res_sparse = evaluate_ghost_job(db_session, sparse_job)
    assert res_sparse["ghost_classification"] == "insufficient_evidence"
    assert res_sparse["insufficient_evidence"] is True


def test_hidden_opportunity_rss_and_xxe_defense():
    xxe = """<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><rss><channel><item><title>Intern &xxe;</title></item></channel></rss>"""
    assert parse_hiring_rss(xxe, "https://example.org/feed.xml") == []

    valid_rss = """<?xml version="1.0"?>
    <rss version="2.0"><channel>
      <item>
        <title>Acme Labs - Backend Engineer Intern</title>
        <link>https://acmelabs.example/careers/backend-intern</link>
        <description>Hiring Python and SQL interns in Bengaluru.</description>
        <pubDate>2026-12-30T10:00:00Z</pubDate>
      </item>
    </channel></rss>"""
    jobs = parse_hiring_rss(valid_rss, "https://acmelabs.example/rss.xml")
    assert len(jobs) == 1
    assert jobs[0].source_name == "hidden_opportunity_feed"
    assert "python" in jobs[0].skills


def test_smart_inbox_classification_and_bounce_tracking(db_session):
    assert classify_reply_message("mailer-daemon@google.com", "Delivery Status Notification (Failure)", "550 5.1.1 user unknown")[0] == "bounce"
    assert classify_reply_message("hr@acme.example", "Interview Invitation — Technical Round", "Please share availability for a Google Meet")[0] == "interview"
    assert classify_reply_message("talent@acme.example", "Online Assessment Link", "Complete the HackerRank coding challenge")[0] == "assessment"
    assert classify_reply_message("jobs@acme.example", "Update on your application", "Unfortunately we are not moving forward with other candidates")[0] == "rejection"
    assert classify_reply_message("hr@acme.example", "Offer Letter", "We are pleased to offer you the Software Intern position")[0] == "selection"

    # End-to-end bounce tracking updates Application & RecruitmentContact
    payload = DiscoveredJobPayload(
        source_name="manual_import",
        source_url="https://bounceco.example/job",
        company_website="https://bounceco.example",
        title="QA Intern",
        company="BounceCo",
        location="Noida, India",
        description_text="Apply at hr@bounceco.example with your resume. Entry level role.",
    )
    job, _ = upsert_discovered_job(db_session, payload, auto_verify=True, perform_dns=False)
    app_row = Application(job_id=job.id, recipient_email="hr@bounceco.example", status="sent", is_test_fixture=False)
    db_session.add(app_row)
    db_session.commit()

    msg = ingest_inbox_message(
        db_session,
        gmail_message_id="bounce-msg-001",
        sender_email="mailer-daemon@googlemail.com",
        subject="Delivery Status Notification (Failure)",
        snippet="550 5.1.1 The email account hr@bounceco.example does not exist.",
        is_test_fixture=True,
    )
    assert msg.classification == "bounce"
    db_session.refresh(app_row)
    assert app_row.status == "delivery_failed"


@pytest.mark.asyncio
async def test_care_overrides_feedback_and_10_agent_pipeline(db_session, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    resume = save_uploaded_resume(
        db_session,
        filename="dev.docx",
        content=_make_docx_bytes([
            "Riya Verma",
            "riya@example.org",
            "Education",
            "B.Tech CSE 2026",
            "Skills",
            "Python, FastAPI, SQL, Git",
            "Projects",
            "Built Fraud Scanner API using FastAPI and scikit-learn.",
        ]),
        title="Python Resume",
        category="Software Engineering",
        is_default=True,
    )

    # Scam job must trigger CARE override & safety blocker
    scam_job, _ = upsert_discovered_job(
        db_session,
        DiscoveredJobPayload(
            source_name="manual_import",
            source_url="http://bit.ly/fake-role",
            title="Infosys Urgent Fresher Hiring",
            company="Infosys",
            location="India",
            description_text="Pay registration fee Rs 2000 and training fee. WhatsApp only. Send to hr@mailinator.com",
        ),
        auto_verify=True,
        perform_dns=False,
    )
    care_scam = evaluate_care_score(db_session, scam_job, resume=resume)
    assert care_scam.override_triggered is True
    assert care_scam.recommendation == "avoid_scam_risk"
    assert care_scam.total_score <= 15.0
    assert care_scam.calibration_note == CALIBRATION_NOTE

    safety = run_application_safety_gate(db_session, job=scam_job)
    assert safety["safe_to_draft"] is False
    assert safety["can_send_autonomously"] is False
    assert "high_risk_scam_detected" in safety["blockers"]

    # Clean legitimate job through full multi-agent pipeline
    good_job, _ = upsert_discovered_job(
        db_session,
        DiscoveredJobPayload(
            source_name="greenhouse",
            source_url="https://boards.greenhouse.io/realco/jobs/123",
            company_website="https://realco.example",
            title="Backend Python Intern",
            company="RealCo",
            location="Bengaluru, India",
            posted_at=datetime.now(timezone.utc) - timedelta(days=1),
            description_text="Build FastAPI REST services with Python, SQL, Docker, and Git. Apply via portal.",
        ),
        auto_verify=True,
        perform_dns=False,
    )
    pipe = await run_job_intelligence_pipeline(
        db_session, job=good_job, perform_dns=False, check_website=False, generate_draft=True
    )
    agent_names = [a["agent_name"] for a in pipe["agents"]]
    assert "ExtractionAgent" in agent_names
    assert "FraudDetectionAgent" in agent_names
    assert "RankingAgent" in agent_names
    assert "ApplicationSafetyAgent" in agent_names
    assert "EmailGenerationAgent" in agent_names
    assert db_session.query(AgentTrace).count() >= 7

    # Interview Intelligence grounded in real resume project & JD gap (docker)
    prep = await generate_interview_prep(db_session, job=good_job, resume=resume)
    assert any("docker" in q.lower() for q in __import__("json").loads(prep.skill_gap_focus_json))

    # Skill gap intelligence
    gaps = compute_skill_gap_intelligence(db_session, resume_id=resume.id)
    assert gaps["jobs_analyzed"] >= 1
    assert any(m["skill"] == "docker" for m in gaps["missing_skill_priorities"])

    # Company DNA profile created
    prof = refresh_company_profile(db_session, "realco")
    assert prof.jobs_observed >= 1

    # Feedback learning refuses adjustment when < 10 real outcomes
    fb_low = suggest_care_weights_from_outcomes(db_session, min_samples=10)
    assert fb_low["status"] == "insufficient_outcome_data"

    # Seed 10 outcome feedback fixtures (isolated in test DB) to verify weight adjustment math
    for i in range(10):
        app_f = Application(job_id=good_job.id, recipient_email=f"u{i}@realco.example", status="interview" if i < 5 else "rejected", is_test_fixture=False)
        db_session.add(app_f)
        db_session.flush()
        db_session.add(OutcomeFeedback(
            application_id=app_f.id,
            outcome="positive" if i < 5 else "negative",
            raw_status=app_f.status,
            care_components_json=__import__("json").dumps({
                "company_authenticity": 90 if i < 5 else 40,
                "resume_compatibility": 85 if i < 5 else 50,
                "job_freshness": 80,
                "contact_reliability": 70,
                "candidate_eligibility": 85,
                "candidate_preferences": 75,
            }),
            is_test_fixture=False,
        ))
    db_session.commit()
    fb_ok = suggest_care_weights_from_outcomes(db_session, min_samples=10)
    assert fb_ok["status"] == "ok"
    assert abs(sum(fb_ok["suggested_weights"].values()) - 1.0) < 0.01


def test_mock_gmail_transport_success_and_failure_tracking(client, db_session, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GMAIL_DRY_RUN", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    from app.models.entities import User

    owner = db_session.query(User).filter(User.email == "test-owner@example.com").first()
    resume = save_uploaded_resume(
        db_session,
        filename="cand.docx",
        content=_make_docx_bytes(["Meera Nair", "Skills", "Python, SQL"]),
        title="Cand Resume",
        owner_user=owner,
    )
    job, _ = upsert_discovered_job(
        db_session,
        DiscoveredJobPayload(
            source_name="manual_import",
            source_url="https://mocksend.example/role",
            title="Data Intern",
            company="MockSend",
            location="Hyderabad, India",
            description_text="Apply to talent@mocksend.example with Python & SQL.",
        ),
        auto_verify=True,
        perform_dns=False,
    )
    app_row = Application(owner_user_id=owner.id, job_id=job.id, resume_id=resume.id, recipient_email="talent@mocksend.example", status="draft_ready")
    db_session.add(app_row)
    db_session.commit()

    from app.models.entities import EmailDraft

    db_session.add(EmailDraft(owner_user_id=owner.id, application_id=app_row.id, job_id=job.id, resume_id=resume.id, recipient_email="talent@mocksend.example", subject="App", body="Body text here", is_active=True))
    app_row.status = "approved"
    app_row.approved_at = datetime.now(timezone.utc)
    db_session.commit()

    mock_ok = MockGmailTransport(should_fail=False)
    res = send_approved_application_email(db_session, application_id=app_row.id, confirm_send=True, transport=mock_ok)
    assert res["status"] == "mock_sent"
    assert len(mock_ok.sent_messages) == 1

    # Failure transport marks delivery_failed and appears in /gmail/delivery-failures
    app2 = Application(owner_user_id=owner.id, job_id=job.id, resume_id=resume.id, recipient_email="fail@mocksend.example", status="approved", approved_at=datetime.now(timezone.utc))
    db_session.add(app2)
    db_session.commit()
    mock_fail = MockGmailTransport(should_fail=True, fail_reason="Simulated 550 bounce")
    with pytest.raises(RuntimeError, match="Simulated 550 bounce"):
        send_approved_application_email(db_session, application_id=app2.id, confirm_send=True, transport=mock_fail)
    db_session.refresh(app2)
    assert app2.status == "delivery_failed"
    fails = client.get("/api/v1/gmail/delivery-failures")
    assert fails.status_code == 200
    assert any("Simulated 550 bounce" in (f["error_message"] or "") for f in fails.json())
    get_settings.cache_clear()


@pytest.mark.asyncio
@respx.mock
async def test_malformed_api_response_recovery_and_cancel(db_session):
    # Malformed JSON returns error gracefully without crashing orchestrator
    respx.get("https://remotive.com/api/remote-jobs").mock(return_value=httpx.Response(200, text="NOT_JSON{{{"))
    async with PoliteHttpClient(min_domain_interval=0.0) as client:
        res = await RemotiveConnector().fetch_jobs(client, query="python", location="India", limit=5)
    assert res.status == "error"

    # Cancellation token halts run cooperatively
    state = register_run(9999, 2)
    request_cancel(9999)
    report = await run_discovery(db_session, query="python", sources=["remotive"], auto_verify=False, progress_state=state)
    assert report["status"] == "cancelled"


def test_ml_stage7_metrics_leakage_guard_and_india_slice(tmp_path: Path):
    rows = []
    for i in range(50):
        is_fake = 1 if i < 25 else 0
        rows.append({
            "title": f"Fake Entry {i} Fee Required" if is_fake else f"Software Intern {i}",
            "company_profile": "" if is_fake else f"Company {i} engineering team",
            "description": (
                f"Pay registration fee Rs {1000+i} and contact WhatsApp only. Guaranteed job!"
                if is_fake
                else f"Python SQL REST API internship project {i} with mentorship and Git."
            ),
            "requirements": "" if is_fake else "B.Tech CS",
            "benefits": "" if is_fake else "Stipend",
            "salary_range": "" if is_fake else "20000-30000",
            "location": "IN, Bengaluru" if i % 2 == 0 else "US, Remote",
            "telecommuting": 1 if is_fake else 0,
            "has_company_logo": 0 if is_fake else 1,
            "has_questions": 0 if is_fake else 1,
            "fraudulent": is_fake,
        })
    # Inject exact duplicate rows to verify pre-split leakage guard drops them!
    rows.append(dict(rows[0]))
    rows.append(dict(rows[1]))
    csv_path = tmp_path / "stage7_emscad_fixture.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    report = train_and_evaluate_emscad(dataset_path=csv_path, output_dir=tmp_path, test_size=0.3, is_test_fixture=True)
    assert report["raw_dataset_rows"] == 52
    assert report["duplicates_removed_pre_split"] == 2
    assert report["dataset_rows"] == 50
    for m in report["models"]:
        for field in ("accuracy", "precision", "recall", "f1_score", "pr_auc", "false_positive_rate", "false_negative_rate", "inference_latency_ms_per_sample"):
            assert field in m and m[field] is not None
        assert len(m["confusion_matrix"]) == 2
        if m["india_subset_metrics"]:
            assert "accuracy" in m["india_subset_metrics"]


def test_batched_jobs_list_performance_under_load(client, db_session):
    for i in range(40):
        upsert_discovered_job(
            db_session,
            DiscoveredJobPayload(
                source_name="remotive",
                source_url=f"https://remotive.com/remote-jobs/dev/role-{i}",
                title=f"Software Developer {i}",
                company=f"TechCorp {i}",
                location="India, Remote",
                description_text="Python FastAPI React SQL Git internship opportunity for freshers.",
            ),
            auto_verify=True,
            perform_dns=False,
        )
    db_session.commit()
    t0 = time.perf_counter()
    resp = client.get("/api/v1/jobs?limit=50&sort_by=care_score")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200
    assert resp.json()["total"] == 40
    assert len(resp.json()["items"]) == 40
    assert elapsed_ms < 2500.0  # fast batched response
