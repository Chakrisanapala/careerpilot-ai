from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

from app.main import app
from app.models.entities import GmailAccount, Job, Resume, User, utcnow
from app.services.auth_service import hash_password, reset_rate_limits
from app.services.resume_service import parse_resume_text
from app.utils import detect_experience_level, infer_job_type, safe_json_dumps


def _make_docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for ln in lines:
        doc.add_paragraph(ln)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _register_and_client(email: str, name: str, password: str = "ValidPass!2027") -> TestClient:
    tc = TestClient(app)
    r = tc.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password, "confirm_password": password},
    )
    assert r.status_code == 200, r.text
    csrf = r.json()["csrf_token"]
    tc.headers.update({"X-CSRF-Token": csrf})
    return tc


def _seed_catalog_jobs(db):
    jobs = [
        Job(
            dedup_hash="h-da-1",
            source_name="remotive",
            source_url="https://example.test/da-intern",
            title="Data Analyst Intern",
            company="AnalyticsCo",
            domain="Data & AI",
            job_type="internship",
            work_mode="remote",
            location="Remote India",
            location_scope="india_remote",
            experience_level="internship",
            is_senior_role=False,
            is_paid=True,
            description_text="Looking for a Data Analyst Intern skilled in Python, SQL, Excel, and Power BI.",
            skills_json=safe_json_dumps(["python", "sql", "excel", "power bi"]),
            posted_at=utcnow(),
            discovered_at=utcnow(),
            is_active=True,
            is_test_fixture=False,
        ),
        Job(
            dedup_hash="h-fe-1",
            source_name="arbeitnow",
            source_url="https://example.test/fe-dev",
            title="Frontend Developer",
            company="WebCraft",
            domain="Software Engineering",
            job_type="fresher",
            work_mode="onsite",
            location="Bengaluru, India",
            location_scope="india",
            experience_level="fresher",
            is_senior_role=False,
            is_paid=True,
            description_text="Build responsive web apps with React, JavaScript, HTML, and CSS in Bengaluru.",
            skills_json=safe_json_dumps(["react", "javascript", "html", "css"]),
            posted_at=utcnow(),
            discovered_at=utcnow(),
            is_active=True,
            is_test_fixture=False,
        ),
        Job(
            dedup_hash="h-me-1",
            source_name="lever",
            source_url="https://example.test/mech-intern",
            title="Mechanical Engineering Intern",
            company="TorqueLabs",
            domain="Core Engineering",
            job_type="internship",
            work_mode="onsite",
            location="Chennai, India",
            location_scope="india",
            experience_level="internship",
            is_senior_role=False,
            is_paid=True,
            description_text="Mechanical design internship using AutoCAD and SolidWorks for CAD assemblies.",
            skills_json=safe_json_dumps(["autocad", "solidworks", "cad"]),
            posted_at=utcnow(),
            discovered_at=utcnow(),
            is_active=True,
            is_test_fixture=False,
        ),
        Job(
            dedup_hash="h-sr-1",
            source_name="remoteok",
            source_url="https://example.test/sr-dir",
            title="Senior Principal Director of Data Engineering",
            company="MegaCorp",
            domain="Data & AI",
            job_type="full_time",
            work_mode="remote",
            location="Remote",
            location_scope="global_remote",
            experience_level="senior",
            is_senior_role=True,
            is_paid=True,
            description_text="10+ years leading distributed data platforms with Python and SQL.",
            skills_json=safe_json_dumps(["python", "sql"]),
            posted_at=utcnow(),
            discovered_at=utcnow(),
            is_active=True,
            is_test_fixture=False,
        ),
    ]
    db.add_all(jobs)
    db.commit()
    return jobs


def test_unauthenticated_routes_rejected(anon_client):
    for ep in ("/api/v1/dashboard", "/api/v1/jobs", "/api/v1/resumes", "/api/v1/applications", "/api/v1/copilot/brief", "/api/v1/settings", "/api/v1/gmail/status"):
        assert anon_client.get(ep).status_code == 401, f"{ep} must require auth"
    assert anon_client.get("/api/v1/health").status_code == 200
    assert anon_client.get("/api/v1/auth/config").status_code == 200


