from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "fbclid",
    "gclid",
    "trk",
    "gh_src",
}

INDIA_LOCATION_KEYWORDS = [
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "mumbai",
    "navi mumbai",
    "thane",
    "delhi",
    "new delhi",
    "ncr",
    "gurgaon",
    "gurugram",
    "noida",
    "chennai",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "chandigarh",
    "indore",
    "kochi",
    "cochin",
    "thiruvananthapuram",
    "trivandrum",
    "coimbatore",
    "nagpur",
    "bhubaneswar",
    "lucknow",
    "surat",
    "vadodara",
    "visakhapatnam",
    "vizag",
    "mysuru",
    "mysore",
    "mangalore",
    "mangaluru",
    "mohali",
    "patna",
    "bhopal",
    "dehradun",
    "guwahati",
    "kanpur",
    "nashik",
    "rajkot",
    "madurai",
    "vijayawada",
    "gandhinagar",
    "faridabad",
    "ghaziabad",
    "apac",
    "ist",
]

DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "Software Engineering": [
        "software", "backend", "frontend", "full stack", "fullstack", "developer",
        "engineer", "react", "node", "java", "python", "golang", "rust", "c++", "mobile",
        "android", "ios", "flutter", "web dev", "sde",
    ],
    "Data & AI": [
        "data scientist", "data analyst", "machine learning", "ml ", "ai ", "deep learning",
        "nlp", "analytics", "business intelligence", "bi ", "sql", "tableau", "power bi", "llm",
    ],
    "Cybersecurity": [
        "cybersecurity", "security", "soc ", "infosec", "penetration", "vapt", "appsec", "cloud security",
    ],
    "Cloud & DevOps": [
        "devops", "sre", "cloud", "aws", "azure", "gcp", "kubernetes", "docker", "terraform", "linux",
    ],
    "Product & Design": [
        "product manager", "product intern", "ui/ux", "ux ", "ui ", "designer", "figma", "graphic design",
    ],
    "Marketing & Growth": [
        "marketing", "seo", "content", "social media", "growth", "copywrit", "digital marketing", "brand",
    ],
    "Finance & Accounting": [
        "finance", "accounting", "audit", "chartered", "financial", "equity", "tax", "investment", "fintech",
    ],
    "Sales & Business Development": [
        "sales", "business development", "bda", "account executive", "inside sales", "crm", "partnerships",
    ],
    "Human Resources": [
        "human resources", "hr ", "talent acquisition", "recruiter", "people ops",
    ],
    "Operations & Supply Chain": [
        "operations", "supply chain", "logistics", "procurement", "project coordinator", "program manager",
    ],
    "Core Engineering": [
        "mechanical", "electrical", "electronics", "embedded", "vlsi", "civil", "chemical", "biotech", "cad",
    ],
    "Legal & Compliance": ["legal", "law", "compliance", "paralegal", "contract", "policy"],
    "Healthcare & Life Sciences": ["clinical", "medical", "pharma", "healthcare", "bioinformatics"],
    "Education & Research": ["research", "teaching", "tutor", "academic", "curriculum"],
}

