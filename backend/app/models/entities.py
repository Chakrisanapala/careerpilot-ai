from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


APPLICATION_STATUSES = [
    "discovered",
    "unverified",
    "verified",
    "shortlisted",
    "draft_ready",
    "approved",
    "sent",
    "delivery_failed",
    "reply_received",
    "assessment",
    "interview",
    "rejected",
    "selected",
]

FRAUD_CLASSIFICATIONS = [
    "high_confidence",
    "needs_manual_verification",
    "suspicious",
    "high_risk",
    "unverified",
]


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dedup_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_job_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    apply_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    company_website: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    title: Mapped[str] = mapped_column(String(280), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(220), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(120), nullable=False, default="General", index=True)
    job_type: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown", index=True)
    work_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown", index=True)
    location: Mapped[str] = mapped_column(String(220), nullable=False, default="Not specified", index=True)
    location_scope: Mapped[str] = mapped_column(String(32), nullable=False, default="other", index=True)

    is_paid: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    salary_text: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    salary_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)

    description_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    education_req: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    experience_req: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)

    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    availability_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unchecked")
    availability_http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Multi-user & role-level helpers (additive)
    experience_level: Mapped[str] = mapped_column(String(40), nullable=False, default="unspecified", index=True)
    is_senior_role: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    prompt_injection_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_test_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    # Ghost Job Detector columns (additive)
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    repost_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ghost_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ghost_classification: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    ghost_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    # CARE Ranking cached summary columns (additive)
    care_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)
    care_tier: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    care_recommendation: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    care_breakdown_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    sources: Mapped[list["JobSourceEvidence"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    fraud_assessments: Mapped[list["FraudAssessment"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    contacts: Mapped[list["RecruitmentContact"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    matches: Mapped[list["JobResumeMatch"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(back_populates="job")


class JobSourceEvidence(Base):
    __tablename__ = "job_source_evidence"
    __table_args__ = (
        UniqueConstraint("job_id", "source_name", "source_url", name="uq_job_source_url"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    job: Mapped["Job"] = relationship(back_populates="sources")


class FraudAssessment(Base):
    __tablename__ = "fraud_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    trust_score: Mapped[float] = mapped_column(Float, nullable=False)
    classification: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    rule_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    ml_fraud_probability: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ml_model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    transformer_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    transformer_model_name: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)

    website_status: Mapped[str] = mapped_column(String(48), nullable=False, default="not_checked")
    domain_match_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cross_source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    signals_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    job: Mapped["Job"] = relationship(back_populates="fraud_assessments")


class RecruitmentContact(Base):
    __tablename__ = "recruitment_contacts"
    __table_args__ = (
        UniqueConstraint("job_id", "email", name="uq_job_contact_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False, default="job_description")
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    published_evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_generic_role_inbox: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bounce_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_delivery_status: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    job: Mapped["Job"] = relationship(back_populates="contacts")
    verifications: Mapped[list["EmailVerification"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )


class EmailVerification(Base):
    __tablename__ = "email_verifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("recruitment_contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    syntax_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dns_resolves: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    mx_valid: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    mx_records_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    is_disposable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_free_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    company_domain_match: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    company_domain_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    duplicate_across_companies_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unverified", index=True)
    mailbox_caveat: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="MX verification confirms mail server routing only; it does not prove that a specific mailbox exists.",
    )
    notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    contact: Mapped["RecruitmentContact"] = relationship(back_populates="verifications")


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="General", index=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    replaced_from_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    candidate_name: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    github_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    portfolio_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    university: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    graduation_year: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    cgpa: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    education_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    soft_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    experience_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    internships_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    projects_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    certifications_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    achievements_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    research_papers_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    languages_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_test_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    matches: Mapped[list["JobResumeMatch"]] = relationship(
        back_populates="resume", cascade="all, delete-orphan"
    )


class JobResumeMatch(Base):
    __tablename__ = "job_resume_matches"
    __table_args__ = (
        UniqueConstraint("job_id", "resume_id", name="uq_job_resume_match"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)

    overall_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    semantic_score: Mapped[float] = mapped_column(Float, nullable=False)
    skills_score: Mapped[float] = mapped_column(Float, nullable=False)
    education_score: Mapped[float] = mapped_column(Float, nullable=False)
    eligibility_score: Mapped[float] = mapped_column(Float, nullable=False)
    scoring_engine: Mapped[str] = mapped_column(String(48), nullable=False, default="tfidf_fallback")

    matching_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    eligibility_concerns_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    job: Mapped["Job"] = relationship(back_populates="matches")
    resume: Mapped["Resume"] = relationship(back_populates="matches")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "job_id", "recipient_email", name="uq_app_user_job_recipient"),
        Index(
            "uq_app_user_job_portal_active",
            "owner_user_id",
            "job_id",
            unique=True,
            sqlite_where=text("application_channel = 'portal'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False, index=True)
    resume_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    resume_filename_snapshot: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True, index=True)
    application_channel: Mapped[str] = mapped_column(String(24), nullable=False, default="email")
    status: Mapped[str] = mapped_column(String(36), nullable=False, default="discovered", index=True)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    gmail_message_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True, index=True)
    gmail_thread_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    last_evidence_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    is_test_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    job: Mapped["Job"] = relationship(back_populates="applications")
    resume: Mapped[Optional["Resume"]] = relationship()
    events: Mapped[list["ApplicationEvent"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="ApplicationEvent.created_at"
    )
    drafts: Mapped[list["EmailDraft"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    send_logs: Mapped[list["SendLog"]] = relationship(back_populates="application")


class ApplicationEvent(Base):
    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    to_status: Mapped[str] = mapped_column(String(36), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="user")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="events")


class EmailDraft(Base):
    __tablename__ = "email_drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    recipient_email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    subject: Mapped[str] = mapped_column(String(320), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    generator_provider: Mapped[str] = mapped_column(String(48), nullable=False, default="template_fallback")
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    prompt_injection_flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    application: Mapped[Optional["Application"]] = relationship(back_populates="drafts")


class GmailAccount(Base):
    __tablename__ = "gmail_accounts"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "email", name="uq_gmail_user_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    scopes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    reply_tracking_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    encrypted_access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    encrypted_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expiry: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    daily_sent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_sent_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)


class SendLog(Base):
    __tablename__ = "send_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    is_dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    gmail_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="SET NULL"), nullable=True
    )
    draft_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("email_drafts.id", ondelete="SET NULL"), nullable=True
    )
    recipient_email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(320), nullable=False)
    attachment_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    gmail_message_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    gmail_thread_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="send_logs")


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    query: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    filters_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    sources_requested_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    source_results_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    jobs_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jobs_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    error_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class MLModelRun(Base):
    __tablename__ = "ml_model_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(180), nullable=False)
    dataset_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    train_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    precision: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recall: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    f1_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    roc_auc: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    false_negative_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confusion_matrix_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    artifact_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_test_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# ==============================================================================
# Stage 2–4 Intelligence, CARE Ranking, Multi-Agent Trace & Smart Inbox Entities
# ==============================================================================


class CompanyProfile(Base):
    """Recruitment DNA — evidence-based hiring profile per normalized company."""

    __tablename__ = "company_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_key: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(220), nullable=False)
    official_domain: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    official_website: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    website_status: Mapped[str] = mapped_column(String(48), nullable=False, default="not_checked")
    domain_trust_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    jobs_observed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    high_risk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    suspicious_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verified_email_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivery_failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    known_emails_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    known_sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    hiring_domains_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    first_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CareEvaluation(Base):
    """Context-Aware Recruitment Evaluation (CARE) traceable scoring record."""

    __tablename__ = "care_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[Optional[int]] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    is_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    total_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    tier: Mapped[str] = mapped_column(String(40), nullable=False)
    recommendation: Mapped[str] = mapped_column(String(64), nullable=False)
    override_triggered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    override_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    weights_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    components_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    missing_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    calibration_note: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Heuristic composite score (0-100). Not a calibrated statistical probability.",
    )
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class InboxMessage(Base):
    """Smart Inbox classified recruitment replies (requires separate gmail.readonly authorization)."""

    __tablename__ = "inbox_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    gmail_message_id: Mapped[str] = mapped_column(String(180), unique=True, nullable=False, index=True)
    gmail_thread_id: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sender_email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    classification: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    confidence_note: Mapped[str] = mapped_column(String(40), nullable=False, default="rule_based")
    evidence_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_test_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class InterviewPrep(Base):
    """Interview Intelligence grounded strictly in actual job description + candidate resume."""

    __tablename__ = "interview_preps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[Optional[int]] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    role_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    technical_questions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    project_deep_dives_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    behavioral_questions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    skill_gap_focus_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    generator_provider: Mapped[str] = mapped_column(String(48), nullable=False, default="template_fallback")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AgentTrace(Base):
    """Traceable multi-agent execution record for observability and permission auditing."""

    __tablename__ = "agent_traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False, default="job")
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ok")
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    permissions_used_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    input_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    output_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class OutcomeFeedback(Base):
    """Real application outcomes used for lightweight statistical CARE weight feedback."""

    __tablename__ = "outcome_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)  # positive | neutral | negative
    raw_status: Mapped[str] = mapped_column(String(36), nullable=False)
    care_components_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    is_test_fixture: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# ==============================================================================
# Multi-User Authentication, Workspace Isolation & Personalized Matching Entities
# ==============================================================================


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(180), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="user")  # user | owner | legacy_locked
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    active_resume_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    remember_me: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # email_verify | password_reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    education: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    university: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    graduation_year: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    cgpa: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    experience_level: Mapped[str] = mapped_column(String(40), nullable=False, default="student_fresher")
    preferred_roles_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    preferred_domains_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    preferred_industries_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    preferred_job_types_json: Mapped[str] = mapped_column(Text, nullable=False, default='["internship", "fresher"]')
    preferred_locations_json: Mapped[str] = mapped_column(Text, nullable=False, default='["India"]')
    preferred_work_modes_json: Mapped[str] = mapped_column(Text, nullable=False, default='["remote", "hybrid", "onsite"]')
    availability: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    min_stipend_inr: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    min_salary_lpa: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    willing_to_relocate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    exclude_paid_training: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    exclude_registration_fee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    exclude_suspicious: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    exclude_unpaid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exclude_senior: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    match_weights_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    onboarding_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class UserSavedJob(Base):
    __tablename__ = "user_saved_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_user_saved_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserHiddenJob(Base):
    __tablename__ = "user_hidden_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_user_hidden_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserSavedSearch(Base):
    __tablename__ = "user_saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserJobMatch(Base):
    """Per-user, per-resume personalized matching score — cleanly separated from job authenticity."""

    __tablename__ = "user_job_matches"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", "resume_id", name="uq_user_job_resume_match"),
        Index("idx_user_job_match_rank", "user_id", "resume_id", "overall_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True)

    overall_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    skills_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    role_domain_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    experience_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    education_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    location_mode_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    salary_pref_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    freshness_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    semantic_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    matching_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    missing_skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    eligibility_concerns_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scoring_engine: Mapped[str] = mapped_column(String(48), nullable=False, default="tfidf_fallback")
    is_relevant: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserNotification(Base):
    __tablename__ = "user_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    link_to: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AIConversationMessage(Base):
    __tablename__ = "ai_conversation_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    references_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
