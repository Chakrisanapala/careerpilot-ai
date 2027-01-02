from __future__ import annotations

import io

from docx import Document

from app.integrations.base import DiscoveredJobPayload
from app.services.job_discovery import upsert_discovered_job
from app.services.resume_service import save_uploaded_resume


def _docx(lines: list[str]) -> bytes:
    d = Document()
    for ln in lines:
        d.add_paragraph(ln)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def test_nl_search_parser(client):
    r = client.post(
        "/api/v1/copilot/nl-search",
        json={"query": "Find paid remote data analyst internships in India posted within the last 48 hours that accept third-year students."},
    )
    assert r.status_code == 200
    f = r.json()["parsed_filters"]
    assert f["job_type"] == "internship"
    assert f["work_mode"] == "remote"
    assert f["paid"] == "paid"
    assert f["posted_within_days"] == 3
    assert any("student" in n.lower() for n in r.json()["notes"])


def test_passport_proof_readiness_compare_whatif_quality_and_assistant(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    from app.models.entities import User

    owner = db_session.query(User).filter(User.email == "test-owner@example.com").first()
    resume = save_uploaded_resume(
        db_session,
        filename="chak_test.docx",
        content=_docx([
            "Candidate Test",
            "Education",
            "B.Tech AI and Data Science, 2028",
            "Skills",
            "Python, SQL, Pandas",
            "Projects",
            "Built sales analytics pipeline using Python and Pandas.",
        ]),
        title="Data Resume",
        category="Data & AI",
        is_default=True,
        owner_user=owner,
    )

    j1, _ = upsert_discovered_job(
        db_session,
        DiscoveredJobPayload(
            source_name="greenhouse",
            source_url="https://boards.greenhouse.io/dataco/jobs/1",
            company_website="https://dataco.example",
            title="Data Analyst Intern",
            company="DataCo",
            location="Bengaluru, India",
            work_mode="remote",
            is_paid=True,
            salary_text="INR 25000/month",
            salary_max=25000.0,
            description_text="Looking for Python, SQL, Power BI, and Excel skills. Apply on portal.",
        ),
        auto_verify=True,
        perform_dns=False,
    )
    j2, _ = upsert_discovered_job(
        db_session,
        DiscoveredJobPayload(
            source_name="manual_import",
            source_url="http://bit.ly/fake-intern",
            title="Urgent Fee Scam Job",
            company="TCS",
            location="India",
            description_text="Pay registration fee Rs 1000 and contact on WhatsApp only. hr@mailinator.com",
        ),
        auto_verify=True,
        perform_dns=False,
    )
    db_session.commit()

    # Brief strictly separates external jobs (2) from user-relevant matched jobs (1: DataCo, excluding Scam Job)
    brief = client.get("/api/v1/copilot/brief")
    assert brief.status_code == 200
    assert brief.json()["metrics"]["total_external_jobs"] == 2
    assert brief.json()["metrics"]["matched_jobs"] == 1
    assert brief.json()["metrics"]["suspicious_blocked"] == 1

    # Opportunity Passport
    pp = client.get(f"/api/v1/copilot/passport/{j1.id}")
    assert pp.status_code == 200
    assert "could_not_verify" in pp.json()
    assert "does NOT prove fraud" in pp.json()["missing_evidence_disclaimer"]

    # Proof of Fit (grounded — python proven in project, power bi missing!)
    pof = client.get(f"/api/v1/copilot/proof-of-fit/{j1.id}?resume_id={resume.id}")
    assert pof.status_code == 200
    statuses = {row["requirement"].lower(): row["status"] for row in pof.json()["rows"]}
    assert statuses["python"] == "proven_in_project"
    assert statuses["power bi"] == "missing"

    # Readiness blocks scam job & evaluates clean job
    r_scam = client.get(f"/api/v1/copilot/readiness/{j2.id}")
    assert r_scam.json()["outcome"] == "APPLICATION BLOCKED"

    r_good = client.get(f"/api/v1/copilot/readiness/{j1.id}?resume_id={resume.id}&subject=App&body=Short")
    assert r_good.status_code == 200
    assert r_good.json()["outcome"] in ("NEEDS ATTENTION", "READY TO REVIEW")

    # Compare studio
    cmp_res = client.post("/api/v1/copilot/compare", json={"job_ids": [j1.id, j2.id], "priorities": {"authenticity": 2.0}})
    assert cmp_res.status_code == 200
    assert cmp_res.json()["recommended"]["job_id"] == j1.id

    # What-If simulator
    wif = client.post(
        "/api/v1/copilot/what-if",
        json={"added_skills": ["Power BI", "Excel"], "allow_onsite_locations": ["Bengaluru"], "include_unpaid": False, "resume_id": resume.id},
    )
    assert wif.status_code == 200
    assert "Hypothetical" in wif.json()["hypothetical_disclaimer"]
    assert wif.json()["avg_skill_compat_after"] >= wif.json()["avg_skill_compat_before"]

    # Email quality checker catches missing attachment & generic phrasing
    eq = client.post(
        "/api/v1/copilot/email-quality",
        json={"subject": "Application", "body": "To whom it may concern, I am a hardworking and dedicated student.", "company": "DataCo", "job_title": "Data Analyst Intern", "has_attachment": False, "recipient_email": ""},
    )
    assert eq.status_code == 200
    assert eq.json()["ready"] is False
    codes = {i["code"] for i in eq.json()["issues"]}
    assert "missing_attachment" in codes and "generic_phrase" in codes

    # Grounded Assistant
    a1 = client.post("/api/v1/copilot/assistant", json={"prompt": "Why was this company flagged?"})
    assert a1.status_code == 200
    assert "TCS" in a1.json()["reply"]

    # Profile CRUD (never permanently hardcoded)
    prof_put = client.put("/api/v1/copilot/profile", json={"profile": {"name": "Test User", "graduation_year": "2028", "onboarding_completed": True}})
    assert prof_put.status_code == 200
    assert client.get("/api/v1/copilot/profile").json()["name"] == "Test User"
    get_settings.cache_clear()
