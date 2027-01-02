from __future__ import annotations

import hashlib
import io
import logging
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from docx import Document
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ml.embeddings import compute_text_similarity
from app.models.entities import Application, Job, JobResumeMatch, Resume, User, utcnow
from app.security import ensure_within_directory, validate_resume_upload
from app.utils import INDIA_LOCATION_KEYWORDS, extract_skills, safe_json_dumps, safe_json_loads

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b")
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}|\+\d{1,3}[\s-]?\d{3}[\s-]?\d{3}[\s-]?\d{4}")
_LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?", re.IGNORECASE)
_GITHUB_RE = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_-]+/?", re.IGNORECASE)
_PORTFOLIO_RE = re.compile(r"https?://(?:www\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?:/[^\s|,)]*)?", re.IGNORECASE)
_CGPA_RE = re.compile(r"(?:CGPA|GPA|CPI)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?\s*(?:/\s*(?:10(?:\.0)?|4(?:\.0)?))?)", re.IGNORECASE)
_GRAD_YEAR_RE = re.compile(r"(?:20\d{2})\s*[–\-—to]+\s*(20\d{2})|(?:class of|batch|expected|graduat\w*)\s*[:\-]?\s*(20\d{2})", re.IGNORECASE)

# Broad, prioritized section header aliases (longer / more specific phrases first)
SECTION_HEADERS: dict[str, tuple[str, ...]] = {
    "summary": (
        "professional summary", "executive summary", "career objective", "objective",
        "summary", "profile", "about me", "career summary",
    ),
    "education": (
        "education", "academic background", "academic qualifications", "academics",
        "educational qualifications", "qualifications", "schooling",
    ),
    "internships": (
        "internship experience", "internships", "summer internships", "industrial training",
        "training & internships",
    ),
    "experience": (
        "professional experience", "work experience", "employment history",
        "relevant experience", "career history", "experience", "work history",
        "employment", "industry experience", "positions of responsibility",
    ),
    "projects": (
        "selected projects", "academic projects", "key projects", "personal projects",
        "major projects", "capstone projects", "technical projects", "projects",
    ),
    "skills": (
        "technical skills", "technical expertise", "skills & expertise",
        "core competencies", "skills and tools", "key skills", "skills",
        "technologies", "tools & technologies", "programming languages",
    ),
    "soft_skills": (
        "soft skills", "interpersonal skills", "behavioral skills", "core strengths",
    ),
    "certifications": (
        "certifications and licenses", "certifications", "certificates", "licenses",
        "courses & certifications", "training & certifications", "virtual experience",
        "industry simulations",
    ),
    "achievements": (
        "achievements", "honors & awards", "honors and awards", "awards",
        "honors", "accomplishments", "extracurricular", "activities",
    ),
    "research_papers": (
        "research papers", "publications", "research & publications", "papers",
        "conference papers", "journal articles",
    ),
    "languages": (
        "languages known", "spoken languages", "languages",
    ),
}

SOFT_SKILL_TERMS = [
    "communication", "teamwork", "leadership", "problem solving", "problem-solving",
    "adaptability", "time management", "critical thinking", "collaboration",
    "analytical thinking", "presentation", "stakeholder management", "attention to detail",
]

DEGREE_KEYWORDS = [
    "b.tech", "btech", "b.e", "b.sc", "bca", "mca", "m.tech", "mtech",
    "m.sc", "mba", "bba", "b.com", "bachelor", "master", "phd", "diploma",
]


def _normalize_spacing_for_skills(text: str) -> str:
    """Fix glued words produced by PDF extractors (e.g. 'DashboardPython', 'CGPA:8.52')."""
    fixed = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    fixed = re.sub(r"([:|/•])([A-Za-z0-9])", r"\1 \2", fixed)
    fixed = re.sub(r"([A-Za-z])\|([A-Za-z])", r"\1 | \2", fixed)
    return fixed


