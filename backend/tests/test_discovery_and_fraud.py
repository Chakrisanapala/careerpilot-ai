from __future__ import annotations

from pathlib import Path

import httpx
import pandas as pd
import pytest
import respx

from app.integrations.adzuna import AdzunaConnector
from app.integrations.base import DiscoveredJobPayload, PoliteHttpClient
from app.integrations.company_careers import extract_jsonld_jobs
from app.integrations.remotive import RemotiveConnector
from app.ml.train_fraud_model import train_and_evaluate_emscad
from app.services.email_verification import MAILBOX_CAVEAT, extract_published_emails, verify_email_address
from app.services.fraud_detection import evaluate_job_fraud
from app.services.job_discovery import upsert_discovered_job


@pytest.mark.asyncio
@respx.mock
async def test_remotive_connector_and_deduplication(db_session):
    """[TEST FIXTURE] Mocked Remotive API response validating parsing & duplicate removal."""
    respx.get("https://remotive.com/api/remote-jobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 999,
                        "title": "Python Backend Intern",
                        "company_name": "Example Test Corp",
                        "url": "https://remotive.com/remote-jobs/software-dev/python-intern-999?utm_source=test",
                        "candidate_required_location": "India, Remote",
                        "category": "Software Development",
                        "job_type": "internship",
                        "salary": "INR 25000/month",
                        "publication_date": "2026-12-28T10:00:00",
                        "tags": ["python", "fastapi", "sql"],
                        "description": "<p>Build FastAPI services with Python and SQL. Apply via portal.</p>",
                    }
                ]
            },
        )
    )
    async with PoliteHttpClient(min_domain_interval=0.0) as client:
        res = await RemotiveConnector().fetch_jobs(client, query="python", location="India", limit=5)
    assert res.status == "ok" and len(res.jobs) == 1

    job1, is_new1 = upsert_discovered_job(db_session, res.jobs[0], auto_verify=True, perform_dns=False)
    job2, is_new2 = upsert_discovered_job(db_session, res.jobs[0], auto_verify=True, perform_dns=False)
    assert is_new1 is True and is_new2 is False
    assert job1.id == job2.id
    assert "utm_source" not in job1.source_url


@pytest.mark.asyncio
async def test_keyed_connector_reports_configuration_required():
    async with PoliteHttpClient(min_domain_interval=0.0) as client:
        res = await AdzunaConnector().fetch_jobs(client, query="python", location="India", limit=5)
    assert res.status == "configuration_required"
    assert res.jobs == []


def test_jsonld_career_page_extractor():
    html = """
    <html><head><script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "JobPosting",
      "title": "Graduate Software Engineer",
      "hiringOrganization": {"@type": "Organization", "name": "TestTech India", "sameAs": "https://testtech.example"},
      "jobLocation": {"@type": "Place", "address": {"addressLocality": "Bengaluru", "addressCountry": "IN"}},
      "description": "<p>Entry-level Python and React role. Contact careers@testtech.example</p>",
      "datePosted": "2026-12-29"
    }
    </script></head><body><a href="mailto:careers@testtech.example">Email Careers</a></body></html>
    """
    jobs = extract_jsonld_jobs(html, "https://testtech.example/careers")
    assert len(jobs) == 1
    assert jobs[0].title == "Graduate Software Engineer"
    assert jobs[0].extracted_emails[0]["email"] == "careers@testtech.example"


def test_fraud_detection_scam_vs_insufficient_evidence(db_session):
    # Scam fixture: fee + training fee + WhatsApp + brand impersonation + disposable email
    scam_payload = DiscoveredJobPayload(
        source_name="manual_import",
        source_url="http://bit.ly/fake-tcs-job",
        title="TCS Direct Joining Urgent Hiring Fresher",
        company="TCS",
        location="India",
        description_text=(
            "Guaranteed placement with no interview! Pay registration fee of Rs 1500 and "
            "mandatory training fee / certificate fee before onboarding. Contact on WhatsApp only. "
            "Send CV to recruiter@mailinator.com"
        ),
    )
    scam_job, _ = upsert_discovered_job(db_session, scam_payload, auto_verify=True, perform_dns=False)
    fa = scam_job.fraud_assessments[-1]
    assert fa.classification == "high_risk"
    assert fa.trust_score < 35

    # Sparse/unknown fixture must be marked UNVERIFIED, NOT genuine
    sparse_payload = DiscoveredJobPayload(
        source_name="manual_import",
        source_url="https://unknown-portal.example/job/1",
        title="Junior Intern",
        company="Mystery Startup",
        location="Pune, India",
        description_text="Looking for intern.",
    )
    sparse_job, _ = upsert_discovered_job(db_session, sparse_payload, auto_verify=True, perform_dns=False)
    fa2 = sparse_job.fraud_assessments[-1]
    assert fa2.classification == "unverified"
    assert fa2.insufficient_evidence is True


def test_email_extraction_and_verification_caveats():
    # No email published -> returns empty list (never guesses hr@)
    assert extract_published_emails("Great Python role. Apply on our website.") == []

    # Disposable email flagged as risky with explicit MX caveat
    res = verify_email_address("hr@mailinator.com", company_name="Infosys", perform_dns=False)
    assert res["is_disposable"] is True
    assert res["verification_status"] == "risky"
    assert MAILBOX_CAVEAT in res["mailbox_caveat"]

    # Free email flagged as risky
    res2 = verify_email_address("hiring.team@gmail.com", company_website="https://acme.com", perform_dns=False)
    assert res2["is_free_email"] is True
    assert res2["company_domain_match"] is False


def test_emscad_ml_trainer_pipeline_on_temp_fixture(tmp_path: Path):
    """[TEST FIXTURE] Validates real scikit-learn/XGBoost training & metrics computation on tiny temp CSV."""
    rows = []
    for i in range(40):
        is_fake = 1 if i < 20 else 0
        rows.append({
            "title": f"Urgent Data Entry Fee Required {i}" if is_fake else f"Software Engineer {i}",
            "company_profile": "" if is_fake else f"Established engineering organization {i}",
            "description": (
                f"Pay registration fee {1000 + i} and contact on whatsapp only for guaranteed income!"
                if is_fake
                else f"Build REST APIs #{i} with Python, SQL, and automated tests with our team."
            ),
            "requirements": "" if is_fake else "Bachelor degree in CS and Git experience.",
            "benefits": "" if is_fake else "Health insurance and mentorship.",
            "salary_range": "" if is_fake else "600000-900000",
            "telecommuting": 1 if is_fake else 0,
            "has_company_logo": 0 if is_fake else 1,
            "has_questions": 0 if is_fake else 1,
            "fraudulent": is_fake,
        })
    csv_path = tmp_path / "fixture_emscad.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    report = train_and_evaluate_emscad(dataset_path=csv_path, output_dir=tmp_path, test_size=0.25, is_test_fixture=True)
    assert report["dataset_rows"] == 40
    assert report["is_test_fixture"] is True
    assert len(report["models"]) >= 2
    for m in report["models"]:
        assert 0.0 <= m["precision"] <= 1.0
        assert 0.0 <= m["recall"] <= 1.0
        assert 0.0 <= m["f1_score"] <= 1.0
        assert 0.0 <= m["false_negative_rate"] <= 1.0
        assert len(m["confusion_matrix"]) == 2
