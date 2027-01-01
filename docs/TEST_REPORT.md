# CareerPilot AI — Test & QA Report

## Automated Test Results
| Suite | Command | Passed | Failed | Runtime |
|---|---|---:|---:|---:|
| Backend (`backend/tests/`) | `pytest -v` | **25** | **0** | 11.25 s |
| Frontend Typecheck | `npm run typecheck` | **Pass** | **0** | — |
| Frontend Integration (`app.test.tsx`) | `npm test` (`vitest run`) | **5** | **0** | 13.87 s |
| Frontend Production Build | `npm run build` (`vite build`) | **Pass** | **0** | 19.42 s |

*Note: Backend emitted 1 non-blocking `StarletteDeprecationWarning`; Vite printed a standard >500 kB chunk-size advisory due to Recharts.*

## New Copilot Tests Added (`test_copilot_features.py`)
- `test_nl_search_parser` — verifies natural-language query parsing (`paid`, `remote`, `internship`, `48 hours` → `3d`, student note).
- `test_passport_proof_readiness_compare_whatif_quality_and_assistant` — verifies Career Brief, Opportunity Passport disclaimer, Proof of Fit (`python` = `proven_in_project`, `power bi` = `missing`), Readiness (`APPLICATION BLOCKED` on scam job), Comparison Studio, What-If simulator, Email Quality Checker, Grounded Assistant citations, and editable Profile CRUD.

## Bugs Found & Fixed During Testing
1. `upsert_discovered_job()` left `skills_json` empty when connectors omitted pre-parsed `skills`; added automatic `extract_skills()` fallback in both `job_discovery.py` and `copilot_service.py`.
2. Earlier stage fixes preserved: duplicate-send `400` ordering, `ghost_detector.py` expired vs stale distinction, `smart_inbox.py` `mailer-daemon` bounce correlation, leakage-guard pre-split deduplication, and strict TS typing in `DiscoverJobsPage.tsx`.

## Live Server Startup Verification
- Backend daemon (`uvicorn app.main:app --host 127.0.0.1 --port 8000`, `GMAIL_DRY_RUN=true`): **Started cleanly** (`Application startup complete.`).
- Frontend daemon (`vite --port 5173`): **Started cleanly** (`VITE v5.4.21 ready in 1042 ms`, `http://localhost:5173/`).

## Real Read-Only Discovery Smoke Test (Zero Emails Sent)
- Remotive (`ok`, 3 jobs, `1099.2 ms`), Arbeitnow (`ok`, 3 jobs, `7788.3 ms`), RemoteOK (`ok`, 1 job, `8676.7 ms`).
- Complete E2E workflow on real Remotive listing completed in `24.69 s` with Python traced heap peak **`15.14 MB`**.

## Live Browser Visual QA Status (Honest Limitation)
- Attempted to run the `browser` subagent across `/`, `/overview`, `/discover`, `/queue`, `/applications`, `/assistant`, `/compare`, `/what-if`, `/onboarding`, `/integrations`, `/settings`, and 7 viewports (`1920×1080` through `360×800`).
- **Blocked by environment**: Google Chrome remote debugging was not active (`ENOENT: C:\Users\chakr\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`).
- **Zero screenshots were captured and no routes were visually inspected in Chrome.** Enable `chrome://inspect/#remote-debugging` in Chrome to run the automated visual & multi-viewport pass on demand.
