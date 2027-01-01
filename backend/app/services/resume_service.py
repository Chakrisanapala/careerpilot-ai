from __future__ import annotations

import hashlib
import io
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from docx import Document
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ml.embeddings import compute_text_similarity
from app.models.entities import Job, JobResumeMatch, Resume, utcnow
from app.security import ensure_within_directory, validate_resume_upload
from app.utils import extract_skills, safe_json_dumps, safe_json_loads

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b")
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}|\+\d{1,3}[\s-]?\d{3}[\s-]?\d{3}[\s-]?\d{4}")
_LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?", re.IGNORECASE)
_GITHUB_RE = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_-]+/?", re.IGNORECASE)

SECTION_HEADERS = {
    "education": ("education", "academic", "qualifications"),
    "experience": ("experience", "work history", "employment", "internships"),
    "projects": ("projects", "key projects", "academic projects"),
    "certifications": ("certifications", "certificates", "licenses"),
    "achievements": ("achievements", "awards", "honors", "accomplishments"),
    "skills": ("skills", "technical skills", "core competencies", "technologies"),
}

DEGREE_KEYWORDS = ["b.tech", "btech", "b.e", "b.sc", "bca", "mca", "m.tech", "mtech", "m.sc", "mba", "bba", "b.com", "bachelor", "master", "phd", "diploma"]


def extract_text_from_resume_bytes(content: bytes, extension: str) -> str:
    if extension == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [(page.extract_text() or "") for page in reader.pages]
        return "\n".join(pages).strip()
    if extension == ".docx":
        doc = Document(io.BytesIO(content))
        lines = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    lines.append(row_text)
        return "\n".join(lines).strip()
    raise ValueError(f"Unsupported resume extension: {extension}")


