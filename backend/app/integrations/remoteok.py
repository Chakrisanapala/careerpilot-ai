from __future__ import annotations

from typing import Any

from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, parse_iso_datetime, strip_html


class RemoteOKConnector(JobSourceConnector):
    """Public RemoteOK JSON API (no key required; attribution preserved via source_url)."""

    name = "remoteok"
    display_name = "RemoteOK (Public JSON Feed)"
    requires_key = False
    ENDPOINT = "https://remoteok.com/api"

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
            resp = await client.get(self.ENDPOINT, headers={"Accept": "application/json"})
            raw_list = resp.json()
            if not isinstance(raw_list, list):
                return SourceFetchResult(source_name=self.name, status="error", error="Unexpected response format")
            q_tokens = [tok.lower() for tok in (query or "").split() if len(tok) >= 2]
            jobs: list[DiscoveredJobPayload] = []
            for item in raw_list:
                if not isinstance(item, dict) or not item.get("position"):
                    continue
                title = str(item.get("position") or "").strip()
                company = str(item.get("company") or "").strip()
                url = str(item.get("url") or item.get("apply_url") or "").strip()
                if not (title and company and url):
                    continue
                raw_desc = str(item.get("description") or "")
                desc_text = strip_html(raw_desc)
                tags = [str(t) for t in (item.get("tags") or []) if t]
                haystack = f"{title} {company} {' '.join(tags)} {desc_text[:400]}".lower()
                if q_tokens and not any(tok in haystack for tok in q_tokens):
                    continue
                loc = str(item.get("location") or "Worldwide Remote").strip()
                sal_min = item.get("salary_min") or None
                sal_max = item.get("salary_max") or None
                salary_text = None
                if sal_min or sal_max:
                    salary_text = f"USD {sal_min or '?'} - {sal_max or '?'}/yr"
                jobs.append(
                    DiscoveredJobPayload(
                        source_name=self.name,
                        source_job_id=str(item.get("id") or ""),
                        source_url=url,
                        apply_url=str(item.get("apply_url") or url),
                        title=title,
                        company=company,
                        location=loc,
                        domain=infer_domain(title, desc_text, tags),
                        job_type=infer_job_type(title, desc_text),
                        work_mode="remote",
                        is_paid=True if (sal_min or sal_max) else infer_is_paid(salary_text, desc_text),
                        salary_text=salary_text,
                        salary_min=float(sal_min) if sal_min else None,
                        salary_max=float(sal_max) if sal_max else None,
                        salary_currency="USD" if (sal_min or sal_max) else None,
                        description_raw=raw_desc,
                        description_text=desc_text,
                        skills=extract_skills(f"{title} {desc_text}", tags),
                        posted_at=parse_iso_datetime(item.get("date") or item.get("epoch")),
                    )
                )
                if len(jobs) >= limit:
                    break
            return SourceFetchResult(
                source_name=self.name,
                status="ok" if jobs else "empty",
                jobs=jobs,
                note="Public RemoteOK feed with attribution URL preserved.",
            )
        except Exception as exc:
            return SourceFetchResult(source_name=self.name, status="error", error=str(exc))
