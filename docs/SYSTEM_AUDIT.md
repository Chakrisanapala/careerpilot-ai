# CareerPilot AI — Complete System Audit Report (Stage 1)

**Workspace Inspected:** `d:\Desktop\CareerPilot-AI`  
*(Note: The prompt references `D:\CareerPilot-AI`, which does not exist on this machine. The existing project resides in the active workspace `d:\Desktop\CareerPilot-AI`.)*

**Baseline Before Stage 2–9 Upgrades:**
- Backend: FastAPI + SQLAlchemy 2.0 + SQLite WAL (`data/db/careerpilot.db`, 266 KB, empty tables), 36 OpenAPI routes, 14/14 pytest passing.
- Frontend: React 18 + TypeScript + Tailwind CSS + Vite + Recharts, 12 pages, 3/3 Vitest passing, `tsc --noEmit` clean, `dist/` built.
- `.env`: not yet created (`.env.example` present).
- `data/datasets/`: empty (EMSCAD CSV not yet downloaded — no ML metrics fabricated).
- `data/models/`: empty.

## Prioritized Issue Matrix

| ID | Severity | Area | Finding | Resolution Plan |
|---|---|---|---|---|
| AUD-01 | **Critical** | Security (SSRF) | `company_careers.py`, `check_website_reachable()`, and `check_job_availability()` fetch external URLs without blocking loopback, link-local (`169.254.169.254`), RFC1918 private IPs, or non-HTTP(S) schemes. | Add `validate_external_url()` with scheme + DNS-IP range validation inside `security.py`, enforced in `PoliteHttpClient` and website reachability checks. |
| AUD-02 | **Critical** | Backend Wiring | `SettingsPage` persists `greenhouse_boards`, `lever_companies`, `company_career_urls`, `default_location`, `default_domain`, and `preferred_llm_provider` to SQLite `app_settings`, but `job_discovery.py` and `LLMClient` only read `.env`. | Add `services/preferences.py` merging DB preferences over `.env` defaults and wire it across discovery, LLM generation, and CARE ranking. |
| AUD-03 | **High** | Security / Architecture | `check_job_availability()` accesses private `client._client` directly, bypassing per-domain throttling, retries, `robots.txt`, and SSRF checks. | Expose public safe `PoliteHttpClient.head()` / `check_url()` method with full guardrails. |
| AUD-04 | **High** | Performance (N+1) | `/api/v1/jobs` (`_serialize_job_item`) runs 4–5 extra SQL queries per row (400–500 queries for 100 jobs). | Replace with batched `IN (...)` preloading of latest `FraudAssessment`, `RecruitmentContact`, `EmailVerification`, `JobResumeMatch`, `Application`, and source counts. |
| AUD-05 | **High** | Gmail Testing / Rate Limit | `send_batch()` has no pluggable mock transport abstraction for safe automated testing and no explicit queue-pacing / delivery-failure summary endpoint. | Introduce `GmailTransport` protocol (`RealGmailTransport` + `MockGmailTransport`) and add `/api/v1/gmail/delivery-failures` + Smart Inbox classification gated behind `gmail.readonly`. |
| AUD-06 | **High** | ML Evaluation Integrity | `train_fraud_model.py` does not deduplicate duplicate postings before train/test split (risk of leakage) and omits Accuracy, PR-AUC, FPR, inference latency, and India/recent subset evaluation. | Deduplicate rows pre-split; compute Accuracy, Precision, Recall, F1, PR-AUC, ROC-AUC, FPR, FNR, Confusion Matrix, latency (ms/sample), and India/recent subset metrics when metadata exists. |
| AUD-07 | **High** | OAuth State Resilience | `_STATE_SIGNING_SECRET` uses ephemeral in-memory random bytes, invalidating pending OAuth callbacks on restart or multi-worker setups. | Derive signing secret via HMAC from `TOKEN_ENCRYPTION_KEY` when configured (ephemeral fallback when unset). |
| AUD-08 | **High** | Data Accuracy / Email | `duplicate_across_companies_count` in `email_verification.py` is case-sensitive (`Acme` vs `acme`). `EmailComposer` does not warn when drafting for `high_risk` scams or unverified/disposable emails, and `draft.application_id` linking is fragile. | Normalize company names with `func.lower(Job.company)`. Add server-side draft warnings and idempotent `application_id` linking on draft save/generate. |
| AUD-09 | **Medium** | Live Discovery UX | `POST /api/v1/jobs/discover` blocks synchronously with no live progress polling, no cooperative cancellation, and no source-wise live counters during execution. | Add background `discovery_progress.py` manager with `start` (async background task), `status` polling, and `cancel` endpoints (keeping synchronous mode compatible too). |
| AUD-10 | **Medium** | Freshness & Filtering | `list_jobs` returns `posted_at IS NULL` rows inside `posted_within_days` without distinguishing unknown posting dates, and lacks sorting by CARE score, trust, freshness, or match score. | Add explicit `include_unknown_dates` flag + `sort_by` parameter (`care_score`, `trust_score`, `freshness`, `match_score`, `discovered_at`). |
| AUD-11 | **Medium** | Missing Stage 2–4 Modules | Missing: Recruitment DNA, Ghost Job Detector, Hidden Opportunity Finder, Smart Inbox, Interview Intelligence, Skill Gap Intelligence, CARE Ranking + outcome feedback learning, and formal 10-agent orchestrated pipeline with `AgentTrace`. | Implement all modules backed by real SQLite tables, deterministic-first services, explicit schemas, timeouts, and honest empty/missing-evidence states. |
| AUD-12 | **Low** | Frontend UX & Controls | Missing Career Intelligence dashboard/page (`/intelligence`), discovery progress bar + cancel button, CARE/Ghost badges, attachment preview, interview prep panel, delivery failure report tab, and inline scam-draft warnings. | Implement upgraded UI across Dashboard, Discover Jobs, Job Details, Email Composer, Application Queue, Gmail Connection, plus new Career Intelligence page. |

## Existing Non-Simulated Status Verification
- Zero fabricated job listings, HR emails, application stats, or ML accuracy metrics were found in the baseline codebase.
- All keyed APIs (`adzuna`, `jsearch`, `serpapi_jobs`), Gmail OAuth, Gemini LLM, and EMSCAD ML training already report honest `configuration_required` / `template_fallback` / `dataset_missing` states.
- This strict honesty contract is preserved across every new module.
