from __future__ import annotations

import difflib
import re
from typing import Any, Optional

import dns.resolver
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ml.features import FREE_EMAIL_DOMAINS
from app.models.entities import EmailVerification, Job, RecruitmentContact, utcnow
from app.utils import extract_domain, safe_json_dumps

EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b")

# Curated disposable / temporary email domains commonly abused in recruitment scams
DISPOSABLE_EMAIL_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "guerrillamail.net", "tempmail.com",
    "temp-mail.org", "10minutemail.com", "10minutemail.net", "yopmail.com",
    "trashmail.com", "throwawaymail.com", "sharklasers.com", "getnada.com",
    "fakeinbox.com", "dispostable.com", "maildrop.cc", "mohmal.com",
    "emailondeck.com", "mintemail.com", "mytemp.email", "tmpmail.org",
    "dropmail.me", "burner.kiwi", "spamgourmet.com", "mailnesia.com",
}

GENERIC_ROLE_PREFIXES = {"hr", "careers", "career", "jobs", "recruitment", "talent", "hiring", "info", "contact", "admin"}

IGNORED_NON_RECRUITMENT_DOMAINS = {"example.com", "example.org", "sentry.io", "wixpress.com", "schema.org"}

MAILBOX_CAVEAT = (
    "MX record verification confirms only that the domain publishes mail server routing. "
    "It does NOT prove that this specific mailbox exists or accepts messages."
)


def extract_published_emails(text: str, source_url: Optional[str] = None, source_type: str = "job_description") -> list[dict[str, str]]:
    """Extract publicly published email addresses strictly from source text. Never guesses addresses."""
    if not text:
        return []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for match in EMAIL_REGEX.finditer(text):
        email = match.group(0).strip().lower().rstrip(".,;:)")
        if email in seen or "@" not in email:
            continue
        domain = email.split("@", 1)[1]
        if domain in IGNORED_NON_RECRUITMENT_DOMAINS or domain.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")):
            continue
        start = max(0, match.start() - 60)
        end = min(len(text), match.end() + 60)
        snippet = text[start:end].replace("\n", " ").strip()
        seen.add(email)
        found.append(
            {
                "email": email,
                "source_type": source_type,
                "source_url": source_url or "",
                "published_evidence": f"Published in {source_type}: \"{snippet}\"",
            }
        )
    return found


def _check_dns_and_mx(domain: str, timeout: float = 4.0) -> tuple[Optional[bool], Optional[bool], list[str], list[str]]:
    notes: list[str] = []
    resolver = dns.resolver.Resolver()
    resolver.timeout = timeout
    resolver.lifetime = timeout
    dns_resolves: Optional[bool] = None
    mx_valid: Optional[bool] = None
    mx_records: list[str] = []
    try:
        answers = resolver.resolve(domain, "MX")
        mx_records = sorted([str(r.exchange).rstrip(".") for r in answers if r.exchange])
        mx_valid = len(mx_records) > 0
        dns_resolves = True
    except dns.resolver.NoAnswer:
        mx_valid = False
        notes.append("No MX records published for domain.")
    except dns.resolver.NXDOMAIN:
        mx_valid = False
        dns_resolves = False
        notes.append("Domain does not exist in DNS (NXDOMAIN).")
    except (dns.resolver.Timeout, dns.resolver.NoNameservers) as exc:
        notes.append(f"DNS/MX lookup inconclusive due to network/timeout: {type(exc).__name__}.")
        return None, None, [], notes
    except Exception as exc:
        notes.append(f"MX lookup error: {exc}")
        return None, None, [], notes

    if dns_resolves is None:
        try:
            resolver.resolve(domain, "A")
            dns_resolves = True
        except Exception:
            dns_resolves = False
    return dns_resolves, mx_valid, mx_records[:10], notes


def compute_domain_company_similarity(email_domain: str, company_website: Optional[str], company_name: Optional[str]) -> tuple[Optional[bool], Optional[float]]:
    if not email_domain:
        return None, None
    email_dom = extract_domain(email_domain)
    if email_dom in FREE_EMAIL_DOMAINS or email_dom in DISPOSABLE_EMAIL_DOMAINS:
        return False, 0.0
    if company_website:
        site_dom = extract_domain(company_website)
        if site_dom and site_dom not in ("boards.greenhouse.io", "jobs.lever.co", "linkedin.com", "naukri.com", "indeed.com"):
            if email_dom == site_dom or email_dom.endswith("." + site_dom) or site_dom.endswith("." + email_dom):
                return True, 1.0
            ratio = difflib.SequenceMatcher(None, email_dom.split(".")[0], site_dom.split(".")[0]).ratio()
            return (ratio >= 0.85), round(ratio, 3)
    if company_name:
        slug_company = re.sub(r"[^a-z0-9]", "", company_name.lower())
        slug_domain = re.sub(r"[^a-z0-9]", "", email_dom.split(".")[0].lower())
        if slug_company and slug_domain:
            if slug_company in slug_domain or slug_domain in slug_company:
                return True, 0.9
            ratio = difflib.SequenceMatcher(None, slug_company, slug_domain).ratio()
            return (ratio >= 0.78), round(ratio, 3)
    return None, None