COMMON_SKILLS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "golang", "rust", "php", "ruby",
    "sql", "mysql", "postgresql", "mongodb", "redis", "sqlite", "oracle",
    "react", "next.js", "vue", "angular", "tailwind", "html", "css", "node.js", "express",
    "fastapi", "django", "flask", "spring boot", ".net", "graphql", "rest api",
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "jenkins", "github actions", "linux", "git",
    "pandas", "numpy", "scikit-learn", "xgboost", "tensorflow", "pytorch", "nlp", "machine learning",
    "deep learning", "data analysis", "excel", "power bi", "tableau", "spark", "kafka", "airflow",
    "cybersecurity", "siem", "wireshark", "burp suite", "owasp", "networking",
    "figma", "ui/ux", "adobe", "photoshop", "canva", "seo", "google analytics", "content writing",
    "communication", "project management", "agile", "scrum", "jira", "salesforce", "tally", "sap",
    "flutter", "react native", "kotlin", "swift", "android", "ios",
    "selenium", "cypress", "playwright", "pytest", "junit",
    "autocad", "solidworks", "catia", "ansys", "revit", "gd&t", "cnc", "matlab", "simulink",
    "verilog", "vhdl", "embedded c", "pcb", "arduino", "stm32",
    "matplotlib", "seaborn", "plotly", "scipy", "statsmodels", "looker", "dbt", "snowflake", "bigquery",
    "redux", "vite", "webpack", "sass", "bootstrap", "jquery", "rest", "api", "microservices",
    "digital marketing", "google ads", "meta ads", "financial modeling", "quickbooks", "audit",
    "hvac", "thermodynamics", "fluid mechanics", "cad", "cam", "fea", "cfd",
]

SENIOR_TITLE_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|director|vp|vice\s+president|head\s+of|chief|cto|ceo|cfo|"
    r"architect|engineering\s+manager|senior\s+manager|group\s+manager|team\s+lead|tech\s+lead|"
    r"distinguished|fellow|executive|evp|svp|iii|iv|l6|l7|l8)\b",
    re.IGNORECASE,
)

SENIOR_EXP_RE = re.compile(r"\b([4-9]|1\d)\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)


def safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def safe_json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def canonicalize_url(url: Optional[str]) -> str:
    if not url:
        return ""
    raw = url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return raw
    clean_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    clean_query.sort()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), netloc, path, "", urlencode(clean_query), ""))


def extract_domain(url_or_domain: Optional[str]) -> str:
    if not url_or_domain:
        return ""
    val = url_or_domain.strip().lower()
    if "://" in val:
        host = urlparse(val).netloc.lower()
    elif "/" in val:
        host = val.split("/")[0]
    else:
        host = val
    if ":" in host:
        host = host.split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def compute_job_dedup_hash(company: str, title: str, location: str, canonical_url: str = "") -> str:
    norm_company = re.sub(r"[^a-z0-9]+", " ", (company or "").lower()).strip()
    norm_title = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    norm_loc = re.sub(r"[^a-z0-9]+", " ", (location or "").lower()).strip()
    # Combine company + title + broad location bucket when available; fall back to URL
    if norm_company and norm_title:
        key = f"{norm_company}|{norm_title}|{norm_loc[:40]}"
    else:
        key = canonical_url or f"{norm_company}|{norm_title}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def classify_location_scope(location: str, description: str = "", work_mode: str = "") -> str:
    loc_low = (location or "").lower()
    desc_low = (description or "").lower()[:600]
    if any(k in loc_low for k in INDIA_LOCATION_KEYWORDS if k not in ("apac", "ist")):
        if "remote" in loc_low or work_mode == "remote":
            return "india_remote"
        return "india"
    if any(k in loc_low for k in ("worldwide", "anywhere", "global", "remote")):
        # Check if restricted strictly away from India
        if re.search(r"\b(us only|usa only|u\.s\. only|uk only|eu only|canada only|north america only|europe only|latam only)\b", loc_low + " " + desc_low):
            return "other"
        return "global_remote"
    if "india" in desc_low and work_mode == "remote":
        return "india_remote"
    return "other"


def infer_domain(title: str, description: str = "", tags: list[str] | None = None) -> str:
    haystack = " ".join([title or "", " ".join(tags or []), (description or "")[:800]]).lower()
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(kw in haystack for kw in keywords):
            return domain
    return "General"