def parse_resume_text(raw_text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    # Heuristic candidate name: first short alphabetic line not containing email/phone/header words
    candidate_name: Optional[str] = None
    skip_words = {"resume", "cv", "curriculum vitae", "profile", "summary"}
    for ln in lines[:5]:
        if len(ln) <= 60 and "@" not in ln and not re.search(r"\d{4,}", ln) and ln.lower() not in skip_words:
            if re.match(r"^[A-Za-z][A-Za-z .'-]{1,58}$", ln):
                candidate_name = ln
                break

    email_m = _EMAIL_RE.search(raw_text or "")
    phone_m = _PHONE_RE.search(raw_text or "")
    linkedin_m = _LINKEDIN_RE.search(raw_text or "")
    github_m = _GITHUB_RE.search(raw_text or "")

    sections: dict[str, list[str]] = {k: [] for k in SECTION_HEADERS}
    current_sec: Optional[str] = None
    for ln in lines:
        norm = re.sub(r"[^a-z ]", "", ln.lower()).strip()
        matched_sec = None
        if len(norm) <= 32:
            for sec, aliases in SECTION_HEADERS.items():
                if norm in aliases or any(norm.startswith(a) and len(norm) <= len(a) + 4 for a in aliases):
                    matched_sec = sec
                    break
        if matched_sec:
            current_sec = matched_sec
            continue
        if current_sec:
            cleaned = ln.lstrip("•-–*●▪ ").strip()
            if cleaned:
                sections[current_sec].append(cleaned)

    skills = extract_skills(raw_text or "")
    # Also grab explicit short tokens from skills section if concise
    for sline in sections["skills"][:8]:
        for part in re.split(r"[,|;/•]", sline):
            tok = part.strip()
            if 1 < len(tok) <= 28 and tok.lower() not in {s.lower() for s in skills}:
                if re.match(r"^[A-Za-z0-9+#._ -]+$", tok) and len(skills) < 40:
                    skills.append(tok)

    return {
        "candidate_name": candidate_name,
        "email": email_m.group(0).lower() if email_m else None,
        "phone": phone_m.group(0).strip() if phone_m else None,
        "linkedin_url": linkedin_m.group(0) if linkedin_m else None,
        "github_url": github_m.group(0) if github_m else None,
        "education": sections["education"][:12],
        "skills": skills,
        "experience": sections["experience"][:20],
        "projects": sections["projects"][:16],
        "certifications": sections["certifications"][:12],
        "achievements": sections["achievements"][:12],
    }


def save_uploaded_resume(
    db: Session,
    *,
    filename: str,
    content: bytes,
    title: Optional[str] = None,
    category: str = "General",
    is_default: bool = False,
) -> Resume:
    settings = get_settings()
    max_bytes = settings.max_resume_upload_mb * 1024 * 1024
    safe_name, ext = validate_resume_upload(filename, content, max_bytes)
    raw_text = extract_text_from_resume_bytes(content, ext)
    if not raw_text:
        raise ValueError("Could not extract readable text from the uploaded resume file.")
    parsed = parse_resume_text(raw_text)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / stored_name)
    target.write_bytes(content)

    if is_default:
        db.query(Resume).update({"is_default": False})

    resume = Resume(
        title=(title or Path(safe_name).stem.replace("_", " ").title())[:180],
        category=(category or "General")[:80],
        original_filename=safe_name,
        stored_filename=stored_name,
        file_extension=ext,
        file_size_bytes=len(content),
        sha256_hash=hashlib.sha256(content).hexdigest(),
        raw_text=raw_text[:60000],
        candidate_name=parsed["candidate_name"],
        email=parsed["email"],
        phone=parsed["phone"],
        linkedin_url=parsed["linkedin_url"],
        github_url=parsed["github_url"],
        education_json=safe_json_dumps(parsed["education"]),
        skills_json=safe_json_dumps(parsed["skills"]),
        experience_json=safe_json_dumps(parsed["experience"]),
        projects_json=safe_json_dumps(parsed["projects"]),
        certifications_json=safe_json_dumps(parsed["certifications"]),
        achievements_json=safe_json_dumps(parsed["achievements"]),
        is_default=is_default,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return resume


def compute_job_resume_match(db: Session, job: Job, resume: Resume) -> JobResumeMatch:
    """Compute explainable resume-to-job match score."""
    job_text = f"{job.title}\n{job.domain}\n{job.description_text}"
    sim_01, engine_name = compute_text_similarity(resume.raw_text, job_text)
    semantic_score = round(sim_01 * 100.0, 1)

    resume_skills = {s.lower(): s for s in safe_json_loads(resume.skills_json, [])}
    job_skills_raw = safe_json_loads(job.skills_json, [])
    if not job_skills_raw:
        job_skills_raw = extract_skills(job_text)
    job_skills = {s.lower(): s for s in job_skills_raw}

    matching = [orig for low, orig in job_skills.items() if low in resume_skills]
    missing = [orig for low, orig in job_skills.items() if low not in resume_skills]
    if job_skills:
        skills_score = round((len(matching) / len(job_skills)) * 100.0, 1)
    else:
        skills_score = round(min(100.0, semantic_score * 0.9), 1)

    # Education & eligibility heuristics
    concerns: list[str] = []
    edu_text = " ".join(safe_json_loads(resume.education_json, [])).lower() + " " + resume.raw_text.lower()
    job_low = job_text.lower()
    education_score = 75.0
    required_degrees = [kw for kw in DEGREE_KEYWORDS if kw in job_low]
    if required_degrees:
        if any(kw in edu_text for kw in required_degrees):
            education_score = 95.0
        else:
            education_score = 50.0
            concerns.append(f"Posting mentions education requirement ({', '.join(required_degrees[:3])}) not explicitly found in resume text.")

    eligibility_score = 85.0
    exp_match = re.search(r"(\d+)\s*\+?\s*years?\s+(?:of\s+)?experience", job_low)
    if exp_match:
        yrs = int(exp_match.group(1))
        if yrs >= 3:
            eligibility_score = 45.0
            concerns.append(f"Role requests {yrs}+ years of experience; verify suitability for fresher/intern profile.")
        elif yrs == 2:
            eligibility_score = 68.0
            concerns.append("Role prefers ~2 years of experience; highlight projects and internships.")
    if job.location_scope == "other":
        eligibility_score = min(eligibility_score, 60.0)
        concerns.append(f"Location '{job.location}' may restrict India-based candidates; check work-authorization terms.")

    overall = round(
        max(0.0, min(100.0, 0.35 * semantic_score + 0.40 * skills_score + 0.12 * education_score + 0.13 * eligibility_score)),
        1,
    )
    explanation = (
        f"Overall {overall:.1f}/100 ({engine_name}): "
        f"matched {len(matching)}/{max(len(job_skills), 1)} detected skills, "
        f"semantic similarity {semantic_score:.1f}%, "
        f"education {education_score:.0f}%, eligibility {eligibility_score:.0f}%."
    )

    existing = (
        db.query(JobResumeMatch)
        .filter(JobResumeMatch.job_id == job.id, JobResumeMatch.resume_id == resume.id)
        .first()
    )
    if existing:
        existing.overall_score = overall
        existing.semantic_score = semantic_score
        existing.skills_score = skills_score
        existing.education_score = education_score
        existing.eligibility_score = eligibility_score
        existing.scoring_engine = engine_name
        existing.matching_skills_json = safe_json_dumps(matching)
        existing.missing_skills_json = safe_json_dumps(missing)
        existing.eligibility_concerns_json = safe_json_dumps(concerns)
        existing.explanation = explanation
        existing.computed_at = utcnow()
        match_obj = existing
    else:
        match_obj = JobResumeMatch(
            job_id=job.id,
            resume_id=resume.id,
            overall_score=overall,
            semantic_score=semantic_score,
            skills_score=skills_score,
            education_score=education_score,
            eligibility_score=eligibility_score,
            scoring_engine=engine_name,
            matching_skills_json=safe_json_dumps(matching),
            missing_skills_json=safe_json_dumps(missing),
            eligibility_concerns_json=safe_json_dumps(concerns),
            explanation=explanation,
            computed_at=utcnow(),
        )
        db.add(match_obj)
    db.flush()
    return match_obj


def recommend_best_resume(db: Session, job: Job) -> list[JobResumeMatch]:
    resumes = db.query(Resume).all()
    if not resumes:
        return []
    matches = [compute_job_resume_match(db, job, r) for r in resumes]
    matches.sort(key=lambda m: m.overall_score, reverse=True)
    for idx, m in enumerate(matches):
        m.is_recommended = idx == 0
    db.commit()
    return matches


def serialize_resume(r: Resume) -> dict[str, Any]:
    return {
        "id": r.id,
        "title": r.title,
        "category": r.category,
        "original_filename": r.original_filename,
        "file_extension": r.file_extension,
        "file_size_bytes": r.file_size_bytes,
        "candidate_name": r.candidate_name,
        "email": r.email,
        "phone": r.phone,
        "location": r.location,
        "linkedin_url": r.linkedin_url,
        "github_url": r.github_url,
        "education": safe_json_loads(r.education_json, []),
        "skills": safe_json_loads(r.skills_json, []),
        "experience": safe_json_loads(r.experience_json, []),
        "projects": safe_json_loads(r.projects_json, []),
        "certifications": safe_json_loads(r.certifications_json, []),
        "achievements": safe_json_loads(r.achievements_json, []),
        "is_default": r.is_default,
        "created_at": r.created_at,
    }
