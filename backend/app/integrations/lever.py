from __future__ import annotations

import re
from typing import Any

from app.config import get_settings
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode, parse_iso_datetime, strip_html

_VALID_SLUG = re.compile(r"^[a-zA-Z0-9_-]{2,80}$")


class LeverConnector(JobSourceConnector):
    """Official public Lever Postings API for user-configured real company slugs."""

    name = "lever"
    display_name = "Lever ATS (Public Company Postings)"
    requires_key = False

    def is_configured(self) -> bool:
        return len(get_settings().lever_company_list) > 0

    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str,
        location: str,
        limit: int = 25,
        **kwargs: Any,
    ) -> SourceFetchResult:
        companies: list[str] = kwargs.get("companies") or get_settings().lever_company_list
        companies = [c.strip() for c in companies if _VALID_SLUG.match(c.strip())]
        if not companies:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Configure LEVER_COMPANIES in .env or Settings with real company Lever slugs.",
            )
        q_tokens = [t.lower() for t in (query or "").split() if len(t) >= 2]
        jobs: list[DiscoveredJobPayload] = []
        errors: list[str] = []
        for slug in companies:
            url = f"https://api.lever.co/v0/postings/{slug}"
            try:
                resp = await client.get(url, params={"mode": "json"})
                postings = resp.json()
                if not isinstance(postings, list):
                    continue
                for item in postings:
                    title = str(item.get("text") or "").strip()
                    hosted = str(item.get("hostedUrl") or "").strip()
                    if not (title and hosted):
                        continue
                    cats = item.get("categories") or {}
                    loc = str(cats.get("location") or "Not specified").strip()
                    raw_desc = str(item.get("description") or "") + "\n" + str(item.get("additional") or "")
                    desc_text = strip_html(raw_desc)
                    hay = f"{title} {loc} {cats.get('team', '')} {desc_text[:500]}".lower()
                    if q_tokens and not any(tok in hay for tok in q_tokens):
                        continue
                    jobs.append(
                        DiscoveredJobPayload(
                            source_name=self.name,
                            source_job_id=f"{slug}:{item.get('id')}",
                            source_url=hosted,
                            apply_url=str(item.get("applyUrl") or hosted),
                            company_website=f"https://jobs.lever.co/{slug}",
                            title=title,
                            company=slug.replace("-", " ").replace("_", " ").title(),
                            location=loc,
                            domain=infer_domain(title, desc_text, [str(cats.get("department") or "")]),
                            job_type=infer_job_type(title, desc_text, str(cats.get("commitment") or "")),
                            work_mode=infer_work_mode(loc, title, desc_text, remote_hint=True if str(item.get("workplaceType") or "").lower() == "remote" else None),
                            is_paid=infer_is_paid(None, desc_text),
                            description_raw=raw_desc,
                            description_text=desc_text,
                            skills=extract_skills(f"{title} {desc_text}"),
                            posted_at=parse_iso_datetime(item.get("createdAt")),
                        )
                    )
                    if len(jobs) >= limit:
                        break
            except Exception as exc:
                errors.append(f"{slug}: {exc}")
        return SourceFetchResult(
            source_name=self.name,
            status="ok" if jobs else ("error" if errors and not jobs else "empty"),
            jobs=jobs,
            error="; ".join(errors) if errors else None,
            note=f"Queried {len(companies)} Lever company board(s).",
        )
