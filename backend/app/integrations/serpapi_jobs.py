from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode


class SerpApiJobsConnector(JobSourceConnector):
    """SerpAPI Google Jobs connector scoped to India (gl=in)."""

    name = "serpapi_jobs"
    display_name = "SerpAPI Google Jobs (India)"
    requires_key = True
    ENDPOINT = "https://serpapi.com/search.json"

    def is_configured(self) -> bool:
        return get_settings().serpapi_configured

    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str,
        location: str,
        limit: int = 25,
        **kwargs: Any,
    ) -> SourceFetchResult:
        settings = get_settings()
        if not settings.serpapi_configured:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Set SERPAPI_KEY in .env to enable SerpAPI Google Jobs discovery for India.",
            )
        try:
            params: dict[str, Any] = {
                "engine": "google_jobs",
                "q": query or "software intern fresher",
                "location": location or "India",
                "gl": "in",
                "hl": "en",
                "api_key": settings.serpapi_key,
            }
            resp = await client.get(self.ENDPOINT, params=params)
            data = resp.json()
            jobs: list[DiscoveredJobPayload] = []
            for item in (data.get("jobs_results") or [])[:limit]:
                title = str(item.get("title") or "").strip()
                company = str(item.get("company_name") or "").strip()
                apply_opts = item.get("apply_options") or []
                url = str(
                    (apply_opts[0].get("link") if apply_opts else "")
                    or item.get("share_link")
                    or ""
                ).strip()
                if not (title and company and url):
                    continue
                loc = str(item.get("location") or location or "India").strip()
                desc = str(item.get("description") or "").strip()
                exts = item.get("detected_extensions") or {}
                salary_text = exts.get("salary")
                jobs.append(
                    DiscoveredJobPayload(
                        source_name=self.name,
                        source_job_id=str(item.get("job_id") or ""),
                        source_url=str(item.get("share_link") or url),
                        apply_url=url,
                        title=title,
                        company=company,
                        location=loc,
                        domain=infer_domain(title, desc),
                        job_type=infer_job_type(title, desc, str(exts.get("schedule_type") or "")),
                        work_mode=infer_work_mode(loc, title, desc, remote_hint=True if exts.get("work_from_home") else None),
                        is_paid=infer_is_paid(salary_text, desc),
                        salary_text=salary_text,
                        description_text=desc,
                        skills=extract_skills(f"{title} {desc}"),
                        posted_at=None,  # SerpAPI gives relative text like "3 days ago"; never fabricate exact timestamp
                    )
                )
            return SourceFetchResult(source_name=self.name, status="ok" if jobs else "empty", jobs=jobs)
        except Exception as exc:
            return SourceFetchResult(source_name=self.name, status="error", error=str(exc))