def _match_section_header(line: str) -> Optional[str]:
    """Match a line strictly as a standalone section heading (never matching body sentences)."""
    cleaned = re.sub(r"^[•\-–—*●▪\d.\s]+", "", line).strip()
    cleaned = re.sub(r"[:|\-–—_\s]+$", "", cleaned).strip()
    if not cleaned or len(cleaned) > 48:
        return None
    # Headings typically don't end with periods or contain long prose / emails
    if "@" in cleaned or cleaned.endswith(".") or "," in cleaned and len(cleaned) > 28:
        return None
    norm = re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z& ]", " ", cleaned).lower()).strip()
    if not norm:
        return None
    # Exact match first across all groups (prevents "soft skills" matching "skills" etc.)
    for sec, aliases in SECTION_HEADERS.items():
        if norm in aliases:
            return sec
    # Prefix match for compound headers like "experience (2024)" or "selected projects (ai)"
    if len(norm.split()) <= 4:
        for sec, aliases in SECTION_HEADERS.items():
            for alias in sorted(aliases, key=len, reverse=True):
                if norm == alias or (norm.startswith(alias + " ") and len(norm) <= len(alias) + 18):
                    return sec
    return None


def extract_text_from_resume_bytes(content: bytes, extension: str) -> str:
    if extension == ".pdf":
        # Check encryption explicitly with pypdf first for crisp user-facing error messages
        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted:
                raise ValueError("This PDF is password-protected. Please unlock it before uploading.")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not read PDF file (it may be corrupted): {type(exc).__name__}") from exc

        # Primary extraction: pdfplumber preserves column/row spacing much better on multi-column resumes
        text_parts: list[str] = []
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
                    if t.strip():
                        text_parts.append(t)
        except Exception as exc:
            logger.warning("pdfplumber failed, falling back to pypdf: %s", exc)

        joined = "\n".join(text_parts).strip()
        if len(joined) < 40:
            # Fallback to pypdf
            try:
                pages = [(p.extract_text() or "") for p in reader.pages]
                joined = "\n".join(pages).strip()
            except Exception:
                pass
        if not joined or len(joined.strip()) < 20:
            raise ValueError(
                "No selectable text was found in this PDF (it may be a scanned image). "
                "OCR is not configured on this server — please upload a text-based PDF or DOCX."
            )
        return joined

    if extension == ".docx":
        try:
            doc = Document(io.BytesIO(content))
        except Exception as exc:
            raise ValueError("Could not read DOCX file (it may be corrupted or not a valid Word document).") from exc
        lines = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    lines.append(row_text)
        out = "\n".join(lines).strip()
        if len(out) < 15:
            raise ValueError("The uploaded DOCX document contains insufficient readable text.")
        return out

    raise ValueError(f"Unsupported resume extension: {extension}")


def _extract_location(raw_lines: list[str]) -> Optional[str]:
    header = "\n".join(raw_lines[:8])
    # Common pattern: "City, India" or "City, State"
    m = re.search(
        r"\b([A-Z][a-zA-Z ]{2,22},\s*(?:India|Tamil Nadu|Karnataka|Maharashtra|Telangana|Andhra Pradesh|Kerala|Delhi|Gujarat|USA|UK|Remote))\b",
        header,
    )
    if m:
        return m.group(1).strip()
    low = header.lower()
    for kw in INDIA_LOCATION_KEYWORDS:
        if kw in ("ist", "apac"):
            continue
        if re.search(r"\b" + re.escape(kw) + r"\b", low):
            return f"{kw.title()}, India" if kw != "india" else "India"
    return None


