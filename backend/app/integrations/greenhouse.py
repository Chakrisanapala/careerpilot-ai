from __future__ import annotations

import re
from typing import Any

from app.config import get_settings
from app.integrations.base import DiscoveredJobPayload, JobSourceConnector, PoliteHttpClient, SourceFetchResult
from app.utils import extract_skills, infer_domain, infer_is_paid, infer_job_type, infer_work_mode, parse_iso_datetime, strip_html

_VALID_SLUG = re.compile(r"^[a-zA-Z0-9_-]{2,80}$")


class GreenhouseConnector(JobSourceConnector):
    """Official public Greenhouse Job Board API for user-configured real company boards."""

    name = "greenhouse"
    display_name = "Greenhouse ATS (Public Company Boards)"
    requires_key = False

    def is_configured(self) -> bool:
        return len(get_settings().greenhouse_board_list) > 0

    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str,
        location: str,
        limit: int = 25,
        **kwargs: Any,
    ) -> SourceFetchResult:
        boards: list[str] = kwargs.get("boards") or get_settings().greenhouse_board_list
        boards = [b.strip() for b in boards if _VALID_SLUG.match(b.strip())]
        if not boards:
            return SourceFetchResult(
                source_name=self.name,
                status="configuration_required",
                note="Configure GREENHOUSE_BOARDS in .env or Settings with real company board tokens (e.g. razorpay, stripe).",
            )
        q_tokens = [t.lower() for t in (query or "").split() if len(t) >= 2]
        loc_tokens = [t.lower() for t in (location or "").split() if len(t) >= 2]
        jobs: list[DiscoveredJobPayload] = []
        errors: list[str] = []
        for board in boards:
            url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
            try:
                resp = await client.get(url, params={"content": "true"})
                data = resp.json()
                for item in data.get("jobs") or []:
                    title = str(item.get("title") or "").strip()
                    job_url = str(item.get("absolute_url") or "").strip()
                    if not (title and job_url):
                        continue
                    loc_obj = item.get("location") or {}
                    loc_name = str(loc_obj.get("name") or "Not specified").strip()
                    raw_desc = str(item.get("content") or "")
                    desc_text = strip_html(raw_desc)
                    hay = f"{title} {loc_name} {desc_text[:500]}".lower()
                    if q_tokens and not any(tok in hay for tok in q_tokens):
                        continue
                    if loc_tokens and "india" not in loc_tokens and not any(tok in loc_name.lower() for tok in loc_tokens):
                        continue
                    jobs.append(
                        DiscoveredJobPayload(
                            source_name=self.name,
                            source_job_id=f"{board}:{item.get('id')}",
                            source_url=job_url,
                            apply_url=job_url,
                            company_website=f"https://boards.greenhouse.io/{board}",
                            title=title,
                            company=board.replace("-", " ").replace("_", " ").title(),
                            location=loc_name,
                            domain=infer_domain(title, desc_text),
                            job_type=infer_job_type(title, desc_text),
                            work_mode=infer_work_mode(loc_name, title, desc_text),
                            is_paid=infer_is_paid(None, desc_text),
                            description_raw=raw_desc,
                            description_text=desc_text,
                            skills=extract_skills(f"{title} {desc_text}"),
                            posted_at=parse_iso_datetime(item.get("updated_at")),
                        )
                    )
                    if len(jobs) >= limit:
                        break
            except Exception as exc:
                errors.append(f"{board}: {exc}")
        return SourceFetchResult(
            source_name=self.name,
            status="ok" if jobs else ("error" if errors and not jobs else "empty"),
            jobs=jobs,
            error="; ".join(errors) if errors else None,
            note=f"Queried {len(boards)} Greenhouse board(s).",
        )
