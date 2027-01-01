from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _build_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    eng = create_engine(
        database_url,
        connect_args=connect_args,
        future=True,
        pool_pre_ping=True,
    )
    if database_url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return eng


settings = get_settings()
engine = _build_engine(settings.resolved_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _apply_additive_sqlite_migrations() -> None:
    """Safely add new columns to existing SQLite tables without destroying data."""
    if not str(engine.url).startswith("sqlite"):
        return
    job_columns = {
        "first_seen_at": "DATETIME",
        "last_seen_at": "DATETIME",
        "repost_count": "INTEGER NOT NULL DEFAULT 0",
        "ghost_score": "FLOAT",
        "ghost_classification": "VARCHAR(40)",
        "ghost_evidence_json": "TEXT NOT NULL DEFAULT '[]'",
        "care_score": "FLOAT",
        "care_tier": "VARCHAR(40)",
        "care_recommendation": "VARCHAR(64)",
        "care_breakdown_json": "TEXT NOT NULL DEFAULT '{}'",
    }
    with engine.begin() as conn:
        rows = conn.exec_driver_sql("PRAGMA table_info(jobs)").fetchall()
        existing = {r[1] for r in rows}
        for col_name, col_def in job_columns.items():
            if col_name not in existing:
                conn.exec_driver_sql(f"ALTER TABLE jobs ADD COLUMN {col_name} {col_def}")


def init_db() -> None:
    from app.models import entities  # noqa: F401 — ensure models registered

    Base.metadata.create_all(bind=engine)
    _apply_additive_sqlite_migrations()
