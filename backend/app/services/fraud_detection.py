from __future__ import annotations

import difflib
import ipaddress
import re
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.ml.features import FEE_PATTERN, FREE_EMAIL_DOMAINS, MESSAGING_ONLY_PATTERN, URGENCY_PATTERN, build_single_job_feature_row
from app.ml.train_fraud_model import load_active_fraud_model
from app.ml.transformer_classifier import score_text_with_transformer
from app.models.entities import EmailVerification, FraudAssessment, Job, JobSourceEvidence, RecruitmentContact, utcnow
from app.security import validate_external_url
from app.services.email_verification import DISPOSABLE_EMAIL_DOMAINS
from app.utils import extract_domain, safe_json_dumps

URL_SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "rb.gy", "is.gd", "shorturl.at", "ow.ly"}
RISKY_TLDS = {".xyz", ".top", ".click", ".gq", ".ml", ".cf", ".tk", ".zip", ".vip", ".loan", ".work", ".buzz"}
TRAINING_FEE_PATTERN = re.compile(
    r"(?i)\b(training fee|certificate fee|certification fee|paid training mandatory|pay for internship|course fee|stipend after paying)\b"
)
UNREALISTIC_FRESHER_PAY_PATTERN = re.compile(
    r"(?i)(?:earn|salary|package|stipend)\D{0,20}(?:₹|rs\.?|inr)\s*(?:[5-9]\d{4,}|[1-9]\d{5,})\s*(?:per week|weekly|per day|daily)"
)
TRUSTED_ATS_DOMAINS = {
    "boards.greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com", "careers.google.com",
    "amazon.jobs", "careers.microsoft.com", "remotive.com", "www.arbeitnow.com", "arbeitnow.com", "remoteok.com",
}

# Known major brands frequently impersonated in Indian fresher recruitment scams
KNOWN_BRAND_DOMAINS: dict[str, str] = {
    "tcs": "tcs.com",
    "tata consultancy": "tcs.com",
    "infosys": "infosys.com",
    "wipro": "wipro.com",
    "accenture": "accenture.com",
    "cognizant": "cognizant.com",
    "capgemini": "capgemini.com",
    "hcl": "hcltech.com",
    "tech mahindra": "techmahindra.com",
    "deloitte": "deloitte.com",
    "google": "google.com",
    "microsoft": "microsoft.com",
    "amazon": "amazon.com",
    "flipkart": "flipkart.com",
    "zoho": "zoho.com",
    "razorpay": "razorpay.com",
    "paytm": "paytm.com",
    "ibm": "ibm.com",
    "oracle": "oracle.com",
}

_URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)


