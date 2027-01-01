from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database: str
    encryption_key_persistent: bool
    gmail_dry_run: bool
    scheduler_enabled: bool
    integrations: dict[str, Any]
    timestamp: datetime


class IntegrationStatus(BaseModel):
    id: str
    name: str
    category: Literal["job_source", "llm", "gmail", "ml"]
    configured: bool
    status: Literal["ready", "configuration_required", "optional_disabled"]
    requires_key: bool
    detail: str


class JobDiscoverRequest(BaseModel):
    query: str = Field(default="software intern fresher", max_length=160)
    location: str = Field(default="India", max_length=120)
    domain: str = Field(default="", max_length=100)
    job_type: Literal["all", "internship", "fresher", "full_time", "contract"] = "all"
    work_mode: Literal["all", "remote", "hybrid", "onsite"] = "all"
    paid_filter: Literal["all", "paid", "unpaid"] = "all"
    posted_within_days: Optional[Literal[1, 3, 7, 15, 30]] = 30
    sources: list[str] = Field(default_factory=list)
    greenhouse_boards: list[str] = Field(default_factory=list)
    lever_companies: list[str] = Field(default_factory=list)
    career_urls: list[str] = Field(default_factory=list)
    max_per_source: int = Field(default=25, ge=1, le=100)
    auto_verify: bool = True


class ManualJobCreate(BaseModel):
    title: str = Field(min_length=2, max_length=280)
    company: str = Field(min_length=1, max_length=220)
    source_url: str = Field(min_length=8, max_length=1000)
    apply_url: Optional[str] = None
    company_website: Optional[str] = None
    domain: str = "General"
    job_type: str = "unknown"
    work_mode: str = "unknown"
    location: str = "India"
    is_paid: Optional[bool] = None
    salary_text: Optional[str] = None
    description_text: str = ""
    posted_at: Optional[datetime] = None


class FraudAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    trust_score: float
    classification: str
    insufficient_evidence: bool
    rule_score: float
    ml_fraud_probability: Optional[float]
    ml_model_name: Optional[str]
    transformer_score: Optional[float]
    transformer_model_name: Optional[str]
    website_status: str
    domain_match_score: Optional[float]
    cross_source_count: int
    evidence: list[dict[str, Any]]
    signals: dict[str, Any]
    summary: str
    evaluated_at: datetime


class EmailVerificationOut(BaseModel):
    id: int
    syntax_valid: bool
    dns_resolves: Optional[bool]
    mx_valid: Optional[bool]
    mx_records: list[str]
    is_disposable: bool
    is_free_email: bool
    company_domain_match: Optional[bool]
    company_domain_score: Optional[float]
    duplicate_across_companies_count: int
    verification_status: str
    mailbox_caveat: str
    notes: list[str]
    checked_at: datetime


class RecruitmentContactOut(BaseModel):
    id: int
    job_id: int
    email: str
    domain: str
    source_type: str
    source_url: Optional[str]
    published_evidence: str
    is_generic_role_inbox: bool
    bounce_count: int
    last_delivery_status: Optional[str]
    discovered_at: datetime
    verification: Optional[EmailVerificationOut] = None


class JobListItem(BaseModel):
    id: int
    source_name: str
    source_url: str
    apply_url: Optional[str]
    company_website: Optional[str]
    title: str
    company: str
    domain: str
    job_type: str
    work_mode: str
    location: str
    location_scope: str
    is_paid: Optional[bool]
    salary_text: Optional[str]
    skills: list[str]
    posted_at: Optional[datetime]
    discovered_at: datetime
    is_active: bool
    availability_status: str
    trust_score: Optional[float] = None
    classification: Optional[str] = None
    insufficient_evidence: Optional[bool] = None
    verified_email_count: int = 0
    best_email: Optional[str] = None
    best_match_score: Optional[float] = None
    application_status: Optional[str] = None
    cross_source_count: int = 1
    prompt_injection_flagged: bool = False


class JobDetailOut(JobListItem):
    description_text: str
    education_req: Optional[str]
    experience_req: Optional[str]
    last_checked_at: Optional[datetime]
    availability_http_status: Optional[int]
    sources: list[dict[str, Any]]
    fraud_assessment: Optional[FraudAssessmentOut]
    contacts: list[RecruitmentContactOut]
    matches: list[dict[str, Any]]
    applications: list[dict[str, Any]]


class ResumeOut(BaseModel):
    id: int
    title: str
    category: str
    original_filename: str
    file_extension: str
    file_size_bytes: int
    candidate_name: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    location: Optional[str]
    linkedin_url: Optional[str]
    github_url: Optional[str]
    education: list[str]
    skills: list[str]
    experience: list[str]
    projects: list[str]
    certifications: list[str]
    achievements: list[str]
    is_default: bool
    created_at: datetime


class ResumeUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=180)
    category: Optional[str] = Field(default=None, max_length=80)
    is_default: Optional[bool] = None


class MatchRequest(BaseModel):
    resume_id: Optional[int] = None


class EmailDraftGenerateRequest(BaseModel):
    job_id: int
    resume_id: int
    recipient_email: Optional[str] = None
    custom_note: Optional[str] = Field(default=None, max_length=800)
    tone: Literal[
        "professional",
        "concise",
        "formal",
        "friendly_professional",
        "research_oriented",
        "startup_oriented",
        "enthusiastic",
    ] = "professional"
    provider_override: Optional[Literal["auto", "gemini", "openai_compatible", "template"]] = None


class EmailDraftUpdateRequest(BaseModel):
    recipient_email: Optional[str] = None
    subject: str = Field(min_length=3, max_length=320)
    body: str = Field(min_length=10, max_length=15000)


class ApplicationCreateRequest(BaseModel):
    job_id: int
    resume_id: Optional[int] = None
    recipient_email: Optional[str] = None
    application_channel: Literal["email", "portal"] = "email"
    status: Optional[str] = None
    notes: Optional[str] = None


class ApplicationStatusUpdateRequest(BaseModel):
    status: str
    reason: str = Field(min_length=2, max_length=500)
    actor: Literal["user", "gmail_api", "system"] = "user"
    evidence: dict[str, Any] = Field(default_factory=dict)


class BatchApproveRequest(BaseModel):
    application_ids: list[int] = Field(min_length=1, max_length=100)
    confirm_explicit_approval: bool = False


class SendEmailRequest(BaseModel):
    application_id: int
    confirm_send: bool = False


class BatchSendRequest(BaseModel):
    application_ids: list[int] = Field(min_length=1, max_length=50)
    confirm_send: bool = False


class ManualEmailVerifyRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    company_website: Optional[str] = None
    company_name: Optional[str] = None


class SettingUpdateRequest(BaseModel):
    values: dict[str, Any]


class TrainModelRequest(BaseModel):
    dataset_path: Optional[str] = None
    test_size: float = Field(default=0.2, ge=0.1, le=0.4)
    random_state: int = 42