def detect_experience_level(title: str, description: str = "", raw_type: str = "") -> tuple[str, bool]:
    """Return (experience_level, is_senior_role) strictly from listing evidence."""
    t_low = (title or "").strip().lower()
    raw_low = (raw_type or "").lower()
    desc_head = (description or "")[:900].lower()

    if re.search(r"\b(intern|internship|co-?op|apprentice|student\s+trainee)\b", t_low) or "intern" in raw_low:
        return "internship", False
    if SENIOR_TITLE_RE.search(title or ""):
        return "senior", True
    if re.search(r"\b(lead|manager)\b", t_low) and not re.search(r"\b(trainee|intern|junior|assistant|associate|coordinator)\b", t_low):
        # Distinguish "Lead Generation" or "Account Manager" slightly less harshly: check years
        if SENIOR_EXP_RE.search(desc_head):
            return "senior", True
        return "mid_senior", True
    if SENIOR_EXP_RE.search(desc_head):
        return "senior", True
    if re.search(r"\b(fresher|entry[\s-]level|new\s+grad|graduate|junior|jr\.?|trainee|0[\s-]1\s*yr|0[\s-]2\s*yr)\b", f"{t_low} {desc_head}"):
        return "fresher", False
    if re.search(r"\b(2|3)\s*\+?\s*(?:years?|yrs?)\b", desc_head):
        return "mid", False
    return "unspecified", False


def infer_job_type(title: str, description: str = "", raw_type: str = "") -> str:
    title_low = (title or "").lower()
    raw_low = (raw_type or "").lower()
    # Guard strictly against false positives like "internal" or "international"
    if re.search(r"\b(intern|internship|trainee|apprentice|co-?op)\b", f"{title_low} {raw_low}"):
        return "internship"
    if re.search(r"\b(fresher|entry[\s-]level|new\s+grad|graduate\s+engineer|junior|jr\.?|0[\s-]1\s*year|0[\s-]2\s*year)\b", f"{title_low} {(description or '')[:400].lower()}"):
        return "fresher"
    if re.search(r"\b(part[\s-]time)\b", f"{title_low} {raw_low}"):
        return "part_time"
    if re.search(r"\b(contract|freelance|consultant)\b", f"{title_low} {raw_low}"):
        return "contract"
    if raw_low and "full" in raw_low:
        return "full_time"
    return "full_time" if title_low else "unknown"


def infer_work_mode(location: str, title: str = "", description: str = "", remote_hint: bool | None = None) -> str:
    if remote_hint is True:
        return "remote"
    combined = f"{location} {title} {(description or '')[:500]}".lower()
    if "hybrid" in combined:
        return "hybrid"
    if any(w in combined for w in ("remote", "work from home", "wfh", "anywhere", "telecommute")):
        return "remote"
    if any(w in combined for w in ("onsite", "on-site", "in-office", "work from office", "wfo")):
        return "onsite"
    return "unknown"


def infer_is_paid(salary_text: str | None, description: str = "") -> Optional[bool]:
    text = f"{salary_text or ''} {(description or '')[:1000]}".lower()
    if re.search(r"\bunpaid\b|\bno stipend\b|\bwithout pay\b|\bnon-paid\b|\bvoluntary\b", text):
        return False
    if salary_text and re.search(r"\d", salary_text):
        return True
    if re.search(r"\b(stipend|ctc|lpa|per month|₹|rs\.?|inr|\$|usd|paid internship|salary)\b", text):
        return True
    return None


def extract_skills(text: str, extra_tags: list[str] | None = None) -> list[str]:
    low = (text or "").lower()
    found: list[str] = []
    seen: set[str] = set()
    for tag in extra_tags or []:
        clean = tag.strip()
        if clean and len(clean) <= 40 and clean.lower() not in seen:
            seen.add(clean.lower())
            found.append(clean)
    for skill in COMMON_SKILLS:
        pat = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pat, low) and skill not in seen:
            seen.add(skill)
            found.append(skill)
    return found[:30]


def parse_iso_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        try:
            # Handle millisecond timestamps
            ts = value / 1000.0 if value > 1e12 else value
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        cleaned = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def strip_html(raw_html: Optional[str]) -> str:
    if not raw_html:
        return ""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw_html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)
