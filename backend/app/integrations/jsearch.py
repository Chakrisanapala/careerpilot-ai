from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode, parse_iso_datetime


class JSearchConnector(JobSourceConnector):
    """RapidAPI JSearch connector covering India internships & fresher roles."""

    name = "jsearch"
    display_name = "JSearch (RapidAPI)"
    requires_key = True
    ENDPOINT = "https://jsearch.p.rapidapi.com/search"

    def is_configured(self) -> bool:
        return get_settings().jsearch_configured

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
        if not settings.jsearch_configured:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Set RAPIDAPI_KEY in .env to enable JSearch live job discovery across India.",
            )
        try:
            posted_days = kwargs.get("posted_within_days") or 30
            date_posted = "today" if posted_days <= 1 else ("3days" if posted_days <= 3 else ("week" if posted_days <= 7 else "month"))
            search_q = f"{query} in {location or 'India'}".strip()
            headers = {
                "X-RapidAPI-Key": settings.rapidapi_key,
                "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
            }
            resp = await client.get(
                self.ENDPOINT,
                params={"query": search_q, "page": "1", "num_pages": "1", "date_posted": date_posted},
                headers=headers,
            )
            data = resp.json()
            jobs: list[DiscoveredJobPayload] = []
            for item in (data.get("data") or [])[:limit]:
                title = str(item.get("job_title") or "").strip()
                company = str(item.get("employer_name") or "").strip()
                url = str(item.get("job_apply_link") or item.get("job_google_link") or "").strip()
                if not (title and company and url):
                    continue
                city = item.get("job_city") or ""
                country = item.get("job_country") or ""
                loc = ", ".join(p for p in (city, item.get("job_state") or "", country) if p) or "India"
                desc = str(item.get("job_description") or "").strip()
                s_min = item.get("job_min_salary")
                s_max = item.get("job_max_salary")
                curr = item.get("job_salary_currency") or "INR"
                sal_text = f"{curr} {s_min} - {s_max}" if (s_min or s_max) else None
                jobs.append(
                    DiscoveredJobPayload(
                        source_name=self.name,
                        source_job_id=str(item.get("job_id") or ""),
                        source_url=str(item.get("job_google_link") or url),
                        apply_url=url,
                        company_website=item.get("employer_website") or None,
                        title=title,
                        company=company,
                        location=loc,
                        domain=infer_domain(title, desc),
                        job_type=infer_job_type(title, desc, str(item.get("job_employment_type") or "")),
                        work_mode=infer_work_mode(loc, title, desc, remote_hint=bool(item.get("job_is_remote")) if item.get("job_is_remote") is not None else None),
                        is_paid=True if (s_min or s_max) else infer_is_paid(sal_text, desc),
                        salary_text=sal_text,
                        salary_min=float(s_min) if s_min else None,
                        salary_max=float(s_max) if s_max else None,
                        salary_currency=curr if (s_min or s_max) else None,
                        description_text=desc,
                        skills=extract_skills(f"{title} {desc}", item.get("job_required_skills") or []),
                        posted_at=parse_iso_datetime(item.get("job_posted_at_datetime_utc") or item.get("job_posted_at_timestamp")),
                    )
                )
            return SourceFetchResult(source_name=self.name, status="ok" if jobs else "empty", jobs=jobs)
        except Exception as exc:
            return SourceFetchResult(source_name=self.name, status="error", error=str(exc))