def verify_email_address(
    email: str,
    *,
    company_website: Optional[str] = None,
    company_name: Optional[str] = None,
    perform_dns: bool = True,
    duplicate_across_companies_count: int = 0,
) -> dict[str, Any]:
    raw = (email or "").strip().lower()
    notes: list[str] = []
    try:
        validated = validate_email(raw, check_deliverability=False)
        normalized = validated.normalized.lower()
        domain = validated.domain.lower()
        syntax_valid = True
    except EmailNotValidError as exc:
        return {
            "email": raw,
            "domain": raw.split("@", 1)[1] if "@" in raw else "",
            "syntax_valid": False,
            "dns_resolves": False,
            "mx_valid": False,
            "mx_records": [],
            "is_disposable": False,
            "is_free_email": False,
            "company_domain_match": False,
            "company_domain_score": 0.0,
            "duplicate_across_companies_count": duplicate_across_companies_count,
            "verification_status": "invalid",
            "mailbox_caveat": MAILBOX_CAVEAT,
            "notes": [f"Invalid email syntax: {exc}"],
        }

    is_disposable = domain in DISPOSABLE_EMAIL_DOMAINS
    is_free_email = domain in FREE_EMAIL_DOMAINS
    if is_disposable:
        notes.append("Disposable/temporary email domain detected — high recruitment fraud risk.")
    if is_free_email:
        notes.append("Free webmail provider (e.g., Gmail/Yahoo); legitimate enterprise HR usually uses company domain.")

    dns_resolves: Optional[bool] = None
    mx_valid: Optional[bool] = None
    mx_records: list[str] = []
    if perform_dns:
        dns_resolves, mx_valid, mx_records, dns_notes = _check_dns_and_mx(
            domain, timeout=float(get_settings().dns_timeout_seconds)
        )
        notes.extend(dns_notes)
    else:
        notes.append("DNS/MX check skipped.")

    comp_match, comp_score = compute_domain_company_similarity(domain, company_website, company_name)
    if comp_match is True:
        notes.append(f"Email domain aligns with company identity (score={comp_score}).")
    elif comp_match is False and not is_free_email and not is_disposable:
        notes.append(f"Email domain does not clearly match company website/name (score={comp_score}).")

    if duplicate_across_companies_count > 1:
        notes.append(
            f"Same email appears across {duplicate_across_companies_count} different companies — check for agency or impersonation."
        )

    if is_disposable or mx_valid is False:
        status = "invalid" if mx_valid is False else "risky"
    elif is_free_email or (comp_match is False) or duplicate_across_companies_count > 2:
        status = "risky"
    elif mx_valid is True and comp_match is True:
        status = "verified_domain"
    else:
        status = "unverified"

    return {
        "email": normalized,
        "domain": domain,
        "syntax_valid": syntax_valid,
        "dns_resolves": dns_resolves,
        "mx_valid": mx_valid,
        "mx_records": mx_records,
        "is_disposable": is_disposable,
        "is_free_email": is_free_email,
        "company_domain_match": comp_match,
        "company_domain_score": comp_score,
        "duplicate_across_companies_count": duplicate_across_companies_count,
        "verification_status": status,
        "mailbox_caveat": MAILBOX_CAVEAT,
        "notes": notes,
    }


def extract_and_verify_job_contacts(
    db: Session,
    job: Job,
    extra_emails: list[dict[str, str]] | None = None,
    *,
    perform_dns: bool = True,
) -> list[RecruitmentContact]:
    """Discover ONLY published contacts on a job and persist verification evidence."""
    candidates: list[dict[str, str]] = []
    candidates.extend(extract_published_emails(job.description_text, source_url=job.source_url, source_type="job_description"))
    for ext in extra_emails or []:
        em = (ext.get("email") or "").strip().lower()
        if em and EMAIL_REGEX.fullmatch(em):
            candidates.append(ext)

    seen_emails: set[str] = set()
    saved_contacts: list[RecruitmentContact] = []
    for cand in candidates:
        email = cand["email"].strip().lower()
        if email in seen_emails:
            continue
        seen_emails.add(email)
        domain = email.split("@", 1)[1]
        local_part = email.split("@", 1)[0]

        contact = (
            db.query(RecruitmentContact)
            .filter(RecruitmentContact.job_id == job.id, RecruitmentContact.email == email)
            .first()
        )
        if not contact:
            contact = RecruitmentContact(
                job_id=job.id,
                email=email,
                domain=domain,
                source_type=cand.get("source_type") or "job_description",
                source_url=cand.get("source_url") or job.source_url,
                published_evidence=cand.get("published_evidence") or "Published on source page",
                is_generic_role_inbox=local_part in GENERIC_ROLE_PREFIXES,
            )
            db.add(contact)
            db.flush()

        # Check duplicate email across distinct normalized companies (case-insensitive)
        distinct_companies = (
            db.query(func.count(func.distinct(func.lower(Job.company))))
            .join(RecruitmentContact, RecruitmentContact.job_id == Job.id)
            .filter(RecruitmentContact.email == email)
            .scalar()
            or 1
        )
        result = verify_email_address(
            email,
            company_website=job.company_website,
            company_name=job.company,
            perform_dns=perform_dns,
            duplicate_across_companies_count=int(distinct_companies),
        )
        db.query(EmailVerification).filter(
            EmailVerification.contact_id == contact.id, EmailVerification.is_latest.is_(True)
        ).update({"is_latest": False})
        ver = EmailVerification(
            contact_id=contact.id,
            is_latest=True,
            syntax_valid=result["syntax_valid"],
            dns_resolves=result["dns_resolves"],
            mx_valid=result["mx_valid"],
            mx_records_json=safe_json_dumps(result["mx_records"]),
            is_disposable=result["is_disposable"],
            is_free_email=result["is_free_email"],
            company_domain_match=result["company_domain_match"],
            company_domain_score=result["company_domain_score"],
            duplicate_across_companies_count=result["duplicate_across_companies_count"],
            verification_status=result["verification_status"],
            mailbox_caveat=MAILBOX_CAVEAT,
            notes_json=safe_json_dumps(result["notes"]),
            checked_at=utcnow(),
        )
        db.add(ver)
        saved_contacts.append(contact)
    db.flush()
    return saved_contacts
