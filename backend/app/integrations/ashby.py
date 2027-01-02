from __future__ import annotations

from typing import Optional

from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_job_type, infer_work_mode, parse_iso_datetime, strip_html


class AshbyConnector(JobSourceConnector):
    """Public Ashby job board connector (https://api.ashbyhq.com/posting-api/job-board/{org})."""

    name = "ashby"
    display_name = "Ashby Public Job Boards"
    requires_key = False

    def is_configured(self) -> bool:
        return True

    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str = "",
        location: str = "",
        limit: int = 25,
        posted_within_days: Optional[int] = None,
        boards: list[str] | None = None,
        companies: list[str] | None = None,
        career_urls: list[str] | None = None,
    ) -> SourceFetchResult:
        orgs = [b.strip() for b in (companies or boards or []) if b.strip()]
        if not orgs:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Add Ashby company board slugs in Settings → Advanced Settings to query public Ashby boards.",
            )

        q_low = (query or "").strip().lower()
        items: list[DiscoveredJobPayload] = []
        errors: list[str] = []

        for org in orgs[:6]:
            url = f"https://api.ashbyhq.com/posting-api/job-board/{org}"
            try:
                resp = await client.get_json(url, respect_robots=False)
                postings = resp.get("jobs") or []
                for p in postings:
                    if len(items) >= limit:
                        break
                    title = str(p.get("title") or "").strip()
                    if not title:
                        continue
                    desc = strip_html(str(p.get("descriptionHtml") or p.get("descriptionPlain") or ""))
                    loc = str(p.get("location") or "Not specified")
                    if q_low and not any(tok in f"{title} {desc[:400]}".lower() for tok in q_low.split() if len(tok) >= 3):
                        continue
                    job_url = str(p.get("jobUrl") or p.get("applyUrl") or url)
                    is_rem = bool(p.get("isRemote"))
                    items.append(
                        DiscoveredJobPayload(
                            source_name=self.name,
                            source_job_id=str(p.get("id") or ""),
                            source_url=job_url,
                            apply_url=str(p.get("applyUrl") or job_url),
                            title=title,
                            company=org.replace("-", " ").title(),
                            domain=infer_domain(title, desc),
                            job_type=infer_job_type(title, desc, str(p.get("employmentType") or "")),
                            work_mode=infer_work_mode(loc, title, desc, remote_hint=is_rem),
                            location=loc,
                            description_text=desc,
                            skills=extract_skills(f"{title} {desc}"),
                            posted_at=parse_iso_datetime(p.get("publishedAt")),
                        )
                    )
            except Exception as exc:
                errors.append(f"{org}: {type(exc).__name__}")

        return SourceFetchResult(
            source_name=self.name,
            status="ok" if not errors or items else "error",
            jobs=items,
            error="; ".join(errors) if errors else None,
        )