def parse_resume_text(raw_text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]

    # Candidate name heuristic (used only as editable suggestion; greetings prefer confirmed user display name!)
    candidate_name: Optional[str] = None
    skip_words = {"resume", "cv", "curriculum vitae", "profile", "summary", "objective", "education"}
    for ln in lines[:5]:
        if "|" in ln or "@" in ln or "http" in ln.lower() or re.search(r"\d{3,}", ln):
            continue
        if ln.lower() in skip_words or len(ln) > 48:
            continue
        if _match_section_header(ln):
            continue
        if re.match(r"^[A-Za-z][A-Za-z .'-]{2,46}$", ln) and len(ln.split()) <= 4:
            # Convert ALL CAPS extracted names to clean Title Case suggestion
            candidate_name = ln.title() if ln.isupper() else ln
            break

    email_m = _EMAIL_RE.search(raw_text or "")
    phone_m = _PHONE_RE.search(raw_text or "")
    linkedin_m = _LINKEDIN_RE.search(raw_text or "")
    github_m = _GITHUB_RE.search(raw_text or "")
    portfolio_url: Optional[str] = None
    for pm in _PORTFOLIO_RE.finditer(raw_text or ""):
        cand = pm.group(0).rstrip(".,);")
        low = cand.lower()
        if "linkedin.com" in low or "github.com" in low or "gmail.com" in low or "schema.org" in low:
            continue
        portfolio_url = cand
        break

    sections: dict[str, list[str]] = {k: [] for k in SECTION_HEADERS}
    current_sec: Optional[str] = None
    for ln in lines:
        matched_sec = _match_section_header(ln)
        if matched_sec:
            current_sec = matched_sec
            continue
        if current_sec:
            cleaned = ln.lstrip("•-–—*●▪ ").strip()
            if cleaned:
                sections[current_sec].append(cleaned)

    # Extract University, Graduation Year, CGPA cleanly from education section (or raw text fallback)
    edu_blob = "\n".join(sections["education"]) if sections["education"] else (raw_text or "")[:1500]
    cgpa_m = _CGPA_RE.search(edu_blob) or _CGPA_RE.search(raw_text or "")
    grad_m = _GRAD_YEAR_RE.search(edu_blob)
    grad_year = (grad_m.group(1) or grad_m.group(2)) if grad_m else None

    university: Optional[str] = None
    for edu_ln in sections["education"]:
        if re.search(r"\b(university|institute|college|school of|vidyapeetham|iit|nit|iiit|bits)\b", edu_ln, re.IGNORECASE):
            university = re.sub(r"\s*20\d{2}\s*[–\-—]\s*20\d{2}.*$", "", edu_ln).strip()[:200]
            break

    # Extract technical skills with boundary cleanup for glued PDF tokens
    norm_for_skills = _normalize_spacing_for_skills(raw_text or "")
    skills = extract_skills(norm_for_skills)
    seen_low = {s.lower() for s in skills}
    for sline in sections["skills"][:12]:
        # Strip label prefixes like "Languages:" / "Tools:"
        body = re.sub(r"^[A-Za-z &/]{2,24}:\s*", "", sline)
        for part in re.split(r"[,|;/•]", body):
            tok = re.sub(r"\([^)]*\)", "", part).strip()
            if 2 <= len(tok) <= 30 and tok.lower() not in seen_low:
                if re.match(r"^[A-Za-z0-9+#._ -]+$", tok) and len(skills) < 50:
                    seen_low.add(tok.lower())
                    skills.append(tok)

    # Soft skills detection
    low_full = norm_for_skills.lower()
    soft_skills = [t for t in SOFT_SKILL_TERMS if t in low_full]
    for sline in sections["soft_skills"][:6]:
        for part in re.split(r"[,|;/•]", sline):
            tok = part.strip()
            if 2 <= len(tok) <= 30 and tok.lower() not in {x.lower() for x in soft_skills}:
                soft_skills.append(tok)

    # Languages
    languages: list[str] = []
    for lline in sections["languages"][:4]:
        for part in re.split(r"[,|;/•]", lline):
            tok = part.strip()
            if 2 <= len(tok) <= 28 and tok.lower() not in ("languages",):
                languages.append(tok)

    # Distinguish internships inside Experience when explicit
    exp_lines = sections["experience"][:28]
    intern_lines = list(sections["internships"][:18])
    if not intern_lines:
        for ln in exp_lines:
            if re.search(r"\bintern\b", ln, re.IGNORECASE) and len(intern_lines) < 10:
                intern_lines.append(ln)

    return {
        "candidate_name": candidate_name,
        "email": email_m.group(0).lower() if email_m else None,
        "phone": phone_m.group(0).strip() if phone_m else None,
        "location": _extract_location(lines),
        "linkedin_url": linkedin_m.group(0) if linkedin_m else None,
        "github_url": github_m.group(0) if github_m else None,
        "portfolio_url": portfolio_url,
        "university": university,
        "graduation_year": grad_year,
        "cgpa": cgpa_m.group(1).strip() if cgpa_m else None,
        "education": sections["education"][:14],
        "skills": skills,
        "soft_skills": soft_skills[:16],
        "experience": exp_lines,
        "internships": intern_lines,
        "projects": sections["projects"][:20],
        "certifications": sections["certifications"][:14],
        "achievements": sections["achievements"][:14],
        "research_papers": sections["research_papers"][:12],
        "languages": languages[:10],
    }


