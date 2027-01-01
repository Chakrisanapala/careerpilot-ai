from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.config import get_settings
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode, parse_iso_datetime, strip_html

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b")


def extract_jsonld_jobs(html: str, page_url: str, source_name: str = "company_careers") -> list[DiscoveredJobPayload]:
    soup = BeautifulSoup(html, "lxml")
    jobs: list[DiscoveredJobPayload] = []
    # Collect visible mailto emails on the page as legitimate published contact evidence
    mailto_emails: list[dict[str, str]] = []
    for a in soup.select('a[href^="mailto:"]'):
        addr = a.get("href", "").replace("mailto:", "").split("?")[0].strip().lower()
        if _EMAIL_RE.fullmatch(addr):
            mailto_emails.append(
                {
                    "email": addr,
                    "source_type": "mailto_link",
                    "source_url": page_url,
                    "published_evidence": f"Published mailto link: {a.get_text(strip=True) or addr}",
                }
            )

    def _walk(node: Any) -> None:
        if isinstance(node, list):
            for el in node:
                _walk(el)
            return
        if not isinstance(node, dict):
            return
        g = node.get("@graph")
        if g:
            _walk(g)
        node_type = node.get("@type")
        types = node_type if isinstance(node_type, list) else [node_type]
        if "JobPosting" not in types:
            return
        title = str(node.get("title") or "").strip()
        hiring_org = node.get("hiringOrganization") or {}
        if isinstance(hiring_org, dict):
            company = str(hiring_org.get("name") or "").strip()
            comp_site = hiring_org.get("sameAs") or hiring_org.get("url")
        else:
            company = str(hiring_org).strip()
            comp_site = None
        if not (title and company):
            return
        url = str(node.get("url") or page_url).strip()
        url = urljoin(page_url, url)
        raw_desc = str(node.get("description") or "")
        desc_text = strip_html(raw_desc)
        loc_text = "Not specified"
        job_loc = node.get("jobLocation")
        if isinstance(job_loc, list) and job_loc:
            job_loc = job_loc[0]
        if isinstance(job_loc, dict):
            addr = job_loc.get("address") or {}
            if isinstance(addr, dict):
                parts = [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
                loc_text = ", ".join(str(p) for p in parts if p) or loc_text
        if str(node.get("jobLocationType") or "").upper() == "TELECOMMUTE":
            work_mode = "remote"
        else:
            work_mode = infer_work_mode(loc_text, title, desc_text)
        base_salary = node.get("baseSalary") or {}
        sal_text = None
        if isinstance(base_salary, dict):
            val = base_salary.get("value") or {}
            curr = base_salary.get("currency") or ""
            if isinstance(val, dict):
                lo, hi = val.get("minValue"), val.get("maxValue")
                if lo or hi:
                    sal_text = f"{curr} {lo or ''} - {hi or ''}".strip()
                elif val.get("value"):
                    sal_text = f"{curr} {val.get('value')}".strip()
        parsed_origin = urlparse(page_url)
        jobs.append(
            DiscoveredJobPayload(
                source_name=source_name,
                source_job_id=str(node.get("identifier", {}).get("value") if isinstance(node.get("identifier"), dict) else node.get("identifier") or ""),
                source_url=url,
                apply_url=url,
                company_website=str(comp_site) if comp_site else f"{parsed_origin.scheme}://{parsed_origin.netloc}",
                title=title,
                company=company,
                location=loc_text,
                domain=infer_domain(title, desc_text),
                job_type=infer_job_type(title, desc_text, str(node.get("employmentType") or "")),
                work_mode=work_mode,
                is_paid=infer_is_paid(sal_text, desc_text),
                salary_text=sal_text,
                description_raw=raw_desc,
                description_text=desc_text,
                skills=extract_skills(f"{title} {desc_text}"),
                posted_at=parse_iso_datetime(node.get("datePosted")),
                expires_at=parse_iso_datetime(node.get("validThrough")),
                extracted_emails=mailto_emails,
            )
        )

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
            _walk(parsed)
        except Exception:
            continue
    return jobs


class CompanyCareersConnector(JobSourceConnector):
    """Extracts schema.org/JobPosting JSON-LD from permitted company career pages respecting robots.txt."""

    name = "company_careers"
    display_name = "Company Career Pages (JSON-LD, robots.txt-compliant)"
    requires_key = False

    def is_configured(self) -> bool:
        return len(get_settings().career_url_list) > 0

    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str,
        location: str,
        limit: int = 25,
        **kwargs: Any,
    ) -> SourceFetchResult:
        urls: list[str] = kwargs.get("career_urls") or get_settings().career_url_list
        clean_urls = [u.strip() for u in urls if u.strip().startswith(("http://", "https://"))]
        if not clean_urls:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Add official company career page URLs in COMPANY_CAREER_URLS or Settings.",
            )
        jobs: list[DiscoveredJobPayload] = []
        notes: list[str] = []
        errors: list[str] = []
        for url in clean_urls:
            try:
                resp = await client.get(url, respect_robots=True)
                extracted = extract_jsonld_jobs(resp.text, str(resp.url), source_name=self.name)
                if extracted:
                    jobs.extend(extracted[:limit])
                else:
                    notes.append(f"No schema.org JobPosting JSON-LD found on {url}.")
            except PermissionError as exc:
                notes.append(str(exc))
            except Exception as exc:
                errors.append(f"{url}: {exc}")
        return SourceFetchResult(
            source_name=self.name,
            status="ok" if jobs else ("error" if errors and not jobs else "empty"),
            jobs=jobs[:limit],
            error="; ".join(errors) if errors else None,
            note=" ".join(notes) if notes else f"Checked {len(clean_urls)} career page(s).",
        )
