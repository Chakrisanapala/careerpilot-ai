from __future__ import annotations

from typing import Any

from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode, parse_iso_datetime, strip_html


class ArbeitnowConnector(JobSourceConnector):
    """Official public Arbeitnow Job Board API (no API key required)."""

    name = "arbeitnow"
    display_name = "Arbeitnow (Public Job Board API)"
    requires_key = False
    ENDPOINT = "https://www.arbeitnow.com/api/job-board-api"

    def is_configured(self) -> bool:
        return True

    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str,
        location: str,
        limit: int = 25,
        **kwargs: Any,
    ) -> SourceFetchResult:
        try:
            resp = await client.get(self.ENDPOINT)
            data = resp.json()
            raw_jobs = data.get("data") or []
            q_tokens = [tok.lower() for tok in (query or "").split() if len(tok) >= 2]
            jobs: list[DiscoveredJobPayload] = []
            for item in raw_jobs:
                title = (item.get("title") or "").strip()
                company = (item.get("company_name") or "").strip()
                url = (item.get("url") or "").strip()
                if not (title and company and url):
                    continue
                raw_desc = item.get("description") or ""
                desc_text = strip_html(raw_desc)
                tags = [str(t) for t in (item.get("tags") or []) if t]
                haystack = f"{title} {company} {' '.join(tags)} {desc_text[:400]}".lower()
                if q_tokens and not any(tok in haystack for tok in q_tokens):
                    continue
                loc = (item.get("location") or "Not specified").strip()
                remote_flag = bool(item.get("remote"))
                jobs.append(
                    DiscoveredJobPayload(
                        source_name=self.name,
                        source_job_id=str(item.get("slug") or ""),
                        source_url=url,
                        apply_url=url,
                        title=title,
                        company=company,
                        location=loc,
                        domain=infer_domain(title, desc_text, tags),
                        job_type=infer_job_type(title, desc_text, " ".join(item.get("job_types") or [])),
                        work_mode=infer_work_mode(loc, title, desc_text, remote_hint=True if remote_flag else None),
                        is_paid=infer_is_paid(None, desc_text),
                        description_raw=raw_desc,
                        description_text=desc_text,
                        skills=extract_skills(f"{title} {desc_text}", tags),
                        posted_at=parse_iso_datetime(item.get("created_at")),
                    )
                )
                if len(jobs) >= limit:
                    break
            return SourceFetchResult(
                source_name=self.name,
                status="ok" if jobs else "empty",
                jobs=jobs,
                note="Public Arbeitnow API (predominantly EU/global remote; location scope preserved faithfully).",
            )
        except Exception as exc:
            return SourceFetchResult(source_name=self.name, status="error", error=str(exc))