def test_auth_lifecycle_argon2_csrf_and_logout(anon_client, db_session):
    reset_rate_limits()
    # Weak password rejected
    weak = anon_client.post("/api/v1/auth/register", json={"full_name": "Weak", "email": "w@example.com", "password": "abc", "confirm_password": "abc"})
    assert weak.status_code in (400, 422)

    # Register honestly reports unconfigured SMTP
    reg = anon_client.post("/api/v1/auth/register", json={"full_name": "Asha Rao", "email": "asha@example.com", "password": "StrongPassword!123", "confirm_password": "StrongPassword!123"})
    assert reg.status_code == 200
    body = reg.json()
    assert body["email_delivery_status"] == "configuration_required"
    assert body["user"]["is_email_verified"] is False
    csrf = body["csrf_token"]

    # Password stored as Argon2id hash (never plaintext)
    u = db_session.query(User).filter(User.email == "asha@example.com").first()
    assert u.password_hash.startswith("$argon2id$")
    assert "StrongPassword!123" not in u.password_hash

    # Missing CSRF rejected on state-changing endpoint
    no_csrf = anon_client.put("/api/v1/auth/profile", json={"profile": {"display_name": "Evil"}})
    assert no_csrf.status_code == 403

    # Valid CSRF succeeds & persists across GET /me
    ok_prof = anon_client.put("/api/v1/auth/profile", json={"profile": {"display_name": "Asha"}}, headers={"X-CSRF-Token": csrf})
    assert ok_prof.status_code == 200
    assert anon_client.get("/api/v1/auth/me").json()["user"]["display_name"] == "Asha"

    # Logout invalidates session
    anon_client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert anon_client.get("/api/v1/auth/me").status_code == 401

    # Invalid login rejected with 401
    bad = anon_client.post("/api/v1/auth/login", json={"email": "asha@example.com", "password": "WrongPassword!"})
    assert bad.status_code == 401

    # Valid login works
    good = anon_client.post("/api/v1/auth/login", json={"email": "asha@example.com", "password": "StrongPassword!123"})
    assert good.status_code == 200
    assert anon_client.get("/api/v1/auth/me").status_code == 200


def test_resume_parser_experience_vs_education_and_seniority_guards():
    sample = """SANAPALA CHAKRADHAR
Visakhapatnam, India | chakri@example.test | +91 98765 43210
EDUCATION
Amrita Vishwa Vidyapeetham 2024 – 2028
B.Tech – Artificial Intelligence and Data Science
CGPA: 8.63/10.0
PROFESSIONAL EXPERIENCE
AI/ML Intern – Vrittify AI
Built educational analytics workflows using Python and SQL.
SELECTED PROJECTS
Retail Sales Dashboard | Python, Pandas, Plotly, Excel
"""
    parsed = parse_resume_text(sample)
    assert parsed["graduation_year"] == "2028"
    assert "8.63/10.0" in (parsed["cgpa"] or "")
    assert any("Vrittify" in ln for ln in parsed["experience"]), f"Experience leaked: {parsed}"
    assert not any("PROFESSIONAL EXPERIENCE" in ln for ln in parsed["education"])
    assert any("Retail Sales Dashboard" in ln for ln in parsed["projects"])
    assert "python" in [s.lower() for s in parsed["skills"]]

    # Guard against "internal" triggering "internship"
    assert infer_job_type("Internal Communications Specialist", "Manage internal comms") != "internship"
    lvl, is_sr = detect_experience_level("Senior Principal Director of Data", "10+ years experience")
    assert is_sr is True and lvl == "senior"


