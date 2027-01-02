from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["GMAIL_DRY_RUN"] = "true"
os.environ["DISCOVERY_SCHEDULER_ENABLED"] = "false"

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def db_session(tmp_path: Path):
    """Isolated in-memory SQLite session with foreign keys enforced for tests."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session, tmp_path: Path, monkeypatch):
    """Authenticated FastAPI TestClient wired to isolated test DB and temp resume directory."""
    from app.services.auth_service import reset_rate_limits

    reset_rate_limits()
    resumes_dir = tmp_path / "resumes"
    resumes_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GMAIL_DRY_RUN", "true")
    get_settings.cache_clear()

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr("app.main.init_db", lambda: None)
    with TestClient(app) as tc:
        reg = tc.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test Owner",
                "email": "test-owner@example.com",
                "password": "StrongPassword!123",
                "confirm_password": "StrongPassword!123",
            },
        )
        assert reg.status_code == 200, reg.text
        csrf = reg.json().get("csrf_token")
        if csrf:
            tc.headers.update({"X-CSRF-Token": csrf})
        yield tc
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture()
def anon_client(db_session, tmp_path: Path, monkeypatch):
    """Unauthenticated FastAPI TestClient for testing 401/auth/CSRF flows."""
    from app.services.auth_service import reset_rate_limits

    reset_rate_limits()
    resumes_dir = tmp_path / "resumes"
    resumes_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GMAIL_DRY_RUN", "true")
    get_settings.cache_clear()

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    monkeypatch.setattr("app.main.init_db", lambda: None)
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    get_settings.cache_clear()