def preview_parse_resume_bytes(filename: str, content: bytes) -> dict[str, Any]:
    """Validate and parse resume without saving to DB — powers onboarding/upload review screen."""
    settings = get_settings()
    max_bytes = settings.max_resume_upload_mb * 1024 * 1024
    safe_name, ext = validate_resume_upload(filename, content, max_bytes)
    raw_text = extract_text_from_resume_bytes(content, ext)
    parsed = parse_resume_text(raw_text)
    return {
        "original_filename": safe_name,
        "file_extension": ext,
        "file_size_bytes": len(content),
        "text_length": len(raw_text),
        "parsed": parsed,
    }


def _apply_manual_overrides(parsed: dict[str, Any], overrides: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not overrides:
        return parsed
    out = dict(parsed)
    for k in ("candidate_name", "email", "phone", "location", "linkedin_url", "github_url", "portfolio_url", "university", "graduation_year", "cgpa"):
        if k in overrides and overrides[k] is not None:
            out[k] = str(overrides[k]).strip() or None
    for lk in ("education", "skills", "soft_skills", "experience", "internships", "projects", "certifications", "achievements", "research_papers", "languages"):
        if lk in overrides and isinstance(overrides[lk], list):
            out[lk] = [str(x).strip() for x in overrides[lk] if str(x).strip()]
    return out


def _trigger_user_recompute(db: Session, owner_user: Optional[User]) -> None:
    if not owner_user:
        return
    try:
        from app.services.matching import recompute_user_matches

        recompute_user_matches(db, owner_user)
    except Exception as exc:
        logger.warning("Post-resume match recomputation failed for user %s: %s", owner_user.id, exc)


def save_uploaded_resume(
    db: Session,
    *,
    filename: str,
    content: bytes,
    title: Optional[str] = None,
    category: str = "General",
    is_default: bool = False,
    set_active: bool = True,
    owner_user: Optional[User] = None,
    owner_user_id: Optional[int] = None,
    manual_overrides: Optional[dict[str, Any]] = None,
    is_test_fixture: bool = False,
) -> Resume:
    settings = get_settings()
    max_bytes = settings.max_resume_upload_mb * 1024 * 1024
    safe_name, ext = validate_resume_upload(filename, content, max_bytes)
    raw_text = extract_text_from_resume_bytes(content, ext)
    parsed = _apply_manual_overrides(parse_resume_text(raw_text), manual_overrides)

    uid = owner_user.id if owner_user else owner_user_id
    # Store under unique UUID name so re-uploading the same filename ALWAYS works cleanly
    stored_name = f"{uuid.uuid4().hex}{ext}"
    target = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / stored_name)
    target.write_bytes(content)

    # First resume for this user automatically becomes default & active
    existing_count = 0
    if uid is not None:
        existing_count = db.query(Resume).filter(Resume.owner_user_id == uid, Resume.is_active.is_(True)).count()
    make_default = bool(is_default or existing_count == 0)

    if make_default and uid is not None:
        db.query(Resume).filter(Resume.owner_user_id == uid).update({"is_default": False})
    elif make_default and uid is None:
        db.query(Resume).update({"is_default": False})

    resume = Resume(
        owner_user_id=uid,
        title=(title or Path(safe_name).stem.replace("_", " ").replace("-", " ").title())[:180],
        category=(category or "General")[:80],
        original_filename=safe_name,
        stored_filename=stored_name,
        file_extension=ext,
        file_size_bytes=len(content),
        sha256_hash=hashlib.sha256(content).hexdigest(),
        version=1,
        raw_text=raw_text[:60000],
        candidate_name=parsed["candidate_name"],
        email=parsed["email"],
        phone=parsed["phone"],
        location=parsed["location"],
        linkedin_url=parsed["linkedin_url"],
        github_url=parsed["github_url"],
        portfolio_url=parsed["portfolio_url"],
        university=parsed["university"],
        graduation_year=parsed["graduation_year"],
        cgpa=parsed["cgpa"],
        education_json=safe_json_dumps(parsed["education"]),
        skills_json=safe_json_dumps(parsed["skills"]),
        soft_skills_json=safe_json_dumps(parsed["soft_skills"]),
        experience_json=safe_json_dumps(parsed["experience"]),
        internships_json=safe_json_dumps(parsed["internships"]),
        projects_json=safe_json_dumps(parsed["projects"]),
        certifications_json=safe_json_dumps(parsed["certifications"]),
        achievements_json=safe_json_dumps(parsed["achievements"]),
        research_papers_json=safe_json_dumps(parsed["research_papers"]),
        languages_json=safe_json_dumps(parsed["languages"]),
        is_default=make_default,
        is_active=True,
        is_test_fixture=is_test_fixture,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    if owner_user and (set_active or not owner_user.active_resume_id):
        owner_user.active_resume_id = resume.id
        db.commit()
    _trigger_user_recompute(db, owner_user)
    return resume


def replace_resume_file(
    db: Session,
    *,
    resume: Resume,
    filename: str,
    content: bytes,
    owner_user: Optional[User] = None,
    category: Optional[str] = None,
    title: Optional[str] = None,
    manual_overrides: Optional[dict[str, Any]] = None,
) -> Resume:
    """Atomically replace a resume file — preserves original file & DB row if validation/parsing fails."""
    settings = get_settings()
    max_bytes = settings.max_resume_upload_mb * 1024 * 1024
    # Validate & parse BEFORE touching disk or DB row
    safe_name, ext = validate_resume_upload(filename, content, max_bytes)
    raw_text = extract_text_from_resume_bytes(content, ext)
    parsed = _apply_manual_overrides(parse_resume_text(raw_text), manual_overrides)

    new_stored = f"{uuid.uuid4().hex}{ext}"
    new_path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / new_stored)
    new_path.write_bytes(content)

    old_stored = resume.stored_filename
    old_orig = resume.original_filename
    try:
        # Preserve historical attachment filename snapshots on past applications referencing this resume
        db.query(Application).filter(
            Application.resume_id == resume.id,
            Application.resume_filename_snapshot.is_(None),
        ).update({"resume_filename_snapshot": old_orig})

        resume.original_filename = safe_name
        resume.stored_filename = new_stored
        resume.file_extension = ext
        resume.file_size_bytes = len(content)
        resume.sha256_hash = hashlib.sha256(content).hexdigest()
        resume.version = int(resume.version or 1) + 1
        resume.raw_text = raw_text[:60000]
        if title:
            resume.title = title.strip()[:180]
        if category:
            resume.category = category.strip()[:80]
        resume.candidate_name = parsed["candidate_name"]
        resume.email = parsed["email"]
        resume.phone = parsed["phone"]
        resume.location = parsed["location"]
        resume.linkedin_url = parsed["linkedin_url"]
        resume.github_url = parsed["github_url"]
        resume.portfolio_url = parsed["portfolio_url"]
        resume.university = parsed["university"]
        resume.graduation_year = parsed["graduation_year"]
        resume.cgpa = parsed["cgpa"]
        resume.education_json = safe_json_dumps(parsed["education"])
        resume.skills_json = safe_json_dumps(parsed["skills"])
        resume.soft_skills_json = safe_json_dumps(parsed["soft_skills"])
        resume.experience_json = safe_json_dumps(parsed["experience"])
        resume.internships_json = safe_json_dumps(parsed["internships"])
        resume.projects_json = safe_json_dumps(parsed["projects"])
        resume.certifications_json = safe_json_dumps(parsed["certifications"])
        resume.achievements_json = safe_json_dumps(parsed["achievements"])
        resume.research_papers_json = safe_json_dumps(parsed["research_papers"])
        resume.languages_json = safe_json_dumps(parsed["languages"])
        resume.updated_at = utcnow()
        db.commit()
        db.refresh(resume)
    except Exception:
        db.rollback()
        if new_path.exists():
            new_path.unlink(missing_ok=True)
        raise

    # Only delete old file if no application references it (preserves historical downloads)
    used_in_app = db.query(Application).filter(Application.resume_id == resume.id).first() is not None
    if not used_in_app and old_stored != new_stored:
        try:
            old_path = ensure_within_directory(settings.resumes_dir, settings.resumes_dir / old_stored)
            if old_path.exists():
                old_path.unlink()
        except Exception:
            pass

    if owner_user:
        # Invalidate old cached matches for this resume & recompute against active jobs
        from app.models.entities import UserJobMatch

        db.query(UserJobMatch).filter(UserJobMatch.user_id == owner_user.id, UserJobMatch.resume_id == resume.id).delete()
        db.commit()
        owner_user.active_resume_id = resume.id
        db.commit()
        _trigger_user_recompute(db, owner_user)
    return resume


