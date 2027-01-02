import type {
  ApplicationItem,
  EmailDraft,
  GmailStatus,
  HealthResponse,
  JobDetail,
  JobListItem,
  ResumeItem,
  ResumeMatch,
} from "../types";

const BASE = "/api/v1";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

let _csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  _csrfToken = token;
}

function readCsrfCookie(): string | null {
  if (_csrfToken) return _csrfToken;
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(/(?:^|;\s*)cp_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const method = (options?.method || "GET").toUpperCase();
  const csrf = !SAFE_METHODS.has(method) ? readCsrfCookie() : null;
  const res = await fetch(`${BASE}${path}`, {
    credentials: "include",
    headers: {
      ...(options?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
      ...(options?.headers || {}),
    },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthResponse>("/health"),

  // Authentication & Account Management
  authConfig: () => request<{ smtp_configured: boolean; google_login_configured: boolean; cookie_secure: boolean; gmail_oauth_note: string }>("/auth/config"),
  authMe: () => request<{ user: import("../context/AuthContext").AuthUser; profile: Record<string, unknown>; active_resume_id: number | null; csrf_token: string | null }>("/auth/me"),
  authRegister: (payload: { full_name: string; email: string; password: string; confirm_password: string }) =>
    request<{ user: import("../context/AuthContext").AuthUser; profile: Record<string, unknown>; csrf_token: string; email_verification_sent: boolean; email_delivery_status: string; email_delivery_note: string }>("/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  authLogin: (payload: { email: string; password: string; remember_me: boolean }) =>
    request<{ user: import("../context/AuthContext").AuthUser; profile: Record<string, unknown>; active_resume_id: number | null; csrf_token: string }>("/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  authLogout: () => request<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
  authLogoutAll: () => request<{ logged_out_all: boolean }>("/auth/logout-all", { method: "POST" }),
  authUpdateProfile: (profile: Record<string, unknown>) =>
    request<{ user: import("../context/AuthContext").AuthUser; profile: Record<string, unknown> }>("/auth/profile", { method: "PUT", body: JSON.stringify({ profile }) }),
  authChangePassword: (current_password: string, new_password: string, confirm_password: string) =>
    request<{ password_updated: boolean }>("/auth/change-password", { method: "POST", body: JSON.stringify({ current_password, new_password, confirm_password }) }),
  authForgotPassword: (email: string) =>
    request<{ email_sent: boolean; email_delivery_status: string; message: string }>("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email }) }),
  authResetPassword: (token: string, new_password: string, confirm_password: string) =>
    request<{ password_reset: boolean }>("/auth/reset-password", { method: "POST", body: JSON.stringify({ token, new_password, confirm_password }) }),
  authVerifyEmail: (token: string) =>
    request<{ email_verified: boolean }>("/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) }),
  authResendVerification: () =>
    request<{ email_sent: boolean; email_delivery_status: string; message: string }>("/auth/resend-verification", { method: "POST" }),
  authSessions: () => request<{ id: number; user_agent: string; ip_address: string; remember_me: boolean; is_current: boolean; created_at: string; last_seen_at: string; expires_at: string }[]>("/auth/sessions"),
  authRevokeSession: (id: number) => request<{ revoked: number }>(`/auth/sessions/${id}`, { method: "DELETE" }),
  authExportData: () => request<Record<string, unknown>>("/auth/export-data"),
  authDeleteAccount: (password: string, confirm_delete: boolean) =>
    request<{ deleted: boolean }>("/auth/account", { method: "DELETE", body: JSON.stringify({ password, confirm_delete }) }),

  dashboard: () =>
    request<{
      kpis: Record<string, number>;
      trust_distribution: { name: string; key: string; count: number }[];
      recent_discovery_runs: { id: number; query: string; status: string; jobs_found: number; jobs_added: number; duplicates_skipped: number; started_at: string }[];
      recent_jobs: { id: number; title: string; company: string; location: string; source_name: string; work_mode: string; trust_score: number | null; classification: string; discovered_at: string }[];
      ml_status: Record<string, unknown>;
    }>("/dashboard"),

  listJobs: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) qs.set(k, String(v));
    });
    return request<{ total: number; limit: number; offset: number; has_more?: boolean; items: JobListItem[] }>(`/jobs?${qs.toString()}`);
  },

  discoverJobs: (payload: Record<string, unknown>) =>
    request<{ run_id: number; status: string; jobs_found: number; jobs_added: number; duplicates_skipped: number; sources: Record<string, { status: string; count: number; note?: string; error?: string }>; error_summary?: string | null }>("/jobs/discover", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  startDiscovery: (payload: Record<string, unknown>) =>
    request<{ run_id: number; status: string; progress_pct: number; total_sources: number; completed_sources: number; current_source: string; jobs_found: number; jobs_added: number; duplicates_skipped: number; sources: Record<string, { status: string; count: number; note?: string; error?: string }>; error_summary?: string | null }>("/jobs/discover/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  pollDiscoveryRun: (runId: number) =>
    request<{ run_id: number; status: string; progress_pct: number; total_sources?: number; completed_sources?: number; current_source?: string; jobs_found: number; jobs_added: number; duplicates_skipped: number; cancel_requested?: boolean; sources: Record<string, { status: string; count: number; note?: string; error?: string }>; error_summary?: string | null }>(`/jobs/discovery-runs/${runId}`),

  cancelDiscoveryRun: (runId: number) =>
    request<{ run_id: number; cancel_requested: boolean }>(`/jobs/discovery-runs/${runId}/cancel`, { method: "POST" }),

  discoveryRuns: () =>
    request<{ id: number; query: string; status: string; jobs_found: number; jobs_added: number; duplicates_skipped: number; source_results: Record<string, { status: string; count: number; note?: string; error?: string }>; started_at: string }[]>("/jobs/discovery-runs"),

  getJob: (id: number) => request<JobDetail>(`/jobs/${id}`),
  verifyJob: (id: number) => request<{ job_id: number; trust_score: number; classification: string; summary: string }>(`/jobs/${id}/verify`, { method: "POST" }),
  checkJobAvailability: (id: number) => request<{ job_id: number; availability_status: string; http_status: number | null; is_active: boolean }>(`/jobs/${id}/check-availability`, { method: "POST" }),
  createManualJob: (payload: Record<string, unknown>) => request<{ job: JobListItem; is_new: boolean }>("/jobs/manual", { method: "POST", body: JSON.stringify(payload) }),
  deleteJob: (id: number) => request<{ deleted: number }>(`/jobs/${id}`, { method: "DELETE" }),

  verifyEmail: (payload: { email: string; company_website?: string; company_name?: string }) =>
    request<Record<string, unknown>>("/emails/verify", { method: "POST", body: JSON.stringify(payload) }),

  fraudStatus: () => request<{ emscad: Record<string, unknown>; transformer: Record<string, unknown>; history: Record<string, unknown>[] }>("/fraud/status"),
  trainFraudModel: (payload: { test_size?: number; random_state?: number } = {}) =>
    request<Record<string, unknown>>("/fraud/train", { method: "POST", body: JSON.stringify(payload) }),
  reevaluateAllFraud: () => request<{ evaluated: number; classifications: Record<string, number> }>("/fraud/reevaluate-all", { method: "POST" }),

  listResumes: () => request<{ engine_status: { active_engine: string; installed: boolean; model_name: string; install_hint: string | null }; active_resume_id: number | null; items: ResumeItem[] }>("/resumes"),
  previewParseResume: (formData: FormData) => request<{ original_filename: string; file_extension: string; file_size_bytes: number; text_length: number; parsed: Record<string, unknown> }>("/resumes/preview-parse", { method: "POST", body: formData }),
  uploadResume: (formData: FormData) => request<ResumeItem>("/resumes/upload", { method: "POST", body: formData }),
  replaceResume: (id: number, formData: FormData) => request<ResumeItem>(`/resumes/${id}/replace`, { method: "PUT", body: formData }),
  activateResume: (id: number) => request<{ resume: ResumeItem; recomputed: Record<string, unknown> }>(`/resumes/${id}/activate`, { method: "POST" }),
  updateResume: (id: number, payload: Record<string, unknown>) =>
    request<ResumeItem>(`/resumes/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteResume: (id: number) => request<{ deleted: number; archived_for_history?: boolean }>(`/resumes/${id}`, { method: "DELETE" }),
  matchJobResumes: (jobId: number, resumeId?: number) =>
    request<{ job_id: number; matches: ResumeMatch[] }>(`/resumes/match/${jobId}`, {
      method: "POST",
      body: JSON.stringify(resumeId ? { resume_id: resumeId } : {}),
    }),

  listDrafts: (jobId?: number) => request<EmailDraft[]>(jobId ? `/emails/drafts?job_id=${jobId}` : "/emails/drafts"),
  generateDraft: (payload: { job_id: number; resume_id: number; recipient_email?: string; custom_note?: string; tone?: string; provider_override?: string }) =>
    request<EmailDraft>("/emails/drafts/generate", { method: "POST", body: JSON.stringify(payload) }),
  updateDraft: (id: number, payload: { recipient_email?: string; subject: string; body: string }) =>
    request<EmailDraft>(`/emails/drafts/${id}`, { method: "PUT", body: JSON.stringify(payload) }),

  listApplications: (status = "all", q = "") =>
    request<{ statuses: string[]; total: number; items: ApplicationItem[] }>(`/applications?status=${encodeURIComponent(status)}&q=${encodeURIComponent(q)}`),
  createApplication: (payload: { job_id: number; resume_id?: number; recipient_email?: string; application_channel?: "email" | "portal"; status?: string; notes?: string }) =>
    request<ApplicationItem>("/applications", { method: "POST", body: JSON.stringify(payload) }),
  updateApplicationStatus: (id: number, payload: { status: string; reason: string; actor?: string; evidence?: Record<string, unknown> }) =>
    request<ApplicationItem>(`/applications/${id}/status`, { method: "PATCH", body: JSON.stringify(payload) }),
  approveBatch: (application_ids: number[], confirm_explicit_approval: boolean) =>
    request<{ approved_ids: number[]; skipped: { id: number; reason: string }[] }>("/applications/approve-batch", {
      method: "POST",
      body: JSON.stringify({ application_ids, confirm_explicit_approval }),
    }),

  gmailStatus: () => request<GmailStatus>("/gmail/status"),
  gmailConnectUrl: (includeReplyTracking = false) =>
    request<{ authorization_url: string; scopes: string; purpose: string }>(`/gmail/connect?include_reply_tracking=${includeReplyTracking}`),
  gmailDisconnect: () => request<{ disconnected: boolean }>("/gmail/disconnect", { method: "POST" }),
  gmailSend: (application_id: number, confirm_send: boolean) =>
    request<{ status: string; gmail_message_id?: string; recipient?: string; attachment?: string }>("/gmail/send", {
      method: "POST",
      body: JSON.stringify({ application_id, confirm_send }),
    }),
  gmailSendBatch: (application_ids: number[], confirm_send: boolean) =>
    request<{ results: { application_id: number; ok: boolean; status?: string; error?: string; gmail_message_id?: string }[] }>("/gmail/send-batch", {
      method: "POST",
      body: JSON.stringify({ application_ids, confirm_send }),
    }),
  gmailLogs: () =>
    request<{ id: number; application_id: number; recipient_email: string; subject: string; attachment_filename: string | null; gmail_message_id: string | null; status: string; error_message: string | null; created_at: string }[]>("/gmail/logs"),

  deliveryFailures: () =>
    request<{ id: number; application_id: number; recipient_email: string; subject: string; status: string; error_message: string | null; created_at: string }[]>("/gmail/delivery-failures"),

  // Stage 2–4 Intelligence, CARE Ranking & Multi-Agent APIs
  companyDna: (q = "") => request<{ total: number; items: Record<string, unknown>[] }>(`/intelligence/companies?q=${encodeURIComponent(q)}`),
  rebuildCompanyDna: () => request<{ companies_rebuilt: number }>("/intelligence/companies/rebuild", { method: "POST" }),
  ghostJobs: () => request<{ total: number; items: Record<string, unknown>[] }>("/intelligence/ghost-jobs"),
  recomputeGhostJobs: () => request<{ evaluated: number; classifications: Record<string, number> }>("/intelligence/ghost-jobs/recompute", { method: "POST" }),
  scanHiddenOpportunities: (payload: { career_urls?: string[]; rss_feeds?: string[]; limit?: number } = {}) =>
    request<{ status: string; found: number; added: number; duplicates: number; notes: string[]; errors: string[] }>("/intelligence/hidden-opportunities/scan", { method: "POST", body: JSON.stringify(payload) }),
  skillGaps: (resumeId?: number, domain = "") => {
    const qs = new URLSearchParams();
    if (resumeId) qs.set("resume_id", String(resumeId));
    if (domain) qs.set("domain", domain);
    return request<Record<string, unknown>>(`/intelligence/skill-gaps?${qs.toString()}`);
  },
  careRankings: () => request<{ calibration_note: string; feedback_status: Record<string, unknown>; items: Record<string, unknown>[] }>("/intelligence/care/rankings"),
  recomputeCare: () => request<{ recomputed: number }>("/intelligence/care/recompute", { method: "POST" }),
  interviewPreps: (jobId?: number) => request<Record<string, unknown>[]>(jobId ? `/intelligence/interview-prep?job_id=${jobId}` : "/intelligence/interview-prep"),
  generateInterviewPrep: (jobId: number, resumeId: number) =>
    request<Record<string, unknown>>("/intelligence/interview-prep/generate", { method: "POST", body: JSON.stringify({ job_id: jobId, resume_id: resumeId }) }),
  smartInbox: () => request<{ total: number; items: Record<string, unknown>[] }>("/intelligence/smart-inbox"),
  syncSmartInbox: () => request<{ status: string; synced?: number; message?: string }>("/intelligence/smart-inbox/sync", { method: "POST" }),
  runAgentPipeline: (jobId: number) => request<{ run_id: string; job_id: number; agents: Record<string, unknown>[] }>(`/intelligence/pipeline/${jobId}`, { method: "POST", body: JSON.stringify({ perform_dns: true, check_website: true, generate_draft: false }) }),
  agentTraces: () => request<Record<string, unknown>[]>("/intelligence/agent-traces"),

  // Copilot, Opportunity Passport, Proof of Fit, Readiness, Compare, What-If, Assistant & Profile
  nlSearch: (query: string) => request<{ original_query: string; parsed_filters: Record<string, unknown>; notes: string[] }>("/copilot/nl-search", { method: "POST", body: JSON.stringify({ query }) }),
  careerBrief: () => request<{ metrics: Record<string, number>; last_updated_at?: string | null; summary_lines: string[]; next_action: { label: string; to: string }; funnel: { stage: string; count: number }[]; recent_applications?: { id: number; job_id: number; job_title: string; company: string; status: string; is_dry_run: boolean; updated_at: string }[]; upcoming_deadlines: { id: number; title: string; company: string; expires_at: string | null }[]; active_resume?: { id: number; title: string; original_filename: string; category: string; skills: string[]; updated_at: string | null } | null; best_opportunities: { id: number; title: string; company: string; location: string; work_mode: string; job_type?: string; salary_text: string | null; posted_at: string | null; discovered_at: string; match_score?: number | null; matching_skills?: string[]; missing_skills?: string[]; classification?: string; trust_score?: number | null; care_score: number | null; care_tier: string | null; source_name: string }[]; generated_at: string }>("/copilot/brief"),
  opportunityPassport: (jobId: number) => request<Record<string, unknown>>(`/copilot/passport/${jobId}`),
  proofOfFit: (jobId: number, resumeId?: number) => request<Record<string, unknown>>(`/copilot/proof-of-fit/${jobId}${resumeId ? `?resume_id=${resumeId}` : ""}`),
  readiness: (jobId: number, params: { resume_id?: number; recipient_email?: string; subject?: string; body?: string } = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== "") qs.set(k, String(v)); });
    return request<{ outcome: string; checks: { key: string; label: string; state: string; detail: string; fix_to: string }[] }>(`/copilot/readiness/${jobId}?${qs.toString()}`);
  },
  compareJobs: (job_ids: number[], priorities: Record<string, number> = {}) =>
    request<{ items: Record<string, unknown>[]; best_match_id?: number; best_trust_id?: number; best_salary_id?: number; recommended?: { job_id: number; title: string; company: string; reason: string } }>("/copilot/compare", { method: "POST", body: JSON.stringify({ job_ids, priorities }) }),
  whatIf: (payload: { added_skills: string[]; allow_onsite_locations: string[]; include_unpaid: boolean; resume_id?: number }) =>
    request<Record<string, unknown>>("/copilot/what-if", { method: "POST", body: JSON.stringify(payload) }),
  emailQuality: (payload: { subject: string; body: string; company: string; job_title: string; has_attachment: boolean; recipient_email: string }) =>
    request<{ word_count: number; ready: boolean; issues: { severity: string; code: string; message: string }[] }>("/copilot/email-quality", { method: "POST", body: JSON.stringify(payload) }),
  assistantChat: (prompt: string) =>
    request<{ reply: string; references: { label: string; to: string }[] }>("/copilot/assistant", { method: "POST", body: JSON.stringify({ prompt }) }),
  getProfile: () => request<Record<string, unknown>>("/copilot/profile"),
  saveProfile: (profile: Record<string, unknown>) => request<Record<string, unknown>>("/copilot/profile", { method: "PUT", body: JSON.stringify({ profile }) }),
  listSavedSearches: () => request<{ id: string; name: string; filters: Record<string, unknown>; created_at: string }[]>("/copilot/saved-searches"),
  saveSearch: (name: string, filters: Record<string, unknown>) => request<{ id: string; name: string; filters: Record<string, unknown>; created_at: string }[]>("/copilot/saved-searches", { method: "POST", body: JSON.stringify({ name, filters }) }),
  deleteSavedSearch: (id: string) => request<{ id: string; name: string; filters: Record<string, unknown>; created_at: string }[]>(`/copilot/saved-searches/${id}`, { method: "DELETE" }),
  savedJobs: () => request<{ ids: number[] }>("/copilot/saved-jobs"),
  setSavedJob: (jobId: number, save: boolean) => request<{ ids: number[] }>(`/copilot/saved-jobs/${jobId}?save=${save}`, { method: "POST" }),
  hiddenJobs: () => request<{ ids: number[] }>("/copilot/hidden-jobs"),
  setHiddenJob: (jobId: number, hide: boolean) => request<{ ids: number[] }>(`/copilot/hidden-jobs/${jobId}?hide=${hide}`, { method: "POST" }),

  analytics: () => request<Record<string, unknown>>("/analytics"),

  getSettings: () =>
    request<{
      preferences: Record<string, unknown>;
      environment_status: Record<string, unknown>;
      job_sources: { id: string; name: string; requires_key: boolean; configured: boolean; status: string }[];
      ml_status: Record<string, unknown>;
      scheduler: { enabled_in_env: boolean; running: boolean; interval_hours: number };
    }>("/settings"),
  updateSettings: (values: Record<string, unknown>) =>
    request<{ updated: Record<string, unknown> }>("/settings", { method: "PUT", body: JSON.stringify({ values }) }),
};
