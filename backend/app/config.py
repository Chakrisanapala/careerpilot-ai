from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "CareerPilot AI"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database & Storage
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'db' / 'careerpilot.db').as_posix()}"
    data_dir: str = str(PROJECT_ROOT / "data")
    max_resume_upload_mb: int = Field(default=10, ge=1, le=50)

    # Security & Authentication
    token_encryption_key: str = ""
    session_cookie_name: str = "cp_session"
    csrf_cookie_name: str = "cp_csrf"
    cookie_secure: bool = False  # Set true in HTTPS production
    session_ttl_hours: int = Field(default=24, ge=1, le=720)
    remember_me_ttl_days: int = Field(default=30, ge=1, le=90)
    auth_rate_limit_max_attempts: int = Field(default=12, ge=3, le=100)
    auth_rate_limit_window_seconds: int = Field(default=300, ge=30, le=3600)

    # Transactional Email (Verification / Password Reset — separate from Gmail application OAuth)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    # Google Sign-In (optional — separate from Gmail application sending OAuth)
    google_login_client_id: str = ""
    google_login_client_secret: str = ""
    google_login_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"

    # Discovery APIs
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    rapidapi_key: str = ""
    serpapi_key: str = ""
    greenhouse_boards: str = ""
    lever_companies: str = ""
    company_career_urls: str = ""

    discovery_max_concurrency: int = Field(default=4, ge=1, le=12)
    discovery_timeout_seconds: int = Field(default=20, ge=3, le=60)
    discovery_max_retries: int = Field(default=2, ge=0, le=5)
    discovery_user_agent: str = "CareerPilotAI/1.0 (+local-research-assistant; respects robots.txt)"
    discovery_scheduler_enabled: bool = False
    discovery_interval_hours: int = Field(default=12, ge=1, le=168)

    # Fraud & ML
    emscad_dataset_path: str = str(PROJECT_ROOT / "data" / "datasets" / "fake_job_postings.csv")
    fraud_model_dir: str = str(PROJECT_ROOT / "data" / "models")
    enable_transformer_fraud_classifier: bool = False
    transformer_fraud_model_name: str = "distilbert-base-uncased-finetuned-sst-2-english"
    enable_semantic_embeddings: bool = True
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    dns_timeout_seconds: int = Field(default=4, ge=1, le=15)

    # LLM Email Generation
    llm_provider: str = "auto"  # auto | gemini | openai_compatible | template
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    # Google OAuth & Gmail
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/gmail/callback"
    gmail_dry_run: bool = False
    gmail_daily_send_limit: int = Field(default=25, ge=1, le=500)
    gmail_min_seconds_between_sends: int = Field(default=5, ge=0, le=120)

    # Optional dynamic scraping
    enable_playwright_scraping: bool = False

    def resolve_path(self, raw_path: str) -> Path:
        p = Path(raw_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def cors_origin_list(self) -> List[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def data_path(self) -> Path:
        return self.resolve_path(self.data_dir)

    @property
    def resumes_dir(self) -> Path:
        path = self.data_path / "resumes"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def models_dir(self) -> Path:
        path = self.resolve_path(self.fraud_model_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def emscad_path(self) -> Path:
        return self.resolve_path(self.emscad_dataset_path)

    @property
    def resolved_database_url(self) -> str:
        if self.database_url.startswith("sqlite:///./"):
            rel = self.database_url.replace("sqlite:///./", "")
            db_path = (PROJECT_ROOT / rel).resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{db_path.as_posix()}"
        if self.database_url.startswith("sqlite:///") and ":memory:" not in self.database_url:
            raw = self.database_url.replace("sqlite:///", "", 1)
            db_path = Path(raw)
            if db_path.parent:
                db_path.parent.mkdir(parents=True, exist_ok=True)
        return self.database_url

    @property
    def greenhouse_board_list(self) -> List[str]:
        return [b.strip() for b in self.greenhouse_boards.split(",") if b.strip()]

    @property
    def lever_company_list(self) -> List[str]:
        return [c.strip() for c in self.lever_companies.split(",") if c.strip()]

    @property
    def career_url_list(self) -> List[str]:
        return [u.strip() for u in self.company_career_urls.split(",") if u.strip()]

    @property
    def adzuna_configured(self) -> bool:
        return bool(self.adzuna_app_id and self.adzuna_app_key)

    @property
    def jsearch_configured(self) -> bool:
        return bool(self.rapidapi_key)

    @property
    def serpapi_configured(self) -> bool:
        return bool(self.serpapi_key)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def openai_compat_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_base_url)

    @property
    def gmail_oauth_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def google_login_configured(self) -> bool:
        return bool(self.google_login_client_id and self.google_login_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
