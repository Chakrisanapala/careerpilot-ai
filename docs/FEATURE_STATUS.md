# CareerPilot AI — Feature Status Matrix

| Feature | Status | Notes |
|---|---|---|
| Premium Design System (Light/Dark) | **Complete** | Exact hex tokens, Inter/Plus Jakarta Sans/JetBrains Mono, custom SVG logo, reduced-motion |
| Landing Page (`/`) | **Complete** | Interactive journey visual, honest `Demonstration preview`, FAQ, zero fake testimonials/counts |
| Grouped Collapsible Sidebar + Top Nav + `Ctrl+K` | **Complete** | Workspace, Intelligence, Applications, Personal groups + notifications + Gmail badge |
| Personalized Overview (`/overview`) | **Complete** | Dynamic time/name greeting, paper-plane SVG, Career Brief, Best Opps, Funnel, Deadlines |
| Split-Screen Discover Jobs (`/discover`) | **Complete** | Split / Card / Table views, NL search parser, Save/Hide/Compare/Reset, Saved Searches |
| Live Discovery Radar | **Complete** | Real background polling, SVG sweep animation, Cancel, source-wise stats, duplicates count |
| Opportunity Passport | **Complete** | Backend `/copilot/passport/{id}` + Split inspector; honest missing-evidence disclaimer |
| Proof of Fit | **Complete** | Side-by-side `Requirement | Resume Evidence | Status`, grounded in real resume text |
| Application Readiness Checklist | **Complete** | 10 real checks → `READY TO REVIEW` / `NEEDS ATTENTION` / `APPLICATION BLOCKED` + fix links |
| ScamShield AI | **Complete** | Rules + URL + DNS/MX + impersonation + optional EMSCAD ML trainer (dataset not present yet) |
| Job Comparison Studio (`/compare`) | **Complete** | Up to 4 jobs side-by-side with priority sliders and highlighted winners |
| Career What-If Engine (`/what-if`) | **Complete** | Simulates adding skills / onsite cities / unpaid roles over real DB jobs |
| AI Career Command Center (`/assistant`) | **Complete** | Grounded Q&A over live DB rows with clickable references; never sends emails |
| 3-Panel Gmail Application Studio (`/queue`) | **Complete** | 6 writing styles, Undo, Regenerate, Email Quality Checker, Resume preview, Readiness, Delivery Failures tab |
| Interactive Kanban + Table Tracker (`/applications`) | **Complete** | Drag-and-drop updates, timeline drawer, Gmail IDs, safe CSV export |
| Onboarding Wizard (`/onboarding`) & Profile (`/profile`) | **Complete** | 7-step setup wizard + editable local profile (quick-load template optional, never hardcoded) |
| Interview Prep (`/interviews`) | **Complete** | Grounded JD + resume questions (technical, project deep-dives, behavioral, skill gaps) |
| Smart Inbox (`/inbox`) | **Implemented (Auth Gated)** | Classifier + bounce tracking tested; live Gmail sync requires separate `gmail.readonly` OAuth |
| Live Gmail Sending | **Implemented (Creds Required)** | Verified with `GMAIL_DRY_RUN=true` and `MockGmailTransport`; real sending needs OAuth creds in `.env` |
| EMSCAD Production ML Model | **Pipeline Ready (Dataset Missing)** | Place `fake_job_postings.csv` in `data/datasets/` and run `train_fraud_model.ps1` |
| Keyed India Job APIs (Adzuna/JSearch/SerpAPI) | **Implemented (Keys Required)** | Reports `configuration_required` honestly until keys set in `.env` |
| Optional Neural Embeddings (`sentence-transformers`) | **Optional (Not Installed)** | Transparent `tfidf_fallback` active |
| Live Chrome Visual QA (7 viewports) | **Blocked (Env)** | Chrome remote debugging (`DevToolsActivePort`) not enabled on this machine |
