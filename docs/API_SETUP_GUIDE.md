# CareerPilot AI — API & OAuth Setup Guide

## Works Immediately Without Keys
- **Keyless Job Sources**: Remotive, Arbeitnow, RemoteOK, public Greenhouse/Lever boards, JSON-LD company career pages.
- **Email Generation**: Grounded deterministic local template fallback (6 writing styles).
- **Resume Matching**: `TfidfVectorizer` cosine similarity (`tfidf_fallback`) + Proof of Fit evidence mapper.
- **Fraud & Ghost Checks**: Rule engine, DNS/MX, brand impersonation, URL safety, ghost risk, CARE ranking.

## Optional `.env` Variables
Copy `.env.example` → `.env` and populate only what you want to enable:

| Key(s) | Provider / Purpose |
|---|---|
| `TOKEN_ENCRYPTION_KEY` | Persistent Fernet key (`Fernet.generate_key().decode()`) for OAuth tokens at rest |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Adzuna India Jobs API |
| `RAPIDAPI_KEY` | RapidAPI JSearch (India internships/fresher roles) |
| `SERPAPI_KEY` | SerpAPI Google Jobs India (`gl=in`) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini API email/prep generation |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Optional OpenAI-compatible LLM provider |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Gmail OAuth 2.0 (`http://localhost:8000/api/v1/gmail/callback`) — see [gmail_oauth_setup.md](gmail_oauth_setup.md) |
| `GMAIL_DRY_RUN` | Safety safeguard (`true` simulates sends without contacting Gmail send API) |
| `GREENHOUSE_BOARDS`, `LEVER_COMPANIES`, `COMPANY_CAREER_URLS` | Optional ATS boards/career URLs (also editable in Settings) |

## Optional ML / Dataset Setup
1. Place real EMSCAD CSV at `data/datasets/fake_job_postings.csv` and run `.\scripts\train_fraud_model.ps1`.
2. Optional CPU neural embeddings (`sentence-transformers`): run `.\scripts\setup_windows.ps1 -InstallOptionalML`.