def test_three_users_strict_isolation_and_personalized_matching(anon_client, db_session, tmp_path: Path, monkeypatch):
    from app.config import get_settings

    reset_rate_limits()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GMAIL_DRY_RUN", "true")
    get_settings.cache_clear()

    jobs = _seed_catalog_jobs(db_session)
    da_job, fe_job, me_job, sr_job = jobs

    # Legacy locked data must NEVER leak to first registered user
    legacy = User(email="legacy-owner@local.invalid", full_name="Legacy", password_hash="!LOCKED!", role="legacy_locked", is_active=False)
    db_session.add(legacy)
    db_session.flush()
    db_session.add(Resume(owner_user_id=legacy.id, title="Legacy Secret Resume", category="General", original_filename="secret.pdf", stored_filename="secret.pdf", file_extension=".pdf", file_size_bytes=10, sha256_hash="0" * 64, raw_text="secret", is_default=True))
    db_session.add(GmailAccount(owner_user_id=legacy.id, email="legacy-owner@gmail.test", is_active=True))
    db_session.commit()

    # Empty new user A sees ZERO resumes, ZERO matched jobs, ZERO legacy Gmail
    client_a = _register_and_client("usera@example.com", "User A Data")
    assert client_a.get("/api/v1/resumes").json()["items"] == []
    assert client_a.get("/api/v1/gmail/status").json()["connected"] is False
    brief_empty = client_a.get("/api/v1/copilot/brief").json()
    assert brief_empty["metrics"]["matched_jobs"] == 0
    assert brief_empty["metrics"]["total_external_jobs"] == 4

    # Configure User A (Data Analyst), User B (Frontend Dev), User C (Mechanical Eng)
    client_a.put("/api/v1/auth/profile", json={"profile": {"preferred_domains": ["Data & AI"], "preferred_roles": ["Data Analyst"], "preferred_work_modes": ["remote"], "preferred_job_types": ["internship"], "preferred_locations": ["India"], "exclude_senior": True}})
    da_docx = _make_docx_bytes(["User A Data", "SKILLS", "Python, SQL, Excel, Power BI, Pandas", "EDUCATION", "B.Tech AI 2028"])
    res_a = client_a.post("/api/v1/resumes/upload", files={"file": ("resume.docx", da_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"title": "DA Resume", "category": "Data Analyst"})
    assert res_a.status_code == 200
    res_a_id = res_a.json()["id"]

    client_b = _register_and_client("userb@example.com", "User B Frontend")
    client_b.put("/api/v1/auth/profile", json={"profile": {"preferred_domains": ["Software Engineering"], "preferred_roles": ["Frontend Developer"], "preferred_work_modes": ["onsite", "hybrid"], "preferred_job_types": ["fresher", "full_time"], "preferred_locations": ["Bengaluru"], "exclude_senior": True}})
    fe_docx = _make_docx_bytes(["User B Frontend", "SKILLS", "React, JavaScript, HTML, CSS", "EDUCATION", "B.Tech CSE 2027"])
    res_b = client_b.post("/api/v1/resumes/upload", files={"file": ("resume.docx", fe_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"title": "FE Resume", "category": "Software Developer"})
    assert res_b.status_code == 200

    client_c = _register_and_client("userc@example.com", "User C Mechanical")
    client_c.put("/api/v1/auth/profile", json={"profile": {"preferred_domains": ["Core Engineering"], "preferred_roles": ["Mechanical Engineer"], "preferred_work_modes": ["onsite"], "preferred_job_types": ["internship"], "preferred_locations": ["Chennai"], "exclude_senior": True}})
    me_docx = _make_docx_bytes(["User C Mech", "SKILLS", "AutoCAD, SolidWorks, CAD", "EDUCATION", "B.Tech Mechanical 2028"])
    res_c = client_c.post("/api/v1/resumes/upload", files={"file": ("resume.docx", me_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"title": "ME Resume", "category": "General"})
    assert res_c.status_code == 200

    # Top matched job MUST differ per user, and senior role must NOT be top pick!
    top_a = client_a.get("/api/v1/copilot/brief").json()["best_opportunities"][0]
    top_b = client_b.get("/api/v1/copilot/brief").json()["best_opportunities"][0]
    top_c = client_c.get("/api/v1/copilot/brief").json()["best_opportunities"][0]
    assert top_a["id"] == da_job.id
    assert top_b["id"] == fe_job.id
    assert top_c["id"] == me_job.id
    assert all(x["id"] != sr_job.id for x in client_a.get("/api/v1/copilot/brief").json()["best_opportunities"])

    # Cross-user resume access strictly blocked (404)
    assert client_b.get(f"/api/v1/resumes/{res_a_id}").status_code == 404
    assert client_b.delete(f"/api/v1/resumes/{res_a_id}").status_code == 404

    # Saved jobs & applications strictly isolated
    client_a.post(f"/api/v1/copilot/saved-jobs/{da_job.id}?save=true")
    assert client_a.get("/api/v1/copilot/saved-jobs").json()["ids"] == [da_job.id]
    assert client_b.get("/api/v1/copilot/saved-jobs").json()["ids"] == []

    # Same-filename upload & replacement + failed replace rollback preservation
    dup_upload = client_a.post("/api/v1/resumes/upload", files={"file": ("resume.docx", da_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"title": "DA v2", "category": "Data Analyst"})
    assert dup_upload.status_code == 200

    # Failed replacement (corrupt PDF bytes) preserves original resume intact!
    bad_rep = client_a.put(f"/api/v1/resumes/{res_a_id}/replace", files={"file": ("broken.pdf", b"not a real pdf", "application/pdf")})
    assert bad_rep.status_code == 400
    still_ok = client_a.get(f"/api/v1/resumes/{res_a_id}").json()
    assert still_ok["version"] == 1
    assert "python" in [s.lower() for s in still_ok["skills"]]

    # Valid replacement switching User A to Frontend skills recalculates recommendations!
    rep_ok = client_a.put(f"/api/v1/resumes/{res_a_id}/replace", files={"file": ("resume.docx", fe_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"title": "Switched Resume", "category": "Software Developer"})
    assert rep_ok.status_code == 200
    assert rep_ok.json()["version"] == 2
    client_a.put("/api/v1/auth/profile", json={"profile": {"preferred_domains": ["Software Engineering"], "preferred_roles": ["Frontend Developer"]}})
    assert client_a.get("/api/v1/copilot/brief").json()["best_opportunities"][0]["id"] == fe_job.id

    get_settings.cache_clear()
