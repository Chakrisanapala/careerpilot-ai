from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from sqlalchemy.orm import Session

from app.integrations.base import DiscoveredJobPayload, PoliteHttpClient
from app.integrations.company_careers import CompanyCareersConnector, extract_jsonld_jobs
from app.security import validate_external_url
from app.services.job_discovery import upsert_discovered_job
from app.services.preferences import get_effective_preferences
from app.utils import extract_skills, infer_domain, infer_job_type, infer_work_mode, parse_iso_datetime, strip_html

HIRING_KEYWORDS = ("hiring", "intern", "fresher", "engineer", "developer", "analyst", "opening", "career", "role", "join our team")


def parse_hiring_rss(xml_text: str, feed_url: str, *, limit: int = 20) -> list[DiscoveredJobPayload]:
    """Parse authorized public RSS/Atom feeds for hiring announcements (defensive XML parse)."""
    jobs: list[DiscoveredJobPayload] = []
    # Disallow DTD/ENTITY expansions for XXE safety
    if "<!ENTITY" in xml_text.upper() or "<!DOCTYPE" in xml_text.upper():
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    items = root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for item in items[:limit * 2]:
        title_el = item.find("title")
        if title_el is None:
            title_el = item.find("{http://www.w3.org/2005/Atom}title")
        link_el = item.find("link")
        if link_el is None:
            link_el = item.find("{http://www.w3.org/2005/Atom}link")
        desc_el = item.find("description")
        if desc_el is None:
            desc_el = item.find("{http://www.w3.org/2005/Atom}summary")
        date_el = item.find("pubDate")
        if date_el is None:
            date_el = item.find("{http://www.w3.org/2005/Atom}updated")

        title = (title_el.text or "").strip() if title_el is not None else ""
        if not title:
            continue
        desc_raw = (desc_el.text or "") if desc_el is not None else ""
        desc_text = strip_html(desc_raw)
        if not any(kw in f"{title} {desc_text[:300]}".lower() for kw in HIRING_KEYWORDS):
            continue

        link = ""
        if link_el is not None:
            link = (link_el.attrib.get("href") or link_el.text or "").strip()
        if not link.startswith(("http://", "https://")):
            continue

        # Attempt honest company extraction from "Company - Role" or fall back to feed host
        company = title.split(" - ")[0].strip()[:80] if " - " in title else (
            title.split(" at ")[-1].strip()[:80] if " at " in title else "Startup Feed Announcement"
        )
        jobs.append(
            DiscoveredJobPayload(
                source_name="hidden_opportunity_feed",
                source_url=link,
                apply_url=link,
                title=title[:260],
                company=company,
                location="Check announcement",
                domain=infer_domain(title, desc_text),
                job_type=infer_job_type(title, desc_text),
                work_mode=infer_work_mode("", title, desc_text),
                description_raw=desc_raw,
                description_text=desc_text,
                skills=extract_skills(f"{title} {desc_text}"),
                posted_at=parse_iso_datetime(date_el.text if date_el is not None else None),
            )
        )
        if len(jobs) >= limit:
            break
    return jobs


async def scan_hidden_opportunities(
    db: Session,
    *,
    career_urls: list[str] | None = None,
    rss_feeds: list[str] | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Scan legitimate company career pages (JSON-LD) and configured public RSS/Atom hiring feeds."""
    prefs = get_effective_preferences(db)
    target_urls = career_urls if career_urls is not None else prefs.get("company_career_urls", [])
    target_feeds = rss_feeds if rss_feeds is not None else prefs.get("hidden_opportunity_feeds", [])

    if not target_urls and not target_feeds:
        return {
            "status": "configuration_required",
            "found": 0,
            "added": 0,
            "duplicates": 0,
            "notes": [
                "Add official company career URLs or authorized public startup RSS/Atom hiring feeds in Settings → Hidden Opportunity Finder."
            ],
            "errors": [],
        }

    found = 0
    added = 0
    duplicates = 0
    notes: list[str] = []
    errors: list[str] = []

    async with PoliteHttpClient() as client:
        if target_urls:
            res = await CompanyCareersConnector().fetch_jobs(
                client, query="", location="India", limit=limit, career_urls=target_urls
            )
            if res.note:
                notes.append(res.note)
            if res.error:
                errors.append(res.error)
            for payload in res.jobs:
                found += 1
                _, is_new = upsert_discovered_job(db, payload, auto_verify=True, perform_dns=True)
                if is_new:
                    added += 1
                else:
                    duplicates += 1

        for feed_url in target_feeds:
            ok, reason = validate_external_url(feed_url, resolve_dns=False)
            if not ok:
                errors.append(f"Blocked unsafe feed URL {feed_url}: {reason}")
                continue
            try:
                resp = await client.get(feed_url, respect_robots=True)
                if "xml" in resp.headers.get("content-type", "").lower() or resp.text.lstrip().startswith("<"):
                    feed_jobs = parse_hiring_rss(resp.text, feed_url, limit=limit)
                    if not feed_jobs:
                        feed_jobs = extract_jsonld_jobs(resp.text, feed_url, source_name="hidden_opportunity_page")
                    for payload in feed_jobs:
                        found += 1
                        _, is_new = upsert_discovered_job(db, payload, auto_verify=True, perform_dns=True)
                        if is_new:
                            added += 1
                        else:
                            duplicates += 1
                    notes.append(f"Scanned {feed_url}: {len(feed_jobs)} hiring item(s).")
            except Exception as exc:
                errors.append(f"{feed_url}: {exc}")

    db.commit()
    return {
        "status": "ok" if (found > 0 or not errors) else "error",
        "found": found,
        "added": added,
        "duplicates": duplicates,
        "notes": notes,
        "errors": errors,
    }
