# CareerPilot AI

**Discover smarter. Apply with confidence.**

A local-first, production-oriented AI career platform combining live internship and fresher job discovery, hybrid recruitment fraud detection (**ScamShield AI**), explainable resume **Proof of Fit** matching, **CARE** ranking, a **10-agent** traceable pipeline, and an explicit-approval **Gmail Application Studio** — wrapped in a calm, compact **Soft Pink & White** SaaS interface.

Built to run efficiently on **Windows 11 with 16 GB RAM and no dedicated GPU**.

> **Honesty Guarantee:** CareerPilot AI never fabricates job listings, HR email addresses, testimonials, user counts, application statistics, or ML accuracy metrics. Missing API keys, OAuth credentials, or training datasets honestly surface `configuration_required`, `dataset_missing`, or `template_fallback`.

---

## Key Features

### Discovery & Verification
- **Split-Screen Discover Jobs (`45% / 55%`)** — Compact, independently scrollable job list and 5-tab detail panel (`Overview`, `Opportunity Passport`, `Proof of Fit`, `Verification`, `Company Details`).
- **Natural-Language Search** — Converts queries like *"Find paid remote data analyst internships in India posted within 48 hours"* into editable structured filters.
- **Live Discovery Radar** — Bounded parallel async discovery with real progress polling, source-wise statistics, duplicate removal, and cooperative cancellation.
- **Opportunity Passport** — Explains *Why recommended*, *Why suspicious*, and *What could not be verified* (missing evidence never implies fraud).
- **ScamShield AI** — Hybrid rule + URL/shortener/punycode/raw-IP + brand impersonation + DNS/MX + optional EMSCAD ML classifier (`logistic_regression`, `random_forest`, `xgboost` with pre-split duplicate leakage guard).
- **Ghost Job Detector** — Distinguishes explicitly `expired` URLs/deadlines from `potential_ghost` stale/reposted/evergreen postings and `insufficient_evidence`.
- **Hidden Opportunity Finder** — Scans configurable JSON-LD career pages and public startup RSS/Atom hiring feeds with `robots.txt`, SSRF, and XXE defenses.
- **Recruiter Contact Intelligence** — Extracts **only** publicly published emails with syntax validation, DNS/MX routing checks, disposable/free-email flags, cross-company duplicate checks, and explicit MX caveats.

### Matching, Decision Support & Personalization
- **Resume Manager** — Magic-byte-validated multi PDF/DOCX upload, structured extraction (name, contact, education, skills, experience, projects, certifications, achievements), and auto-recommendation (`all-MiniLM-L6-v2` optional or transparent `tfidf_fallback`).
- **Proof of Fit** — Side-by-side mapping of `Job Requirement | Resume Evidence | Status` distinguishing `proven_in_project`, `listed_skill`, and `missing`.
- **CARE Ranking Algorithm** — Context-Aware Recruitment Evaluation (`30%` Authenticity, `25%` Resume Compatibility, `15%` Freshness, `10%` Contact Reliability, `10%` Eligibility, `10%` Preferences) with hard safety overrides, uncalibrated score disclaimer, and statistical outcome feedback learning (`≥ 10` real outcomes required).
- **Job Comparison Studio** — Side-by-side comparison of up to 4 roles with adjustable priority weights.
- **Career What-If Engine** — Hypothetical skill/location/unpaid-role simulations over real discovered vacancies.
- **AI Career Command Center** — Conversational assistant grounded strictly in local database records with clickable citations; never sends emails automatically.
- **Company Intelligence (Recruitment DNA)** — Aggregated hiring history, verified email counts, scam counts, sources, and delivery bounces per company.
- **Skill Gap Analysis & Interview Prep** — Recurring market demand vs. candidate resume skills, plus grounded role-specific interview preparation.
- **7-Step Onboarding & Editable Profile** — Works for students, freshers, interns, experienced professionals, and career switchers.

