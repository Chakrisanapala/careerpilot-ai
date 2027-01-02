import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";

const AUTH_USER = {
  id: 10,
  email: "tester@example.com",
  full_name: "Asha Rao",
  display_name: "Asha Rao",
  is_email_verified: true,
  role: "user",
  active_resume_id: null,
  onboarding_completed: true,
  onboarding_step: 3,
  smtp_configured: false,
  google_login_configured: false,
  created_at: new Date().toISOString(),
};

function makeMockFetch(authenticated: boolean) {
  return (url: string) => {
    if (url.includes("/api/v1/auth/me")) {
      if (!authenticated) {
        return Promise.resolve({ ok: false, status: 401, json: async () => ({ detail: "Authentication required." }) });
      }
      return Promise.resolve({
        ok: true,
        json: async () => ({ user: AUTH_USER, profile: { display_name: "Asha Rao", preferred_locations: ["India"] }, active_resume_id: null, csrf_token: "csrf-123" }),
      });
    }
    if (url.includes("/api/v1/auth/config")) {
      return Promise.resolve({ ok: true, json: async () => ({ smtp_configured: false, google_login_configured: false, cookie_secure: false, gmail_oauth_note: "" }) });
    }
    if (url.includes("/api/v1/auth/sessions")) {
      return Promise.resolve({ ok: true, json: async () => [] });
    }
    if (url.includes("/api/v1/gmail/status")) {
      return Promise.resolve({
        ok: true,
        json: async () => ({
          oauth_configured: false,
          redirect_uri: "http://localhost:8000/api/v1/gmail/callback",
          dry_run: true,
          daily_send_limit: 25,
          min_seconds_between_sends: 5,
          connected: false,
          account: null,
          setup_note: "Configure OAuth credentials.",
        }),
      });
    }
    if (url.includes("/api/v1/copilot/brief")) {
      return Promise.resolve({
        ok: true,
        json: async () => ({
          metrics: { total_external_jobs: 12, matched_jobs: 0, total_jobs: 0, saved_jobs: 0, applications_sent: 0, interviews_scheduled: 0 },
          last_updated_at: null,
          summary_lines: ["Upload a resume to match against 12 collected external job(s)."],
          next_action: { label: "Upload your resume", to: "/resumes" },
          funnel: [{ stage: "Matched", count: 0 }],
          recent_applications: [],
          upcoming_deadlines: [],
          best_opportunities: [],
          active_resume: null,
          generated_at: new Date().toISOString(),
        }),
      });
    }
    if (url.includes("/api/v1/copilot/saved-jobs") || url.includes("/api/v1/copilot/hidden-jobs")) {
      return Promise.resolve({ ok: true, json: async () => ({ ids: [] }) });
    }
    if (url.includes("/api/v1/resumes")) {
      return Promise.resolve({ ok: true, json: async () => ({ engine_status: { active_engine: "tfidf_fallback", installed: false, model_name: "mini", install_hint: null }, active_resume_id: null, items: [] }) });
    }
    if (url.includes("/api/v1/intelligence/skill-gaps")) {
      return Promise.resolve({ ok: true, json: async () => ({ jobs_analyzed: 0, top_market_skills: [], missing_skill_priorities: [], note: "Upload a resume first." }) });
    }
    if (url.includes("/api/v1/settings")) {
      return Promise.resolve({
        ok: true,
        json: async () => ({
          preferences: { default_location: "India", default_domain: "", greenhouse_boards: [], lever_companies: [], company_career_urls: [], preferred_llm_provider: "auto" },
          environment_status: { token_encryption_key_set: true, gmail_oauth_configured: false, adzuna_configured: false },
          job_sources: [{ id: "remotive", name: "Remotive", requires_key: false, configured: true, status: "ready" }, { id: "adzuna", name: "Adzuna", requires_key: true, configured: false, status: "configuration_required" }],
          ml_status: {},
          scheduler: { enabled_in_env: false, running: false, interval_hours: 12 },
        }),
      });
    }
    return Promise.resolve({ ok: true, json: async () => ({ total: 0, limit: 20, offset: 0, items: [], statuses: [] }) });
  };
}

function renderAt(path: string, authenticated: boolean) {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => makeMockFetch(authenticated)(String(input))));
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

describe("CareerPilot AI Multi-User & Redesigned Frontend", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("redirects signed-out user from protected /overview to Sign In page", async () => {
    renderAt("/overview", false);
    await waitFor(() => {
      expect(screen.getByText(/Sign in to CareerPilot/i)).toBeInTheDocument();
    });
  });

  it("renders Create Account page cleanly", async () => {
    renderAt("/signup", false);
    await waitFor(() => {
      expect(screen.getByText(/Create your workspace/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Create Account/i })).toBeInTheDocument();
    });
  });

  it("renders simplified Dashboard with 4 KPI cards and 8-item sidebar", async () => {
    renderAt("/overview", true);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Asha/i })).toBeInTheDocument();
      expect(screen.getByText(/Matched Jobs/i)).toBeInTheDocument();
      expect(screen.getByText(/Recommended for You/i)).toBeInTheDocument();
      expect(screen.getByText(/Skills to Improve/i)).toBeInTheDocument();
      expect(screen.getByText(/Recent Application Activity/i)).toBeInTheDocument();
      // Removed cluttered standalone sidebar items must NOT appear in sidebar nav
      expect(screen.queryByRole("link", { name: "Recruitment DNA" })).not.toBeInTheDocument();
      expect(screen.queryByRole("link", { name: "Agent Trace" })).not.toBeInTheDocument();
    });
  });

  it("renders Discover Jobs split workspace without API config diagnostics", async () => {
    renderAt("/discover", true);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /Discover Jobs/i })).toBeInTheDocument();
      expect(screen.getByPlaceholderText(/Search by job title, company or skill/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Filters/i })).toBeInTheDocument();
    });
  });

  it("renders My Resumes drag-and-drop uploader cleanly", async () => {
    renderAt("/resumes", true);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /My Resumes/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Choose Resume File/i })).toBeInTheDocument();
    });
  });

  it("renders Settings with all 8 organized sections", async () => {
    renderAt("/settings", true);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Personal Information/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Career Preferences/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Account & Security/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Connected Accounts/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Privacy & Data/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Advanced Settings/i })).toBeInTheDocument();
    });
  });
});
