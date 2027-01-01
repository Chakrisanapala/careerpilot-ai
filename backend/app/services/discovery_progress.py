from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class DiscoveryProgressState:
    run_id: int
    status: str = "running"  # running | completed | completed_with_errors | cancelled | error
    total_sources: int = 0
    completed_sources: int = 0
    current_source: str = ""
    jobs_found: int = 0
    jobs_added: int = 0
    duplicates_skipped: int = 0
    source_results: dict[str, Any] = field(default_factory=dict)
    error_summary: Optional[str] = None
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)

    def to_dict(self) -> dict[str, Any]:
        pct = int((self.completed_sources / max(self.total_sources, 1)) * 100) if self.total_sources else 0
        return {
            "run_id": self.run_id,
            "status": self.status,
            "progress_pct": 100 if self.status in ("completed", "completed_with_errors", "cancelled", "error") else pct,
            "total_sources": self.total_sources,
            "completed_sources": self.completed_sources,
            "current_source": self.current_source,
            "jobs_found": self.jobs_found,
            "jobs_added": self.jobs_added,
            "duplicates_skipped": self.duplicates_skipped,
            "cancel_requested": self.cancel_event.is_set(),
            "sources": self.source_results,
            "error_summary": self.error_summary,
        }


_ACTIVE_RUNS: dict[int, DiscoveryProgressState] = {}


def register_run(run_id: int, total_sources: int) -> DiscoveryProgressState:
    state = DiscoveryProgressState(run_id=run_id, total_sources=total_sources)
    _ACTIVE_RUNS[run_id] = state
    return state


def get_run_state(run_id: int) -> Optional[DiscoveryProgressState]:
    return _ACTIVE_RUNS.get(run_id)


def request_cancel(run_id: int) -> bool:
    state = _ACTIVE_RUNS.get(run_id)
    if not state or state.status != "running":
        return False
    state.cancel_event.set()
    return True
