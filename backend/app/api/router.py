from __future__ import annotations

from fastapi import APIRouter

from app.api import analytics, applications, auth, copilot, dashboard, emails, fraud, gmail, health, intelligence, jobs, resumes, settings

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(jobs.router)
api_router.include_router(fraud.router)
api_router.include_router(emails.router)
api_router.include_router(resumes.router)
api_router.include_router(gmail.router)
api_router.include_router(applications.router)
api_router.include_router(analytics.router)
api_router.include_router(settings.router)
api_router.include_router(intelligence.router)
api_router.include_router(copilot.router)
