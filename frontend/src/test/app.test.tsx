import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { ThemeProvider } from "../context/ThemeContext";

function mockFetch(url: string) {
  if (url.includes("/api/v1/health")) {
    return Promise.resolve({ ok: true, json: async () => ({ status: "ok", integrations: {} }) });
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
        metrics: { total_jobs: 0, newly_discovered_24h: 0, high_confidence: 0, strong_matches: 0, pending_applications: 0, interviews_scheduled: 0, suspicious_blocked: 0, recruiter_replies: 0, resumes_uploaded: 0 },
        summary_lines: ["No jobs have been discovered yet. Launch a live discovery scan to populate today's brief."],
        next_action: { label: "Upload your resume", to: "/resumes" },
        funnel: [{ stage: "Discovered", count: 0 }],
        upcoming_deadlines: [],
        best_opportunities: [],
        generated_at: new Date().toISOString(),
      }),
    });
  }
  if (url.includes("/api/v1/copilot/profile")) {
    return Promise.resolve({ ok: true, json: async () => ({ name: "", onboarding_completed: false }) });
  }
  if (url.includes("/api/v1/copilot/saved-jobs") || url.includes("/api/v1/copilot/hidden-jobs")) {
    return Promise.resolve({ ok: true, json: async () => ({ ids: [] }) });
  }
  if (url.includes("/api/v1/copilot/saved-searches")) {
    return Promise.resolve({ ok: true, json: async () => [] });
  }
  if (url.includes("/api/v1/copilot/what-if")) {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        hypothetical_disclaimer: "Hypothetical simulation.",
        total_active_jobs: 0,
        current_eligible_count: 0,
        simulated_eligible_count: 0,
        additional_matches: 0,
        avg_skill_compat_before: 0,
        avg_skill_compat_after: 0,
        newly_unlocked_jobs: [],
        remaining_top_missing_skills: [],
      }),
    });
  }
  if (url.includes("/api/v1/gmail/logs") || url.includes("/api/v1/gmail/delivery-failures") || url.includes("/api/v1/intelligence/agent-traces")) {
    return Promise.resolve({ ok: true, json: async () => [] });
  }
  if (url.includes("/api/v1/intelligence/care/rankings")) {
    return Promise.resolve({ ok: true, json: async () => ({ calibration_note: "Heuristic score", feedback_status: { note: "Need 10 outcomes." }, items: [] }) });
  }
  if (url.includes("/api/v1/intelligence/skill-gaps")) {
    return Promise.resolve({ ok: true, json: async () => ({ jobs_analyzed: 0, top_market_skills: [], missing_skill_priorities: [], note: "No jobs yet." }) });
  }
  if (url.includes("/api/v1/settings")) {
    return Promise.resolve({
      ok: true,
      json: async () => ({
        preferences: { default_location: "India", default_domain: "", greenhouse_boards: [], lever_companies: [], company_career_urls: [], preferred_llm_provider: "auto" },
        environment_status: { token_encryption_key_set: false, gmail_oauth_configured: false, gemini_configured: false, openai_compat_configured: false, adzuna_configured: false, jsearch_configured: false, serpapi_configured: false, active_llm_provider: "template_fallback" },
        job_sources: [{ id: "remotive", name: "Remotive", requires_key: false, configured: true, status: "ready" }, { id: "adzuna", name: "Adzuna", requires_key: true, configured: false, status: "configuration_required" }],
        ml_status: {},
        scheduler: { enabled_in_env: false, running: false, interval_hours: 12 },
      }),
    });
  }
  return Promise.resolve({ ok: true, json: async () => ({ total: 0, items: [], statuses: [] }) });
}

describe("CareerPilot AI Redesigned Frontend Integration", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => mockFetch(String(input))));
    localStorage.clear();
  });

  it("renders premium Landing Page with honest demonstration preview label", () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/"]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.getByText(/Your next opportunity,/i)).toBeInTheDocument();
    expect(screen.getByText(/Demonstration preview/i)).toBeInTheDocument();
  });

  it("renders personalized Soft Pink Overview Dashboard", async () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/overview"]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    );
    await waitFor(() => {
      expect(screen.getByText(/Here is your job search overview/i)).toBeInTheDocument();
      expect(screen.getByText(/Jobs Discovered/i)).toBeInTheDocument();
      expect(screen.getByText(/No opportunities discovered yet/i)).toBeInTheDocument();
    });
  });

  it("renders Help & Safety Guide page", () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/help"]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.getByText(/Help & Safety Guide/i)).toBeInTheDocument();
    expect(screen.getByText(/Ctrl \+ K/i)).toBeInTheDocument();
  });

  it("renders Gmail integrations configuration-required status honestly", async () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/integrations"]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    );
    await waitFor(() => {
      expect(screen.getByText(/Google Cloud Console Setup Required/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Connect Gmail/i })).toBeDisabled();
    });
  });

  it("renders Settings secret status badges honestly", async () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/settings"]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    );
    await waitFor(() => {
      expect(screen.getByText(/Environment Secret Status/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Adzuna/i).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("renders Career What-If Engine with hypothetical disclaimer", async () => {
    render(
      <ThemeProvider>
        <MemoryRouter initialEntries={["/what-if"]}>
          <AppRoutes />
        </MemoryRouter>
      </ThemeProvider>
    );
    await waitFor(() => {
      expect(screen.getByText(/Career What-If Engine/i)).toBeInTheDocument();
      expect(screen.getByText(/Hypothetical simulation/i)).toBeInTheDocument();
    });
  });
});
