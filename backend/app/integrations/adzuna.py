from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode, parse_iso_datetime


class AdzunaConnector(JobSourceConnector):
    """Official Adzuna Jobs API — India ('in') endpoint. Requires ADZUNA_APP_ID & ADZUNA_APP_KEY."""

    name = "adzuna"
    display_name = "Adzuna Jobs API (India)"
    requires_key = True
    ENDPOINT = "https://api.adzuna.com/v1/api/jobs/in/search/1"

    def is_configured(self) -> bool:
        return get_settings().adzuna_configured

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
        if not settings.adzuna_configured:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env to enable live India job search via Adzuna.",
            )
        try:
            params: dict[str, Any] = {
                "app_id": settings.adzuna_app_id,
                "app_key": settings.adzuna_app_key,
                "results_per_page": min(max(limit, 5), 50),
                "what": query or "fresher intern",
                "sort_by": "date",
            }
            if location and location.lower() not in ("india", "all", ""):
                params["where"] = location
            posted_days = kwargs.get("posted_within_days")
            if posted_days:
                params["max_days_old"] = int(posted_days)
            resp = await client.get(self.ENDPOINT, params=params)
            data = resp.json()
            jobs: list[DiscoveredJobPayload] = []
            for item in data.get("results") or []:
                title = str(item.get("title") or "").strip()
                company = str((item.get("company") or {}).get("display_name") or "").strip()
                url = str(item.get("redirect_url") or "").strip()
                if not (title and company and url):
                    continue
                loc = str((item.get("location") or {}).get("display_name") or "India").strip()
                desc = str(item.get("description") or "").strip()
                s_min = item.get("salary_min")
                s_max = item.get("salary_max")
                sal_text = f"INR {int(s_min)} - {int(s_max)}" if (s_min or s_max) else None
                cat_label = str((item.get("category") or {}).get("label") or "")
                jobs.append(
                    DiscoveredJobPayload(
                        source_name=self.name,
                        source_job_id=str(item.get("id") or ""),
                        source_url=url,
                        apply_url=url,
                        title=title,
                        company=company,
                        location=loc,
                        domain=cat_label or infer_domain(title, desc),
                        job_type=infer_job_type(title, desc, str(item.get("contract_type") or "")),
                        work_mode=infer_work_mode(loc, title, desc),
                        is_paid=True if (s_min or s_max) else infer_is_paid(sal_text, desc),
                        salary_text=sal_text,
                        salary_min=float(s_min) if s_min else None,
                        salary_max=float(s_max) if s_max else None,
                        salary_currency="INR" if (s_min or s_max) else None,
                        description_text=desc,
                        skills=extract_skills(f"{title} {desc}"),
                        posted_at=parse_iso_datetime(item.get("created")),
                    )
                )
            return SourceFetchResult(source_name=self.name, status="ok" if jobs else "empty", jobs=jobs)
        except Exception as exc:
            return SourceFetchResult(source_name=self.name, status="error", error=str(exc))