def _check_suspicious_urls(urls: list[str]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_url in urls:
        parsed = urlparse(raw_url.strip())
        host = parsed.netloc.lower().split(":")[0]
        if not host or host in seen:
            continue
        seen.add(host)
        if parsed.scheme == "http":
            findings.append({"rule": "insecure_http_url", "severity": "low", "penalty": 4, "detail": f"Unencrypted HTTP link: {host}"})
        if host in URL_SHORTENERS:
            findings.append({"rule": "url_shortener", "severity": "medium", "penalty": 12, "detail": f"Shortened URL hides final destination: {host}"})
        if host.startswith("xn--") or ".xn--" in host:
            findings.append({"rule": "punycode_domain", "severity": "high", "penalty": 22, "detail": f"Punycode/homograph domain detected: {host}"})
        if any(host.endswith(tld) for tld in RISKY_TLDS):
            findings.append({"rule": "high_risk_tld", "severity": "medium", "penalty": 14, "detail": f"High-risk TLD observed: {host}"})
        try:
            ipaddress.ip_address(host)
            findings.append({"rule": "raw_ip_url", "severity": "high", "penalty": 24, "detail": f"URL uses raw IP address instead of domain: {host}"})
        except ValueError:
            pass
    return findings


def _check_brand_impersonation(company: str, website_or_email_domains: list[str]) -> tuple[list[dict[str, Any]], Optional[float]]:
    findings: list[dict[str, Any]] = []
    comp_low = (company or "").lower()
    matched_brand_domain: Optional[str] = None
    for brand_key, official_dom in KNOWN_BRAND_DOMAINS.items():
        if re.search(r"\b" + re.escape(brand_key) + r"\b", comp_low):
            matched_brand_domain = official_dom
            break

    clean_domains = [extract_domain(d) for d in website_or_email_domains if extract_domain(d)]
    # Exclude trusted job board wrapper domains when evaluating brand mismatch
    non_ats_domains = [d for d in clean_domains if d not in TRUSTED_ATS_DOMAINS]

    best_score: Optional[float] = None
    if matched_brand_domain and non_ats_domains:
        for dom in non_ats_domains:
            if dom == matched_brand_domain or dom.endswith("." + matched_brand_domain):
                best_score = 1.0
            elif dom in FREE_EMAIL_DOMAINS or dom in DISPOSABLE_EMAIL_DOMAINS:
                findings.append(
                    {
                        "rule": "brand_impersonation_freemail",
                        "severity": "critical",
                        "penalty": 38,
                        "detail": f"Posting names '{company}' (official: {matched_brand_domain}) but uses free/disposable email domain '{dom}'.",
                    }
                )
                best_score = 0.0
            else:
                ratio = difflib.SequenceMatcher(None, dom.split(".")[0], matched_brand_domain.split(".")[0]).ratio()
                best_score = max(best_score or 0.0, round(ratio, 3))
                if dom != matched_brand_domain:
                    findings.append(
                        {
                            "rule": "possible_brand_impersonation",
                            "severity": "high",
                            "penalty": 28,
                            "detail": f"Company claims '{company}' (official: {matched_brand_domain}), but contact/site domain is '{dom}' (similarity={ratio:.2f}).",
                        }
                    )
    elif non_ats_domains and company:
        slug_c = re.sub(r"[^a-z0-9]", "", comp_low)
        for dom in non_ats_domains:
            if dom in FREE_EMAIL_DOMAINS or dom in DISPOSABLE_EMAIL_DOMAINS:
                continue
            slug_d = re.sub(r"[^a-z0-9]", "", dom.split(".")[0])
            if slug_c and slug_d:
                ratio = 1.0 if (slug_c in slug_d or slug_d in slug_c) else difflib.SequenceMatcher(None, slug_c, slug_d).ratio()
                best_score = max(best_score or 0.0, round(ratio, 3))
    return findings, best_score


async def check_website_reachable(url: Optional[str]) -> str:
    if not url or not url.startswith(("http://", "https://")):
        return "not_provided"
    ok, reason = validate_external_url(url, resolve_dns=True)
    if not ok:
        return f"blocked_unsafe:{reason}"
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
            resp = await client.head(url, headers={"User-Agent": "CareerPilotAI/1.0"})
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("location") or ""
                if loc and loc.startswith(("http://", "https://")):
                    redir_ok, _ = validate_external_url(loc, resolve_dns=True)
                    if not redir_ok:
                        return "blocked_unsafe_redirect"
                    resp = await client.head(loc, headers={"User-Agent": "CareerPilotAI/1.0"})
            if resp.status_code == 405:
                resp = await client.get(url, headers={"User-Agent": "CareerPilotAI/1.0"})
            if 200 <= resp.status_code < 400:
                return "reachable_https" if str(resp.url).startswith("https://") else "reachable_http"
            return f"http_{resp.status_code}"
    except Exception:
        return "unreachable"


def evaluate_job_fraud(
    db: Session,
    job: Job,
    *,
    website_status: str = "not_checked",
) -> FraudAssessment:
    """Hybrid explainable fraud assessment. Marks insufficient evidence honestly as 'unverified'."""
    evidence: list[dict[str, Any]] = []
    signals: dict[str, Any] = {}

    text = f"{job.title}\n{job.description_text}"
    penalties = 0.0
    bonuses = 0.0

    # 1. Deterministic recruitment fee & training fee rules
    fee_hits = sorted(set(m.group(0) for m in FEE_PATTERN.finditer(text)))
    if fee_hits:
        penalties += 45
        evidence.append({
            "rule": "recruitment_fee_detected",
            "severity": "critical",
            "penalty": 45,
            "detail": f"Fee/deposit language found: {', '.join(fee_hits[:5])}",
        })

    training_hits = sorted(set(m.group(0) for m in TRAINING_FEE_PATTERN.finditer(text)))
    if training_hits:
        penalties += 38
        evidence.append({
            "rule": "training_or_certificate_fee",
            "severity": "critical",
            "penalty": 38,
            "detail": f"Training/certificate fee wording found: {', '.join(training_hits[:5])}",
        })

    msg_hits = sorted(set(m.group(0) for m in MESSAGING_ONLY_PATTERN.finditer(text)))
    if msg_hits:
        penalties += 25
        evidence.append({
            "rule": "messaging_app_only_recruiting",
            "severity": "high",
            "penalty": 25,
            "detail": f"Off-platform WhatsApp/Telegram recruiting detected: {', '.join(msg_hits[:4])}",
        })

    urgency_hits = sorted(set(m.group(0) for m in URGENCY_PATTERN.finditer(text)))
    if urgency_hits:
        penalties += 18
        evidence.append({
            "rule": "urgency_or_guaranteed_job",
            "severity": "medium",
            "penalty": 18,
            "detail": f"Pressure/unrealistic guarantee phrasing: {', '.join(urgency_hits[:4])}",
        })

    if UNREALISTIC_FRESHER_PAY_PATTERN.search(text):
        penalties += 24
        evidence.append({
            "rule": "unrealistic_compensation",
            "severity": "high",
            "penalty": 24,
            "detail": "Unusually high daily/weekly fresher pay claim detected.",
        })

    # 2. Suspicious URL checks
    urls = [u for u in [job.source_url, job.apply_url, job.company_website] if u]
    urls.extend(_URL_IN_TEXT_RE.findall(job.description_text)[:15])
    url_findings = _check_suspicious_urls(urls)
    for uf in url_findings:
        penalties += float(uf["penalty"])
        evidence.append(uf)

    # 3. Contacts & email verification signals
    contacts = db.query(RecruitmentContact).filter(RecruitmentContact.job_id == job.id).all()
    contact_domains: list[str] = []
    verified_domain_emails = 0
    for c in contacts:
        contact_domains.append(c.domain)
        latest_ver = (
            db.query(EmailVerification)
            .filter(EmailVerification.contact_id == c.id, EmailVerification.is_latest.is_(True))
            .first()
        )
        if not latest_ver:
            continue
        if latest_ver.is_disposable:
            penalties += 40
            evidence.append({
                "rule": "disposable_recruitment_email",
                "severity": "critical",
                "penalty": 40,
                "detail": f"Disposable email domain used as contact: {c.email}",
            })
        elif latest_ver.mx_valid is False:
            penalties += 20
            evidence.append({
                "rule": "invalid_email_mx",
                "severity": "high",
                "penalty": 20,
                "detail": f"Contact email domain has no valid MX record: {c.email}",
            })
        elif latest_ver.is_free_email:
            penalties += 10
            evidence.append({
                "rule": "free_email_contact",
                "severity": "low",
                "penalty": 10,
                "detail": f"Free webmail contact listed: {c.email}",
            })
        elif latest_ver.verification_status == "verified_domain":
            verified_domain_emails += 1
            bonuses += 10
            evidence.append({
                "rule": "verified_company_email_domain",
                "severity": "positive",
                "bonus": 10,
                "detail": f"Published contact '{c.email}' aligns with company domain and has valid MX routing.",
            })
        if latest_ver.duplicate_across_companies_count > 2:
            penalties += 16
            evidence.append({
                "rule": "shared_email_multiple_companies",
                "severity": "medium",
                "penalty": 16,
                "detail": f"Email '{c.email}' appears across {latest_ver.duplicate_across_companies_count} different companies.",
            })

    # 4. Brand impersonation & domain alignment
    site_domains = [extract_domain(job.company_website)] if job.company_website else []
    imp_findings, domain_match_score = _check_brand_impersonation(job.company, site_domains + contact_domains)
    for inf in imp_findings:
        penalties += float(inf["penalty"])
        evidence.append(inf)

    # 5. Company website & source authenticity signals
    source_domain = extract_domain(job.source_url)
    is_trusted_source = source_domain in TRUSTED_ATS_DOMAINS or job.source_name in ("greenhouse", "lever", "remotive", "arbeitnow", "remoteok", "adzuna")
    if is_trusted_source:
        bonuses += 12
        evidence.append({
            "rule": "structured_public_source",
            "severity": "positive",
            "bonus": 12,
            "detail": f"Discovered via structured public job board/ATS source: {job.source_name} ({source_domain}).",
        })

    if website_status == "reachable_https":
        bonuses += 10
        evidence.append({
            "rule": "company_website_https_reachable",
            "severity": "positive",
            "bonus": 10,
            "detail": f"Company website responded over HTTPS: {job.company_website}",
        })
    elif website_status == "unreachable":
        penalties += 10
        evidence.append({
            "rule": "company_website_unreachable",
            "severity": "low",
            "penalty": 10,
            "detail": f"Configured company website could not be reached: {job.company_website}",
        })

    # 6. Cross-source verification
    cross_source_count = max(
        db.query(JobSourceEvidence).filter(JobSourceEvidence.job_id == job.id).count(),
        1,
    )
    if cross_source_count >= 2:
        bonuses += 12
        evidence.append({
            "rule": "cross_source_corroborated",
            "severity": "positive",
            "bonus": 12,
            "detail": f"Vacancy corroborated across {cross_source_count} independent source listings.",
        })

    # 7. Prompt injection hygiene note
    if job.prompt_injection_flagged:
        penalties += 12
        evidence.append({
            "rule": "prompt_injection_markers",
            "severity": "medium",
            "penalty": 12,
            "detail": "External description contains suspicious instruction-override phrasing; sanitized for LLM prompts.",
        })

    # Baseline rule score centered modestly at 62 so lack of evidence does NOT falsely look "high confidence"
    base_rule_score = 62.0
    rule_score = max(0.0, min(100.0, base_rule_score + bonuses - penalties))

    # 8. Optional trained EMSCAD ML model
    ml_prob: Optional[float] = None
    ml_model_name: Optional[str] = None
    bundle = load_active_fraud_model()
    if bundle is not None:
        try:
            row_df = build_single_job_feature_row(
                job.title,
                job.description_text,
                company_website=job.company_website,
                work_mode=job.work_mode,
                salary_text=job.salary_text,
            )
            ml_prob = round(float(bundle.predict_proba_fraud(row_df)[0]), 4)
            ml_model_name = bundle.model_name
            evidence.append({
                "rule": "emscad_ml_classifier",
                "severity": "high" if ml_prob >= 0.7 else ("medium" if ml_prob >= 0.4 else "positive"),
                "detail": f"Trained ML model ({ml_model_name}) estimated fraud probability: {ml_prob * 100:.1f}%.",
            })
        except Exception as exc:
            signals["ml_error"] = str(exc)
    else:
        signals["ml_status"] = "not_trained_emscad_missing"

    # 9. Optional lightweight transformer auxiliary signal
    tx_score, tx_model = score_text_with_transformer(text)
    if tx_score is not None:
        signals["transformer_signal"] = tx_score

    # Combine trust score honestly
    trust_score = rule_score
    if ml_prob is not None:
        ml_trust = (1.0 - ml_prob) * 100.0
        trust_score = 0.65 * rule_score + 0.35 * ml_trust
    if tx_score is not None:
        tx_trust = (1.0 - tx_score) * 100.0
        trust_score = 0.90 * trust_score + 0.10 * tx_trust
    trust_score = round(max(0.0, min(100.0, trust_score)), 1)

    # Determine if evidence is insufficient to claim genuine/high_confidence
    has_meaningful_description = len((job.description_text or "").strip()) >= 120
    has_verified_identity = bool(job.company_website) or is_trusted_source or verified_domain_emails > 0
    insufficient_evidence = (not has_meaningful_description) or (not has_verified_identity and penalties == 0)

    has_critical = any(e.get("severity") == "critical" for e in evidence)
    if has_critical or trust_score < 35:
        classification = "high_risk"
    elif trust_score < 55 or (penalties >= 18):
        classification = "suspicious"
    elif insufficient_evidence:
        classification = "unverified"
    elif trust_score >= 76 and (verified_domain_emails > 0 or cross_source_count >= 2 or (is_trusted_source and website_status == "reachable_https")):
        classification = "high_confidence"
    else:
        classification = "needs_manual_verification"

    signals.update({
        "fee_hits": fee_hits,
        "training_fee_hits": training_hits,
        "messaging_only_hits": msg_hits,
        "urgency_hits": urgency_hits,
        "penalties_total": round(penalties, 1),
        "bonuses_total": round(bonuses, 1),
        "has_meaningful_description": has_meaningful_description,
        "verified_domain_emails": verified_domain_emails,
        "is_trusted_source": is_trusted_source,
        "website_status": website_status,
    })

    if classification == "unverified":
        summary = "Insufficient verification evidence to label this vacancy genuine. Verify company domain and source posting manually."
    elif classification == "high_risk":
        summary = "High-risk fraud indicators detected (e.g., fee demand, disposable email, or brand impersonation). Do not share money or sensitive documents."
    elif classification == "suspicious":
        summary = "Multiple suspicious signals detected. Proceed only after independent verification on the company's official career portal."
    elif classification == "high_confidence":
        summary = "Corroborated signals from structured source, company/domain verification, and zero fraud triggers."
    else:
        summary = "No severe scam triggers found, but additional manual verification of the hiring entity is recommended."

    db.query(FraudAssessment).filter(
        FraudAssessment.job_id == job.id, FraudAssessment.is_latest.is_(True)
    ).update({"is_latest": False})

    assessment = FraudAssessment(
        job_id=job.id,
        is_latest=True,
        trust_score=trust_score,
        classification=classification,
        insufficient_evidence=insufficient_evidence,
        rule_score=round(rule_score, 1),
        ml_fraud_probability=ml_prob,
        ml_model_name=ml_model_name,
        transformer_score=tx_score,
        transformer_model_name=tx_model,
        website_status=website_status,
        domain_match_score=domain_match_score,
        cross_source_count=cross_source_count,
        evidence_json=safe_json_dumps(evidence),
        signals_json=safe_json_dumps(signals),
        summary=summary,
        evaluated_at=utcnow(),
    )
    db.add(assessment)
    db.flush()
    return assessment
