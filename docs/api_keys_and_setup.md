# API Keys & External Dependencies Guide

CareerPilot AI works immediately out of the box with **keyless public sources** (Remotive, Arbeitnow, RemoteOK, configurable Greenhouse/Lever public boards, JSON-LD company career pages) and a **grounded local email template fallback**. Additional paid/free-tier API keys unlock broader India-specific job coverage and LLM-generated emails.

| Integration | Env Variable(s) | Required? | Purpose |
|---|---|---|---|
| Adzuna India API | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Optional | Live India job search (`api.adzuna.com/v1/api/jobs/in`) |
| RapidAPI JSearch | `RAPIDAPI_KEY` | Optional | India internships & fresher roles aggregated via JSearch |
| SerpAPI Google Jobs | `SERPAPI_KEY` | Optional | Google Jobs India search (`gl=in`) |
| Greenhouse Boards | `GREENHOUSE_BOARDS` | Optional | Comma-separated public company board slugs |
| Lever Companies | `LEVER_COMPANIES` | Optional | Comma-separated public company slugs |
| Company Career Pages | `COMPANY_CAREER_URLS` | Optional | Comma-separated career URLs publishing `schema.org/JobPosting` JSON-LD |
| Gemini API | `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional | Personalized grounded email generation |
| OpenAI-Compatible LLM | `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | Optional | Alternative LLM provider |
| Google OAuth / Gmail | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Optional | Sending explicitly approved application emails |
| Token Encryption | `TOKEN_ENCRYPTION_KEY` | Recommended | Fernet key encrypting OAuth tokens at rest in SQLite |

## Optional ML / Browser Dependencies (Windows 11, 16 GB RAM, CPU-only)
By default `backend/requirements.txt` stays lean and fast using `scikit-learn`, `xgboost`, and `TfidfVectorizer` cosine similarity (`tfidf_fallback`). To enable neural semantic embeddings (`sentence-transformers/all-MiniLM-L6-v2`) or Playwright:
```powershell
.\scripts\setup_windows.ps1 -InstallOptionalML
```
