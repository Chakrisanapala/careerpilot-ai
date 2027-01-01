# CareerPilot AI — Architecture

**Workspace:** `d:\Desktop\CareerPilot-AI`

## Stack
- **Frontend**: React 18, TypeScript (strict), Tailwind CSS v3 (custom tokens), Vite 5, Recharts 2, Lucide React, Vitest + React Testing Library.
- **Backend**: Python 3.13, FastAPI, SQLAlchemy 2.0, SQLite WAL (with additive migrations), APScheduler, HTTPX, BeautifulSoup4, `lxml`, `cryptography`, `dnspython`, `email-validator`, `pypdf`, `python-docx`, `scikit-learn`, `xgboost`, `google-auth`, `google-api-python-client`.

## Backend Routers (`/api/v1`)
1. `health` — readiness & integration booleans
2. `dashboard` — DB metrics summary
3. `jobs` — batched listing, sorting, NL-fed filters, `/discover/start`, polling, `/cancel`, availability probes, manual import
4. `fraud` — EMSCAD status, trainer, re-evaluation
5. `emails` — contact verification, grounded drafts (6 writing styles) with safety warnings
6. `resumes` — magic-byte-validated PDF/DOCX upload, parsing, match scoring, downloads
7. `gmail` — OAuth 2.0 (`gmail.send` initial, separate `gmail.readonly` upgrade), explicit approval send, mock transport support, `/delivery-failures`
8. `applications` — 13-state workflow, append-only audit trail, outcome feedback capture, formula-safe CSV export
9. `analytics` — real SQL aggregations
10. `settings` — DB-merged preferences, secret-free env booleans
11. `intelligence` — Recruitment DNA, Ghost Jobs, Hidden Opportunities, Skill Gaps, CARE Ranking/Feedback, Smart Inbox, Interview Prep, 10-Agent Pipeline & `AgentTrace`
12. `copilot` — NL Search Parser, Daily Career Brief, Opportunity Passport, Proof of Fit, Application Readiness, Job Comparison Studio, Career What-If Engine, Email Quality Checker, Grounded Career Assistant, Saved Searches/Jobs, Hidden Jobs, Editable User Profile

## Frontend Routes
- Public & Setup: `/` (`LandingPage`), `/onboarding` (`OnboardingPage`)
- Workspace: `/overview`, `/discover`, `/saved`, `/queue` (`ApplicationStudioPage`)
- Intelligence: `/assistant`, `/companies`, `/scamshield`, `/skills`, `/compare`, `/what-if`, `/intelligence`
- Applications: `/applications` (`ApplicationsBoardPage` Kanban + Table), `/inbox`, `/interviews`, `/analytics`
- Personal: `/resumes`, `/profile`, `/integrations`, `/settings`
- Legacy aliases preserved: `/dashboard`, `/verified`, `/suspicious`, `/composer`, `/tracker`, `/gmail`, `/jobs/:id`

## Security & Safety Boundaries
- SSRF guard (`validate_external_url`), XXE rejection, prompt-injection delimiter fencing (`<untrusted_job_data>`), `ApplicationSafetyAgent` read-only invariant (`can_send_autonomously: False`), Fernet token encryption at rest, magic-byte upload checks, and CSV formula neutralization.