### Safe Application Automation & Tracking
- **3-Panel Gmail Application Studio** — Queue · Editable Composer (6 writing styles, Undo, Regenerate, Copy, Email Quality Checker) · Resume Attachment Preview & **Application Readiness** checklist (`READY TO REVIEW` / `NEEDS ATTENTION` / `APPLICATION BLOCKED`).
- **Least-Privilege Gmail OAuth 2.0** — Initial scope limited to `gmail.send`; `gmail.readonly` for **Smart Inbox** requires separate consent. Tokens encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`). Passwords never requested or stored.
- **Explicit Approval & Dry-Run Mode** — Sending is blocked unless explicitly approved and confirmed. Supports `GMAIL_DRY_RUN=true` and `MockGmailTransport` for zero-risk testing.
- **Applications Kanban & Table Tracker** — Drag-and-drop board, 13-stage audit trail, `mailer-daemon` bounce correlation, delivery failure reports, duplicate prevention, and formula-safe CSV export.

---

## Architecture Diagrams

### 1. System Architecture

```mermaid
flowchart LR
    subgraph Frontend["Frontend (React 18 + TypeScript + Vite + Tailwind)"]
        UI["Soft Pink & White SaaS UI (13+ Routes, Light/Dark/System)"]
        Palette["Ctrl+K Command Palette & Split-Screen Workspace"]
    end

    subgraph Backend["Backend (FastAPI + SQLAlchemy 2.0 + APScheduler)"]
        API["/api/v1/* (12 Routers, 70+ Endpoints)"]
        Sec["Security Layer (SSRF, XXE, Fernet, Upload Magic Bytes, Prompt Fence)"]
        Disc["Live Discovery Engine + Radar Progress/Cancel"]
        Fraud["ScamShield AI + Ghost Detector + Company DNA"]
        Match["Resume Parser + Proof of Fit + CARE Ranking"]
        Studio["Email Studio + Quality Checker + Gmail OAuth"]
        Agents["10-Agent Orchestrator + AgentTrace"]
    end

    subgraph Storage["Local Storage (Gitignored)"]
        DB[("SQLite WAL DB")]
        Files["data/resumes/ & data/models/"]
    end

    subgraph External["External APIs (Optional / Live)"]
        Boards["Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever, Adzuna, JSearch, SerpAPI"]
        DNS["Public DNS / MX / HTTPS"]
        LLM["Gemini / OpenAI-Compatible (Optional)"]
        Google["Google OAuth 2.0 / Gmail API"]
    end

    UI --> API
    Palette --> UI
    API --> Sec
    API --> Disc --> Boards
    API --> Fraud --> DNS
    API --> Match --> Files
    API --> Studio --> LLM
    Studio --> Google
    API --> Agents
    Disc & Fraud & Match & Studio & Agents --> DB
```

### 2. Multi-Agent Verification & Explicit-Approval Flow

```mermaid
flowchart TD
    A["DiscoveryAgent<br/>(Public Job APIs)"] --> B["ExtractionAgent<br/>(Sanitize & Prompt-Injection Fence)"]
    B --> C["ContactVerificationAgent<br/>(Published Emails Only + MX Check)"]
    B --> D["CompanyVerificationAgent<br/>(SSRF-Safe Probe + Recruitment DNA)"]
    C & D --> E["FraudDetectionAgent<br/>(ScamShield + Ghost Job Detector)"]
    E --> F["ResumeMatchingAgent<br/>(Proof of Fit / TF-IDF or MiniLM)"]
    F --> G["RankingAgent<br/>(CARE Score + Safety Overrides)"]
    G --> H["ApplicationSafetyAgent<br/>(Read-Only Gate: Never Auto-Sends)"]
    H -->|"Safe to draft"| I["EmailGenerationAgent<br/>(Grounded Drafts Only)"]
    I --> J{"Explicit User<br/>Approval + Confirm?"}
    J -->|"No"| K["Blocked / Held in Queue"]
    J -->|"Yes"| L["Gmail API / Dry-Run Send"]
    L --> M["OutcomeAnalysisAgent<br/>(Smart Inbox + Feedback Learning)"]
```

### 3. Core Database Schema (SQLite WAL)

```mermaid
erDiagram
    jobs ||--o{ job_source_evidence : corroborated_by
    jobs ||--o{ fraud_assessments : evaluated_by
    jobs ||--o{ care_evaluations : ranked_by
    jobs ||--o{ recruitment_contacts : exposes
    recruitment_contacts ||--o{ email_verifications : checked_by
    resumes ||--o{ job_resume_matches : matched_for
    jobs ||--o{ job_resume_matches : scored_against
    jobs ||--o{ applications : tracked_in
    applications ||--o{ application_events : audits
    applications ||--o{ email_drafts : drafts
    applications ||--o{ send_logs : transmits
    gmail_accounts ||--o{ send_logs : sends_via
    applications ||--o| outcome_feedback : informs_care
```

---

## Soft Pink & White Design System

- **Palette**: Off-white canvas (`#FCF8F9`), blush secondary (`#FFF5F7`), white cards (`#FFFFFF`), blush pink highlights (`#F5E1E6`, `#F9E4EA`, `#FFF0F4`), strong rose accent (`#B84468`), dark charcoal primary buttons (`#182421`), hairline borders (`#EDE4E7`).
- **Semantic Status Pills**: Verified (`#E6F7EE`/`#176B45`), Needs Verification (`#FFF3D8`/`#875A08`), Suspicious (`#FDE7EA`/`#AB3048`), Applied (`#E8F0FF`/`#315EA8`), AI Recommended (`#F0EAFE`/`#6941A5`).
- **Typography**: Compact `Inter` system (`20px` page heading, `14px` titles, `13px` body/nav/controls, `12px` metadata, `24px` KPIs) + `JetBrains Mono` for IDs and scores.
- **Themes**: **Soft Pink Light** (default), **Dark Mode**, and **System Preference** with `prefers-reduced-motion` support.

---

## Screenshots

> **Note:** Automated headless/Chrome screenshots were not captured during preparation because Chrome remote debugging (`DevToolsActivePort`) was unavailable in the build environment. No mock or fabricated images have been added.
>
> To add real screenshots of your running instance, capture and save them to `docs/screenshots/`:
> - `landing.png` — Public landing page (`/`)
> - `overview.png` — Soft Pink & White Overview dashboard (`/overview`)
> - `discover-split.png` — 45%/55% split-screen Discover Jobs (`/discover`)
> - `application-studio.png` — 3-panel Gmail Application Studio (`/queue`)
> - `dark-mode.png` — Dark mode workspace view

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript (strict), Tailwind CSS v3, Vite 5, React Router 6, Recharts 2, Lucide Icons, Vitest + React Testing Library |
| **Backend** | Python 3.13, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2, APScheduler, HTTPX, BeautifulSoup4, `lxml` |
| **Data & Security** | SQLite (WAL + FK enforcement), `cryptography` (Fernet), `email-validator`, `dnspython`, SSRF/XXE/CSV-formula/magic-byte defenses |
| **Resumes & ML** | `pypdf`, `python-docx`, `numpy`, `pandas`, `scikit-learn`, `xgboost`, `joblib` (optional CPU `sentence-transformers` & `transformers`) |
| **Integrations** | Google OAuth 2.0 & Gmail API (`gmail.send` / separate `gmail.readonly`), optional Gemini API / OpenAI-compatible LLM, Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever, Adzuna, JSearch, SerpAPI |

---

## Installation & Quick Start (Windows 11)

### Prerequisites
- Windows 11 (16 GB RAM, CPU-only works out of the box)
- Python 3.11+ (tested on Python 3.13.14)
- Node.js 20+ (tested on Node v24.17.0)

### 1. Clone & Setup
```powershell
git clone https://github.com/Chakrisanapala/careerpilot-ai.git
cd careerpilot-ai
.\scripts\setup_windows.ps1
```

Optional CPU-only neural semantic embeddings (`sentence-transformers`) & Playwright:
```powershell
.\scripts\setup_windows.ps1 -InstallOptionalML
```

### 2. Configure `.env` (Optional — Keyless Sources Work Immediately)
Copy `.env.example` to `.env` (automatically done by `setup_windows.ps1`) and fill in only what you use:

| Variable(s) | Purpose |
|---|---|
| `TOKEN_ENCRYPTION_KEY` | Persistent Fernet key for encrypting Gmail OAuth tokens at rest |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Adzuna India API (optional) |
| `RAPIDAPI_KEY` | RapidAPI JSearch India roles (optional) |
| `SERPAPI_KEY` | SerpAPI Google Jobs India (optional) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini API for personalized email & interview prep (optional) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Gmail OAuth 2.0 (see [docs/gmail_oauth_setup.md](docs/gmail_oauth_setup.md)) |
| `GMAIL_DRY_RUN` | Keep `true` for safe testing without sending real emails |

### 3. Run the Application
```powershell
.\scripts\start_windows.ps1
```
- **Frontend**: `http://localhost:5173`
- **Backend API Docs (Swagger)**: `http://127.0.0.1:8000/docs`

### 4. Run Tests & Production Build
```powershell
.\scripts\run_tests.ps1
```

### 5. Optional EMSCAD Fraud Classifier Training
Place the real EMSCAD dataset (`fake_job_postings.csv`) at `data/datasets/fake_job_postings.csv` and run:
```powershell
.\scripts\train_fraud_model.ps1
```

---

## Verified Test Results (Latest Run)

| Suite | Command | Result |
|---|---|---|
| Backend (`backend/tests/`) | `pytest -v` | **25 passed, 0 failed** (`16.51 s`, 1 `StarletteDeprecationWarning`) |
| Frontend Typecheck | `npm run typecheck` | **0 errors** |
| Frontend Integration | `npm test` (`vitest run`) | **6 passed, 0 failed** (`13.76 s`) |
| Frontend Production Build | `npm run build` | **Passed** (`dist/index.html`, `41.21 kB` CSS, `783.60 kB` JS) |
| Live Read-Only Smoke Test | Remotive, Arbeitnow, RemoteOK | All returned `ok` (isolated temp DB, **0 real emails sent**, peak Python traced memory **15.14 MB**) |

---

## Project Structure

```
careerpilot-ai/
├── backend/
│   ├── app/
│   │   ├── agents/         # 10-agent orchestrator & permission registry
│   │   ├── api/            # FastAPI /api/v1 routers (12 modules)
│   │   ├── integrations/   # Job connectors & LLM client
│   │   ├── ml/             # EMSCAD trainer, features, embeddings, transformer adapter
│   │   ├── models/         # SQLAlchemy ORM entities & Pydantic schemas
│   │   ├── services/       # Discovery, fraud, CARE, copilot, Gmail, tracking, analytics
│   │   ├── config.py       # Env configuration
│   │   ├── database.py     # SQLite WAL engine & additive migrations
│   │   ├── security.py     # SSRF, Fernet, upload magic bytes, prompt fence, CSV safety
│   │   └── main.py
│   ├── tests/              # Pytest unit, integration & security suite
│   ├── requirements.txt
│   └── requirements-optional.txt
├── frontend/
│   └── src/
│       ├── api/            # Typed REST API client
│       ├── components/     # Layout, BrandLogo, Badges, CommandPalette, EmptyState
│       ├── context/        # 3-mode ThemeContext (Light / Dark / System)
│       ├── pages/          # Landing, Overview, Discover, Studio, Kanban, Intelligence, Help, etc.
│       └── test/           # Vitest integration tests
├── data/                   # Runtime DB, resumes, datasets & models (gitignored)
├── docs/                   # Design system, architecture, audit, ML, security, setup guides
├── scripts/                # Windows PowerShell setup, start, test & training scripts
├── .env.example
└── .gitignore
```

---

## Documentation
- [Design System](docs/DESIGN_SYSTEM.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Feature Status](docs/FEATURE_STATUS.md)
- [Innovation Report](docs/INNOVATION_REPORT.md)
- [API & OAuth Setup Guide](docs/API_SETUP_GUIDE.md)
- [Gmail OAuth Setup](docs/gmail_oauth_setup.md)
- [EMSCAD ML Evaluation](docs/emscad_evaluation.md)
- [Security Report](docs/SECURITY_REPORT.md)
- [Test Report](docs/TEST_REPORT.md)
- [Final Readiness Report](docs/FINAL_READINESS_REPORT.md)

## Security & Privacy
- Never commit `.env`, API keys, OAuth tokens, personal resumes, or SQLite databases — all are excluded by `.gitignore`.
- External web content and job descriptions are strictly treated as untrusted data and fenced against prompt injection.
- Automated tests never transmit real application emails.
