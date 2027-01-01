from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.config import get_settings
from app.security import validate_external_url

logger = logging.getLogger(__name__)


@dataclass
class DiscoveredJobPayload:
    source_name: str
    source_url: str
    title: str
    company: str
    source_job_id: Optional[str] = None
    apply_url: Optional[str] = None
    company_website: Optional[str] = None
    location: str = "Not specified"
    domain: Optional[str] = None
    job_type: Optional[str] = None
    work_mode: Optional[str] = None
    is_paid: Optional[bool] = None
    salary_text: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    description_raw: Optional[str] = None
    description_text: str = ""
    skills: list[str] = field(default_factory=list)
    education_req: Optional[str] = None
    experience_req: Optional[str] = None
    posted_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    extracted_emails: list[dict[str, str]] = field(default_factory=list)


@dataclass
class SourceFetchResult:
    source_name: str
    status: str  # ok | configuration_required | error | skipped_robots | empty
    jobs: list[DiscoveredJobPayload] = field(default_factory=list)
    error: Optional[str] = None
    note: Optional[str] = None


class PoliteHttpClient:
    """Async HTTPX wrapper with per-domain throttling, retries, timeout, and robots.txt checks."""

    def __init__(self, min_domain_interval: float = 0.6):
        self.settings = get_settings()
        self.min_domain_interval = min_domain_interval
        self._domain_locks: dict[str, asyncio.Lock] = {}
        self._last_request_ts: dict[str, float] = {}
        self._robots_cache: dict[str, tuple[float, Optional[RobotFileParser]]] = {}
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "PoliteHttpClient":
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.settings.discovery_timeout_seconds),
            follow_redirects=True,
            headers={
                "User-Agent": self.settings.discovery_user_agent,
                "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
            },
        )
        return self

    async def __aexit__(self, *_args: Any) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _throttle(self, url: str) -> None:
        domain = urlparse(url).netloc.lower()
        if not domain:
            return
        lock = self._domain_locks.setdefault(domain, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            elapsed = now - self._last_request_ts.get(domain, 0.0)
            if elapsed < self.min_domain_interval:
                await asyncio.sleep(self.min_domain_interval - elapsed)
            self._last_request_ts[domain] = time.monotonic()

    async def is_allowed_by_robots(self, url: str) -> bool:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False
        origin = f"{parsed.scheme}://{parsed.netloc}"
        now = time.monotonic()
        cached = self._robots_cache.get(origin)
        if cached and (now - cached[0]) < 3600:
            rp = cached[1]
            return True if rp is None else rp.can_fetch(self.settings.discovery_user_agent, url)

        robots_url = f"{origin}/robots.txt"
        rp: Optional[RobotFileParser] = None
        try:
            assert self._client is not None
            await self._throttle(robots_url)
            resp = await self._client.get(robots_url, timeout=8.0)
            if resp.status_code == 200:
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
        except Exception:
            rp = None
        self._robots_cache[origin] = (now, rp)
        return True if rp is None else rp.can_fetch(self.settings.discovery_user_agent, url)

    async def head_or_get_status(self, url: str, *, respect_robots: bool = False) -> httpx.Response:
        """Public SSRF-safe, throttled availability probe (HEAD with GET fallback on 403/405)."""
        assert self._client is not None, "PoliteHttpClient must be used inside async with"
        ok, reason = validate_external_url(url, resolve_dns=False)
        if not ok:
            raise ValueError(f"Blocked unsafe URL ({reason}): {url}")
        if respect_robots and not await self.is_allowed_by_robots(url):
            raise PermissionError(f"Blocked by robots.txt policy: {url}")
        await self._throttle(url)
        resp = await self._client.head(url, timeout=10.0)
        if resp.status_code in (403, 405):
            await self._throttle(url)
            resp = await self._client.get(url, timeout=12.0)
        return resp

    async def get(
        self,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        respect_robots: bool = False,
    ) -> httpx.Response:
        assert self._client is not None, "PoliteHttpClient must be used inside async with"
        ok, reason = validate_external_url(url, resolve_dns=False)
        if not ok:
            raise ValueError(f"Blocked unsafe URL ({reason}): {url}")
        if respect_robots and not await self.is_allowed_by_robots(url):
            raise PermissionError(f"Blocked by robots.txt policy: {url}")

        retries = self.settings.discovery_max_retries
        last_exc: Optional[Exception] = None
        for attempt in range(retries + 1):
            try:
                await self._throttle(url)
                resp = await self._client.get(url, params=params, headers=headers)
                if resp.status_code in (429, 502, 503, 504) and attempt < retries:
                    await asyncio.sleep(1.2 * (2**attempt))
                    continue
                resp.raise_for_status()
                return resp
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                status_code = getattr(getattr(exc, "response", None), "status_code", None)
                if status_code in (400, 401, 403, 404):
                    raise
                if attempt < retries:
                    await asyncio.sleep(1.0 * (2**attempt))
                    continue
                raise
        raise RuntimeError(f"Request failed for {url}: {last_exc}")


class JobSourceConnector(ABC):
    name: str
    display_name: str
    requires_key: bool = False

    @abstractmethod
    def is_configured(self) -> bool:
        ...

    @abstractmethod
    async def fetch_jobs(
        self,
        client: PoliteHttpClient,
        *,
        query: str,
        location: str,
        limit: int = 25,
        **kwargs: Any,
    ) -> SourceFetchResult:
        ...
