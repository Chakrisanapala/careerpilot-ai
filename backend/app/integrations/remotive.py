from __future__ import annotations

from typing import Any

from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, parse_iso_datetime, strip_html


class RemotiveConnector(JobSourceConnector):
    """Official public Remotive API (no API key required)."""

    name = "remotive"
    display_name = "Remotive (Public Remote API)"
    requires_key = False
    ENDPOINT = "https://remotive.com/api/remote-jobs"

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
            params: dict[str, Any] = {"limit": min(max(limit, 5), 100)}
            if query and query.strip():
                params["search"] = query.strip()
            resp = await client.get(self.ENDPOINT, params=params)
            data = resp.json()
            raw_jobs = data.get("jobs") or []
            jobs: list[DiscoveredJobPayload] = []
            for item in raw_jobs[:limit]:
                title = (item.get("title") or "").strip()
                company = (item.get("company_name") or "").strip()
                url = (item.get("url") or "").strip()
                if not (title and company and url):
                    continue
                raw_desc = item.get("description") or ""
                desc_text = strip_html(raw_desc)
                tags = [str(t) for t in (item.get("tags") or []) if t]
                loc = (item.get("candidate_required_location") or "Worldwide Remote").strip()
                salary = (item.get("salary") or "").strip() or None
                jobs.append(
                    DiscoveredJobPayload(
                        source_name=self.name,
                        source_job_id=str(item.get("id") or ""),
                        source_url=url,
                        apply_url=url,
                        title=title,
                        company=company,
                        location=loc,
                        domain=item.get("category") or infer_domain(title, desc_text, tags),
                        job_type=infer_job_type(title, desc_text, str(item.get("job_type") or "")),
                        work_mode="remote",
                        is_paid=infer_is_paid(salary, desc_text),
                        salary_text=salary,
                        description_raw=raw_desc,
                        description_text=desc_text,
                        skills=extract_skills(f"{title} {desc_text}", tags),
                        posted_at=parse_iso_datetime(item.get("publication_date")),
                    )
                )
            return SourceFetchResult(
                source_name=self.name,
                status="ok" if jobs else "empty",
                jobs=jobs,
                note="Public Remotive remote feed. Location eligibility reflects candidate_required_location from source.",
            )
        except Exception as exc:
            return SourceFetchResult(source_name=self.name, status="error", error=str(exc))