def compute_job_resume_match(db: Session, job: Job, resume: Resume) -> JobResumeMatch:
    """Legacy per-job/resume compatibility scorer (preserved for existing unit tests)."""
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
    skills_score = round((len(matching) / len(job_skills)) * 100.0, 1) if job_skills else round(min(100.0, semantic_score * 0.9), 1)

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

    overall = round(max(0.0, min(100.0, 0.35 * semantic_score + 0.40 * skills_score + 0.12 * education_score + 0.13 * eligibility_score)), 1)
    explanation = (
        f"Overall {overall:.1f}/100 ({engine_name}): "
        f"matched {len(matching)}/{max(len(job_skills), 1)} detected skills, "
        f"semantic similarity {semantic_score:.1f}%, education {education_score:.0f}%, eligibility {eligibility_score:.0f}%."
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


def recommend_best_resume(db: Session, job: Job, owner_user_id: Optional[int] = None) -> list[JobResumeMatch]:
    q = db.query(Resume).filter(Resume.is_active.is_(True))
    if owner_user_id is not None:
        q = q.filter(Resume.owner_user_id == owner_user_id)
    resumes = q.all()
    if not resumes:
        return []
    matches = [compute_job_resume_match(db, job, r) for r in resumes]
    matches.sort(key=lambda m: m.overall_score, reverse=True)
    for idx, m in enumerate(matches):
        m.is_recommended = idx == 0
    db.commit()
    return matches


def serialize_resume(r: Resume, active_resume_id: Optional[int] = None) -> dict[str, Any]:
    return {
        "id": r.id,
        "title": r.title,
        "category": r.category,
        "original_filename": r.original_filename,
        "file_extension": r.file_extension,
        "file_size_bytes": r.file_size_bytes,
        "version": int(r.version or 1),
        "candidate_name": r.candidate_name,
        "email": r.email,
        "phone": r.phone,
        "location": r.location,
        "linkedin_url": r.linkedin_url,
        "github_url": r.github_url,
        "portfolio_url": r.portfolio_url,
        "university": r.university,
        "graduation_year": r.graduation_year,
        "cgpa": r.cgpa,
        "education": safe_json_loads(r.education_json, []),
        "skills": safe_json_loads(r.skills_json, []),
        "soft_skills": safe_json_loads(r.soft_skills_json, []),
        "experience": safe_json_loads(r.experience_json, []),
        "internships": safe_json_loads(r.internships_json, []),
        "projects": safe_json_loads(r.projects_json, []),
        "certifications": safe_json_loads(r.certifications_json, []),
        "achievements": safe_json_loads(r.achievements_json, []),
        "research_papers": safe_json_loads(r.research_papers_json, []),
        "languages": safe_json_loads(r.languages_json, []),
        "is_default": r.is_default,
        "is_active_selected": bool(active_resume_id and r.id == active_resume_id),
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }
