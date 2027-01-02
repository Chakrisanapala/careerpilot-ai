# CareerPilot AI

**Discover smarter. Apply with confidence.**

A multi-user, local-first career platform combining live internship and fresher job discovery, hybrid recruitment fraud detection (**ScamShield AI**), **7-factor personalized resume matching**, explainable **Proof of Fit**, **CARE** ranking, a **10-agent** traceable pipeline, and an explicit-approval **Gmail Application Studio** — wrapped in a calm, simplified **Soft Pink & White** SaaS interface.

Built to run efficiently on **Windows 11 with 16 GB RAM and no dedicated GPU**.

> **Honesty Guarantee:** CareerPilot AI never fabricates job listings, HR email addresses, testimonials, user counts, application statistics, email-delivery confirmations, or ML accuracy metrics. Missing API keys, SMTP settings, OAuth credentials, or training datasets honestly surface `configuration_required`, `dataset_missing`, or `template_fallback`.

---

## Key Features

### Multi-User Authentication & Workspace Isolation
- **Real Backend Auth (`/api/v1/auth/*`)** — Sign Up, Sign In (with remember-me), Forgot/Reset Password, Email Verification status, Change Password, Active Session Management, Sign Out All Devices, Personal Data JSON Export, and Password-Confirmed Account Deletion.
- **Security Controls** — **Argon2id** password hashing (`argon2-cffi`), opaque CSPRNG session tokens stored SHA-256-hashed in SQLite, `HttpOnly; SameSite=Lax` cookies (`Secure` configurable via `COOKIE_SECURE`), double-submit `X-CSRF-Token` checks against server session tokens, and auth endpoint rate limiting.
- **Strict Per-User Isolation** — Public job listings are shared for efficiency, while profiles, resumes, personalized matches, saved/hidden jobs, saved searches, drafts, applications, Gmail OAuth tokens, send logs, notifications, interview preps, and AI chat history are strictly scoped by `owner_user_id`. Unauthenticated private API requests return `401`; cross-user access returns `404`.
- **Separate Transactional Email & Google Sign-In** — SMTP (`SMTP_HOST`/`SMTP_FROM`) and Google Sign-In (`GOOGLE_LOGIN_CLIENT_ID`/`SECRET`) are configured independently from Gmail application sending OAuth. When SMTP is unconfigured, verification and reset endpoints honestly return `configuration_required`.
- **Safe Legacy Migration** — Existing pre-auth records are preserved intact and quarantined under a locked `legacy-owner@local.invalid` account so new users never inherit them. Claim explicitly via `scripts/claim_legacy_workspace.py --email <your-email>`.

### Personalized Discovery & Verification
- **Simplified Split-Screen Discover Jobs** — Compact search bar (`Title / company / skill`, `Location`, `Search`, expandable `Filters` drawer), quick filter chips (`All Jobs`, `Internships`, `Fresher Jobs`, `Remote`, `Recently Posted`, `High Confidence`), server-side pagination, and split-screen job details (`Apply Now`, `Save Job`, `Official Website`). API diagnostics and source config live cleanly under **Settings → Advanced Settings**.
- **Public & Keyed Job Connectors** — Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever, **Ashby** (`api.ashbyhq.com`), company JSON-LD career pages, plus optional Adzuna, JSearch, and SerpAPI.
- **Seniority & Internship Guards** — Prevents senior, staff, principal, and director roles from dominating student/fresher recommendations (`exclude_senior=true` by default) and avoids misclassifying ordinary roles (e.g., `"internal communications"`) as internships.
- **Opportunity Passport & ScamShield AI** — Integrated directly into job cards and details: hybrid rule + URL/shortener/punycode/raw-IP + brand impersonation + DNS/MX + optional EMSCAD ML classifier (`logistic_regression`, `random_forest`, `xgboost` with pre-split duplicate leakage guard). Missing evidence never implies fraud.
- **Ghost Job Detector, Hidden Opportunity Finder & Recruitment DNA** — Preserved backend services and contextual details distinguishing explicitly `expired` roles from `potential_ghost` and `insufficient_evidence`.
- **Recruiter Contact Intelligence** — Extracts **only** publicly published emails with syntax validation, DNS/MX routing checks, disposable/free-email flags, cross-company duplicate checks, and explicit MX caveats.

### Resume Management & 7-Factor Personalized Matching
- **Enhanced Resume Parsing (`pdfplumber` + `pypdf` + `python-docx`)** — Handles multi-column layouts and varied headings (`Professional Experience`, `Work Experience`, `Selected Projects`, `Technical Expertise`, `Relevant Coursework`, etc.), preventing Experience from leaking into Education. Extracts name, email, phone, location, LinkedIn, GitHub, portfolio, university, graduation year, CGPA, technical/soft skills, experience, internships, projects, certifications, achievements, research papers, and languages. Clear errors for password-protected, corrupted, or image-only scanned PDFs (OCR not configured).
- **Full Resume Lifecycle** — Drag-and-drop upload, **preview & manual correction** before saving, same-filename re-upload (UUID storage), **atomic file replacement** (preserves original file & historical application attachment snapshots if validation/parsing fails), version tracking, PDF inline preview, download, rename/category editing, active vs. default switching, and delete confirmation.
- **7-Factor Personalized Matching (`services/matching.py`)** — Cleanly separates job authenticity from candidate fit:
  - Technical skills: `35%` · Role/domain relevance: `20%` · Experience compatibility: `15%` · Education/eligibility: `10%` · Location & work mode: `10%` · Salary/preferences: `5%` · Job freshness: `5%`.
  - Automatically invalidates and recalculates user-scoped `user_job_matches` whenever a resume is uploaded, replaced, activated, edited, or career preferences change.
- **Contextual Career Tools** — Skill Gap Analysis integrated inside **My Resumes**; Comparison Studio accessible from **Saved Jobs**; AI Career Assistant grounded strictly in the user's own DB records; **CARE Ranking** (uncalibrated heuristic score + statistical outcome feedback when `≥ 10` real outcomes exist).

### Safe Application Automation & Tracking
- **Gmail Application Composer** — Select a verified public contact (or official portal link if none exists), pick active resume, generate/edit/regenerate personalized emails (6 writing styles + Email Quality Checker + Application Readiness checklist).
- **Least-Privilege Gmail OAuth 2.0** — Initial scope limited to `gmail.send`; `gmail.readonly` for **Smart Inbox** requires separate consent. Tokens encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`). Passwords never requested or stored.
- **Explicit Approval & Strict Dry-Run Separation** — Sending requires explicit approval and confirmation. `GMAIL_DRY_RUN=true` records `is_dry_run=True` previews and **never counts dry-run simulations as submitted applications** (`Sent` counts real sends only).
- **Unified Applications Tracker** — Tabbed view (`All Applications`, `Drafts`, `Sent`, `Interviews`, `Rejected`, `Offers`), search, manual status updates, `mailer-daemon` bounce correlation, delivery failure logs (per-user scoped), duplicate prevention, and formula-safe CSV export.

---

## Simplified SaaS Navigation (8 Items)

**Main:** `Dashboard` · `Discover Jobs` · `Saved Jobs` · `Applications` · `My Resumes` · `AI Assistant`  
**Bottom:** `Settings` (8 sections: Personal Information, Career Preferences, Account & Security, Connected Accounts, Notifications, Appearance, Privacy & Data, Advanced Settings) · `Help` · Compact Profile / Sign Out menu.

Secondary & advanced tools remain accessible contextually (without cluttering the sidebar): ScamShield & Company Details in job views, Skill Gap Analysis in **My Resumes**, Comparison Studio in **Saved Jobs**, Queue/Email History/Interviews in **Applications**, and source/API diagnostics in **Settings → Advanced Settings**. Legacy routes (`/companies`, `/scamshield`, `/skills`, `/compare`, `/what-if`, `/queue`, `/interviews`, `/analytics`, `/integrations`) remain routed with zero broken links.

---

## Architecture Diagrams

### 1. System Architecture

```mermaid
flowchart LR
    subgraph Frontend["Frontend (React 18 + TypeScript + Vite + Tailwind)"]
        AuthUI["Auth Pages (/signin, /signup, /forgot-password, /reset-password, /verify-email)"]
        UI["Simplified 8-Item Soft Pink & White SaaS UI (React.lazy Code-Split)"]
    end

    subgraph Backend["Backend (FastAPI + SQLAlchemy 2.0 + APScheduler)"]
        API["/api/v1/* (13 Routers: Auth, Jobs, Resumes, Apps, Gmail, Copilot, etc.)"]
        Auth["Argon2id + HttpOnly Sessions + CSRF + Rate Limiter"]
        Sec["Security Layer (SSRF, XXE, Fernet, Upload Magic Bytes, Prompt Fence)"]
        Disc["Live Discovery Engine (incl. Ashby) + Seniority/Internship Guards"]
        Match["pdfplumber Parser + 7-Factor Matcher + Proof of Fit + CARE"]
        Fraud["ScamShield AI + Ghost Detector + Company DNA"]
        Studio["Email Composer + Gmail OAuth (Dry-Run Safe)"]
    end

    subgraph Storage["Local Storage (Gitignored)"]
        DB[("SQLite WAL DB (Multi-User Isolated)")]
        Files["data/resumes/ & data/models/"]
    end

    subgraph External["External APIs (Optional / Live)"]
        Boards["Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever, Ashby, Adzuna, JSearch, SerpAPI"]
        DNS["Public DNS / MX / HTTPS"]
        LLM["Gemini / OpenAI-Compatible (Optional)"]
        Google["Google OAuth 2.0 / Gmail API & Optional SMTP"]
    end

    AuthUI & UI --> API
    API --> Auth --> Sec
    API --> Disc --> Boards
    API --> Fraud --> DNS
    API --> Match --> Files
    API --> Studio --> LLM
    Studio --> Google
    Disc & Fraud & Match & Studio --> DB
```

### 2. Multi-Agent Verification & Explicit-Approval Flow

```mermaid
flowchart TD
    A["DiscoveryAgent<br/>(Public Job APIs & Ashby)"] --> B["ExtractionAgent<br/>(Sanitize & Prompt-Injection Fence)"]
    B --> C["ContactVerificationAgent<br/>(Published Emails Only + MX Check)"]
    B --> D["CompanyVerificationAgent<br/>(SSRF-Safe Probe + Recruitment DNA)"]
    C & D --> E["FraudDetectionAgent<br/>(ScamShield + Ghost Job Detector)"]
    E --> F["ResumeMatchingAgent<br/>(7-Factor Per-User Matcher / TF-IDF or MiniLM)"]
    F --> G["RankingAgent<br/>(CARE Score + Safety Overrides)"]
    G --> H["ApplicationSafetyAgent<br/>(Read-Only Gate: Never Auto-Sends)"]
    H -->|"Safe to draft"| I["EmailGenerationAgent<br/>(Grounded Drafts Only)"]
    I --> J{"Explicit User<br/>Approval + Confirm?"}
    J -->|"No"| K["Blocked / Held in Queue"]
    J -->|"Yes"| L["Gmail API / Dry-Run Preview (is_dry_run)"]
    L --> M["OutcomeAnalysisAgent<br/>(Smart Inbox + Feedback Learning)"]
