from __future__ import annotations

import logging
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import get_settings
from app.database import SessionLocal
from app.services.job_discovery import run_discovery

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None


async def _scheduled_discovery_job() -> None:
    logger.info("Running scheduled job discovery task...")
    db = SessionLocal()
    try:
        await run_discovery(db, query="intern fresher", location="India", max_per_source=15, auto_verify=True)
    except Exception as exc:
        logger.error("Scheduled discovery failed: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    global _scheduler
    settings = get_settings()
    if not settings.discovery_scheduler_enabled:
        logger.info("APScheduler disabled via DISCOVERY_SCHEDULER_ENABLED=false.")
        return
    if _scheduler and _scheduler.running:
        return
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _scheduled_discovery_job,
        "interval",
        hours=settings.discovery_interval_hours,
        id="careerpilot_periodic_discovery",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("APScheduler started (interval=%sh).", settings.discovery_interval_hours)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def get_scheduler_status() -> dict[str, object]:
    running = bool(_scheduler and _scheduler.running)
    jobs = []
    if running and _scheduler:
        for j in _scheduler.get_jobs():
            jobs.append({"id": j.id, "next_run_time": j.next_run_time.isoformat() if j.next_run_time else None})
    return {
        "enabled_in_env": get_settings().discovery_scheduler_enabled,
        "running": running,
        "interval_hours": get_settings().discovery_interval_hours,
        "jobs": jobs,
    }
