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


def _add_missing_columns(conn, table_name: str, columns: dict[str, str]) -> None:
    rows = conn.exec_driver_sql(f"PRAGMA table_info('{table_name}')").fetchall()
    if not rows:
        return
    existing = {r[1] for r in rows}
    for col_name, col_def in columns.items():
        if col_name not in existing:
            conn.exec_driver_sql(f"ALTER TABLE '{table_name}' ADD COLUMN '{col_name}' {col_def}")


def _migrate_applications_unique_index(conn) -> None:
    """Replace legacy global UNIQUE(job_id, recipient_email) with per-user uniqueness without data loss."""
    idx_rows = conn.exec_driver_sql("PRAGMA index_list('applications')").fetchall()
    needs_rebuild = False
    for r in idx_rows:
        idx_name = r[1]
        if idx_name in ("uq_app_job_recipient", "uq_app_job_portal_active"):
            needs_rebuild = True
            break
    if not needs_rebuild:
        sql_row = conn.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='applications'"
        ).fetchone()
        if sql_row and "uq_app_job_recipient" in (sql_row[0] or ""):
            needs_rebuild = True
    if not needs_rebuild:
        return

    conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        conn.exec_driver_sql("DROP TABLE IF EXISTS applications_new")
        cols_info = conn.exec_driver_sql("PRAGMA table_info('applications')").fetchall()
        old_cols = [c[1] for c in cols_info]
        conn.exec_driver_sql("""
            CREATE TABLE applications_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE RESTRICT,
                resume_id INTEGER REFERENCES resumes(id) ON DELETE SET NULL,
                resume_filename_snapshot VARCHAR(255),
                recipient_email VARCHAR(254),
                application_channel VARCHAR(24) NOT NULL DEFAULT 'email',
                status VARCHAR(36) NOT NULL DEFAULT 'discovered',
                is_dry_run BOOLEAN NOT NULL DEFAULT 0,
                approved_at DATETIME,
                approved_by VARCHAR(120),
                sent_at DATETIME,
                gmail_message_id VARCHAR(180),
                gmail_thread_id VARCHAR(180),
                last_evidence_note TEXT,
                last_error TEXT,
                notes TEXT,
                is_test_fixture BOOLEAN NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                CONSTRAINT uq_app_user_job_recipient UNIQUE (owner_user_id, job_id, recipient_email)
            )
        """)
        new_cols = {c[1] for c in conn.exec_driver_sql("PRAGMA table_info('applications_new')").fetchall()}
        shared = [c for c in old_cols if c in new_cols]
        col_list = ", ".join(f"'{c}'" for c in shared)
        conn.exec_driver_sql(f"INSERT INTO applications_new ({col_list}) SELECT {col_list} FROM applications")
        conn.exec_driver_sql("DROP TABLE applications")
        conn.exec_driver_sql("ALTER TABLE applications_new RENAME TO applications")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_app_user_job_portal_active "
            "ON applications(owner_user_id, job_id) WHERE application_channel = 'portal'"
        )
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_applications_owner_user_id ON applications(owner_user_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_applications_job_id ON applications(job_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_applications_status ON applications(status)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_applications_gmail_message_id ON applications(gmail_message_id)")
    finally:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def _migrate_gmail_accounts_unique_index(conn) -> None:
    """Replace global UNIQUE(email) on gmail_accounts with UNIQUE(owner_user_id, email)."""
    sql_row = conn.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='gmail_accounts'"
    ).fetchone()
    ddl = sql_row[0] if sql_row else ""
    if "uq_gmail_user_email" in ddl or not ddl:
        return
    # Only rebuild if legacy email had UNIQUE
    idx_rows = conn.exec_driver_sql("PRAGMA index_list('gmail_accounts')").fetchall()
    has_legacy_email_unique = False
    for r in idx_rows:
        if r[2]:  # unique flag
            ic = [x[2] for x in conn.exec_driver_sql(f"PRAGMA index_info('{r[1]}')").fetchall()]
            if ic == ["email"]:
                has_legacy_email_unique = True
                break
    if not has_legacy_email_unique:
        return

    conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        conn.exec_driver_sql("DROP TABLE IF EXISTS gmail_accounts_new")
        old_cols = [c[1] for c in conn.exec_driver_sql("PRAGMA table_info('gmail_accounts')").fetchall()]
        conn.exec_driver_sql("""
            CREATE TABLE gmail_accounts_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                email VARCHAR(254) NOT NULL,
                scopes_json TEXT NOT NULL DEFAULT '[]',
                reply_tracking_enabled BOOLEAN NOT NULL DEFAULT 0,
                encrypted_access_token TEXT,
                encrypted_refresh_token TEXT,
                token_expiry DATETIME,
                connected_at DATETIME NOT NULL,
                last_sync_at DATETIME,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                daily_sent_count INTEGER NOT NULL DEFAULT 0,
                daily_sent_date VARCHAR(16),
                CONSTRAINT uq_gmail_user_email UNIQUE (owner_user_id, email)
            )
        """)
        new_cols = {c[1] for c in conn.exec_driver_sql("PRAGMA table_info('gmail_accounts_new')").fetchall()}
        shared = [c for c in old_cols if c in new_cols]
        col_list = ", ".join(f"'{c}'" for c in shared)
        conn.exec_driver_sql(f"INSERT INTO gmail_accounts_new ({col_list}) SELECT {col_list} FROM gmail_accounts")
        conn.exec_driver_sql("DROP TABLE gmail_accounts")
        conn.exec_driver_sql("ALTER TABLE gmail_accounts_new RENAME TO gmail_accounts")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_gmail_accounts_owner_user_id ON gmail_accounts(owner_user_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_gmail_accounts_email ON gmail_accounts(email)")
    finally:
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def _quarantine_legacy_owner_data(conn) -> None:
    """Assign any pre-auth rows (owner_user_id IS NULL) to a locked non-loginable legacy placeholder.

    Prevents newly registered users from ever inheriting existing owner resumes, applications,
    profile preferences, or Gmail credentials. Owner claims them explicitly via scripts/claim_legacy_workspace.py.
    """
    import json
    from datetime import datetime, timezone

    private_tables = [
        "resumes",
        "applications",
        "email_drafts",
        "gmail_accounts",
        "send_logs",
        "discovery_runs",
        "care_evaluations",
        "inbox_messages",
        "interview_preps",
        "outcome_feedback",
    ]
    has_unclaimed = False
    for tbl in private_tables:
        row = conn.exec_driver_sql(
            f"SELECT 1 FROM '{tbl}' WHERE owner_user_id IS NULL LIMIT 1"
        ).fetchone()
        if row:
            has_unclaimed = True
            break
    legacy_prof_row = conn.exec_driver_sql(
        "SELECT value_json FROM app_settings WHERE key='user_profile'"
    ).fetchone()
    if legacy_prof_row:
        has_unclaimed = True
    if not has_unclaimed:
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    legacy_user = conn.exec_driver_sql(
        "SELECT id FROM users WHERE email='legacy-owner@local.invalid'"
    ).fetchone()
    if legacy_user:
        legacy_id = legacy_user[0]
    else:
        conn.exec_driver_sql(
            "INSERT INTO users (email, full_name, password_hash, is_email_verified, role, is_active, created_at, updated_at) "
            "VALUES ('legacy-owner@local.invalid', 'Legacy Workspace (Unclaimed)', '!LOCKED!', 0, 'legacy_locked', 0, ?, ?)",
            (now_iso, now_iso),
        )
        legacy_id = conn.exec_driver_sql(
            "SELECT id FROM users WHERE email='legacy-owner@local.invalid'"
        ).fetchone()[0]

    for tbl in private_tables:
        conn.exec_driver_sql(
            f"UPDATE '{tbl}' SET owner_user_id = ? WHERE owner_user_id IS NULL",
            (legacy_id,),
        )

    # Copy legacy app_settings['user_profile'] once into legacy user's profile
    if legacy_prof_row:
        exists_prof = conn.exec_driver_sql(
            "SELECT 1 FROM user_profiles WHERE user_id = ?", (legacy_id,)
        ).fetchone()
        if not exists_prof:
            try:
                p = json.loads(legacy_prof_row[0] or "{}")
            except Exception:
                p = {}
            conn.exec_driver_sql(
                "INSERT INTO user_profiles ("
                "user_id, display_name, education, university, graduation_year, cgpa, experience_level, "
                "preferred_roles_json, preferred_domains_json, preferred_industries_json, preferred_job_types_json, "
                "preferred_locations_json, preferred_work_modes_json, availability, "
                "willing_to_relocate, exclude_paid_training, exclude_registration_fee, exclude_suspicious, "
                "exclude_unpaid, exclude_senior, match_weights_json, notifications_enabled, "
                "onboarding_completed, onboarding_step, updated_at"
                ") VALUES (?, ?, ?, ?, ?, '', ?, '[]', ?, '[]', '[\"internship\", \"fresher\"]', ?, ?, ?, 1, 1, 1, 1, 0, 1, '{}', 1, ?, ?, ?)",
                (
                    legacy_id,
                    str(p.get("name") or "")[:180],
                    str(p.get("education") or "")[:240],
                    str(p.get("university") or "")[:240],
                    str(p.get("graduation_year") or "")[:16],
                    str(p.get("experience_level") or "student_fresher")[:40],
                    json.dumps([x for x in [p.get("primary_interest"), p.get("secondary_interest"), *(p.get("additional_interests") or [])] if x]),
                    json.dumps([p.get("location")] if p.get("location") else ["India"]),
                    json.dumps(p.get("work_preferences") or ["remote", "hybrid", "onsite"]),
                    str(p.get("availability") or "")[:120],
                    1 if p.get("onboarding_completed") else 0,
                    3 if p.get("onboarding_completed") else 1,
                    now_iso,
                ),
            )


def _apply_additive_sqlite_migrations() -> None:
    """Safely add new columns/indexes and multi-user ownership to existing SQLite tables without destroying data."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        _add_missing_columns(
            conn,
            "jobs",
            {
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
                "experience_level": "VARCHAR(40) NOT NULL DEFAULT 'unspecified'",
                "is_senior_role": "BOOLEAN NOT NULL DEFAULT 0",
            },
        )
        _add_missing_columns(
            conn,
            "resumes",
            {
                "owner_user_id": "INTEGER",
                "version": "INTEGER NOT NULL DEFAULT 1",
                "replaced_from_id": "INTEGER",
                "portfolio_url": "TEXT",
                "university": "VARCHAR(240)",
                "graduation_year": "VARCHAR(16)",
                "cgpa": "VARCHAR(32)",
                "soft_skills_json": "TEXT NOT NULL DEFAULT '[]'",
                "internships_json": "TEXT NOT NULL DEFAULT '[]'",
                "research_papers_json": "TEXT NOT NULL DEFAULT '[]'",
                "languages_json": "TEXT NOT NULL DEFAULT '[]'",
                "is_active": "BOOLEAN NOT NULL DEFAULT 1",
            },
        )
        _add_missing_columns(
            conn,
            "applications",
            {
                "owner_user_id": "INTEGER",
                "resume_filename_snapshot": "VARCHAR(255)",
                "is_dry_run": "BOOLEAN NOT NULL DEFAULT 0",
            },
        )
        _add_missing_columns(conn, "email_drafts", {"owner_user_id": "INTEGER"})
        _add_missing_columns(conn, "gmail_accounts", {"owner_user_id": "INTEGER"})
        _add_missing_columns(conn, "send_logs", {"owner_user_id": "INTEGER", "is_dry_run": "BOOLEAN NOT NULL DEFAULT 0"})
        _add_missing_columns(conn, "discovery_runs", {"owner_user_id": "INTEGER"})
        _add_missing_columns(conn, "care_evaluations", {"owner_user_id": "INTEGER"})
        _add_missing_columns(conn, "inbox_messages", {"owner_user_id": "INTEGER"})
        _add_missing_columns(conn, "interview_preps", {"owner_user_id": "INTEGER"})
        _add_missing_columns(conn, "outcome_feedback", {"owner_user_id": "INTEGER"})

        _migrate_applications_unique_index(conn)
        _migrate_gmail_accounts_unique_index(conn)
        _quarantine_legacy_owner_data(conn)

        # Performance indexes for multi-user dashboards & filtering
        for stmt in [
            "CREATE INDEX IF NOT EXISTS ix_jobs_active_posted ON jobs(is_active, is_test_fixture, posted_at)",
            "CREATE INDEX IF NOT EXISTS ix_jobs_senior ON jobs(is_senior_role, experience_level)",
            "CREATE INDEX IF NOT EXISTS ix_resumes_owner ON resumes(owner_user_id, is_default)",
            "CREATE INDEX IF NOT EXISTS ix_apps_owner_status ON applications(owner_user_id, status)",
            "CREATE INDEX IF NOT EXISTS ix_drafts_owner ON email_drafts(owner_user_id, job_id)",
            "CREATE INDEX IF NOT EXISTS ix_gmail_owner ON gmail_accounts(owner_user_id, is_active)",
            "CREATE INDEX IF NOT EXISTS ix_send_logs_owner ON send_logs(owner_user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_discovery_owner ON discovery_runs(owner_user_id, started_at)",
            "CREATE INDEX IF NOT EXISTS ix_inbox_owner ON inbox_messages(owner_user_id, received_at)",
        ]:
            conn.exec_driver_sql(stmt)


def init_db() -> None:
    from app.models import entities  # noqa: F401 — ensure models registered

    Base.metadata.create_all(bind=engine)
    _apply_additive_sqlite_migrations()
    try:
        from app.services.matching import backfill_job_seniority_flags

        with SessionLocal() as db:
            backfill_job_seniority_flags(db)
    except Exception:
        pass