```

### 3. Core Multi-User Database Schema (SQLite WAL)

```mermaid
erDiagram
    users ||--o{ user_sessions : authenticates
    users ||--o{ auth_tokens : verifies_or_resets
    users ||--|| user_profiles : configures
    users ||--o{ resumes : owns
    users ||--o{ user_job_matches : personalizes
    users ||--o{ user_saved_jobs : saves
    users ||--o{ applications : tracks
    users ||--o{ gmail_accounts : connects
    jobs ||--o{ job_source_evidence : corroborated_by
    jobs ||--o{ fraud_assessments : evaluated_by
    jobs ||--o{ recruitment_contacts : exposes
    jobs ||--o{ user_job_matches : scored_against
    resumes ||--o{ user_job_matches : matched_for
    jobs ||--o{ applications : tracked_in
    applications ||--o{ application_events : audits
    applications ||--o{ email_drafts : drafts
    applications ||--o{ send_logs : transmits
    gmail_accounts ||--o{ send_logs : sends_via
```

---

## Soft Pink & White Design System

- **Palette**: Main canvas (`#FCFAFB`), blush surface (`#FBECEF`), white cards & sidebar (`#FFFFFF`), active nav (`#F8E2E9`), strong rose accent (`#B84468`), charcoal primary buttons (`#182421`), hairline borders (`#EEE7E9`).
- **Semantic Status Colors**: Success/Verified (`#18794E`), Warning/Needs Verification (`#A16207`), Danger/High Risk (`#B42336`).
- **Typography**: Compact `Inter` system (`20px` page title, `16px` section, `14px` card, `13px` body/nav/buttons, `12px` metadata, `24px` KPIs) + `JetBrains Mono` for scores/IDs.
- **Themes**: **Soft Pink Light** (default), **Dark Mode**, and **System Preference** with `prefers-reduced-motion` support.

---

## Screenshots

> **Note:** Automated Chrome screenshots and viewport checks (`1366×768`, `1440×900`, `1920×1080`, `390×844`, `360×800`) were blocked because Chrome DevTools remote debugging (`DevToolsActivePort`) was unavailable in the build environment. No mock or fabricated images have been added.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript (strict), Tailwind CSS v3, Vite 5 (`React.lazy` code-splitting), React Router 6, Recharts 2, Lucide Icons, Vitest + React Testing Library |
| **Backend** | Python 3.13, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2, APScheduler, HTTPX, BeautifulSoup4, `lxml` |
| **Auth & Security** | `argon2-cffi` (Argon2id), HttpOnly sessions + CSRF, `cryptography` (Fernet), `email-validator`, `dnspython`, SSRF/XXE/CSV-formula/magic-byte defenses |
| **Resumes & ML** | `pdfplumber`, `pypdf`, `python-docx`, `numpy`, `pandas`, `scikit-learn`, `xgboost`, `joblib` (optional CPU `sentence-transformers` & `transformers`) |
| **Integrations** | Google OAuth 2.0 & Gmail API (`gmail.send` / separate `gmail.readonly`), optional SMTP, optional Google Sign-In, optional Gemini/OpenAI-compatible LLM, Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever, Ashby, Adzuna, JSearch, SerpAPI |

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

### 2. Configure `.env` (Optional — Keyless Sources Work Immediately)
Copy `.env.example` to `.env` and fill in only what you need:

| Variable(s) | Purpose |
|---|---|
| `TOKEN_ENCRYPTION_KEY` | Persistent Fernet key for encrypting Gmail OAuth tokens at rest |
| `COOKIE_SECURE`, `SESSION_TTL_HOURS`, `REMEMBER_ME_TTL_DAYS` | Auth cookie/session security (`COOKIE_SECURE=true` in HTTPS prod) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Optional transactional email for verification & password resets |
| `GOOGLE_LOGIN_CLIENT_ID`, `GOOGLE_LOGIN_CLIENT_SECRET` | Optional Google Sign-In for website login (separate from Gmail OAuth) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Gmail OAuth 2.0 for sending applications (see [docs/gmail_oauth_setup.md](docs/gmail_oauth_setup.md)) |
| `GMAIL_DRY_RUN` | Keep `true` for safe preview mode without sending real emails |
| `ADZUNA_APP_ID`/`KEY`, `RAPIDAPI_KEY`, `SERPAPI_KEY` | Optional keyed India job discovery APIs |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional Gemini API for personalized email & interview prep |

### 3. Run the Application
```powershell
# Terminal 1 — Backend
Set-Location "backend"
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend
Set-Location "frontend"
npm run dev -- --port 5173
```
Or run `.\scripts\start_windows.ps1`.
- **Frontend:** `http://localhost:5173`
- **Backend API Docs (Swagger):** `http://127.0.0.1:8000/docs`

### 4. Claiming Legacy Pre-Auth Data (Existing Local DBs Only)
After upgrading an older single-user database and registering your account in the browser:
```powershell
& "backend\.venv\Scripts\python.exe" scripts\claim_legacy_workspace.py --email you@example.com
```

### 5. Run Tests
```powershell
.\scripts\run_tests.ps1
```

---

## Verified Test Results (Latest Run)

| Suite | Command | Result |
|---|---|---|
| Backend (`backend/tests/`) | `pytest -q` | **29 passed, 0 failed** (incl. multi-user auth, Argon2id, CSRF, 3-user isolation, Experience vs. Education parsing, same-filename re-upload, failed-replace rollback, seniority guards, mock Gmail failure tracking) |
| Frontend Typecheck | `npx tsc --noEmit` | **0 errors** |
| Frontend Integration | `npx vitest run` | **6 passed, 0 failed** (auth redirect, Sign Up, 8-item sidebar, Discover, My Resumes, 8-tab Settings) |
| Frontend Production Build | `npm run build` | **Passed** (`dist/assets/index-*.js`: `237.33 kB` / `71.69 kB` gzip via `React.lazy` code-splitting) |
| Live API Smoke Check | `127.0.0.1:8000` | **Passed** (`401` on all 7 unauth private routes; new empty user sees `0` matched jobs, `0` resumes, Gmail disconnected) |

---

## Project Structure

```
careerpilot-ai/
├── backend/
│   ├── app/
│   │   ├── agents/         # 10-agent orchestrator & permission registry
│   │   ├── api/            # FastAPI /api/v1 routers (13 modules incl. auth.py)
│   │   ├── integrations/   # Job connectors (incl. ashby.py) & LLM client
│   │   ├── ml/             # EMSCAD trainer, features, embeddings, transformer adapter
│   │   ├── models/         # Multi-user SQLAlchemy ORM entities & Pydantic schemas
│   │   ├── services/       # auth_service, matching, resume_service, discovery, fraud, CARE, Gmail
│   │   ├── config.py       # Env configuration (auth, SMTP, OAuth, APIs)
│   │   ├── database.py     # SQLite WAL engine, additive migrations & legacy quarantine
│   │   ├── security.py     # SSRF, Fernet, upload magic bytes, prompt fence, CSV safety
│   │   └── main.py
│   ├── tests/              # Pytest unit, integration, auth & isolation suite (29 tests)
│   ├── requirements.txt
│   └── requirements-optional.txt
├── frontend/
│   └── src/
│       ├── api/            # Cookie + CSRF typed REST client
│       ├── components/     # Simplified 8-item Layout, BrandLogo, Badges, CommandPalette
│       ├── context/        # AuthContext & 3-mode ThemeContext
│       ├── pages/          # Auth pages, Overview, Discover, Resumes, Applications, Settings, etc.
│       └── test/           # Vitest integration tests (6 tests)
├── data/                   # Runtime DB, backups, resumes, datasets & models (gitignored)
├── docs/                   # Design system, architecture, audit, ML, security, setup guides
├── scripts/                # Setup, start, test, training & claim_legacy_workspace.py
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
