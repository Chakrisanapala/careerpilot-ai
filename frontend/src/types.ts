export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  database: string;
  encryption_key_persistent: boolean;
  gmail_dry_run: boolean;
  scheduler_enabled: boolean;
  integrations: {
    job_sources: Record<string, { display_name: string; requires_key: boolean; configured: boolean; status: string }>;
    llm: { active_provider: string; gemini_configured: boolean; openai_compat_configured: boolean };
    gmail: { oauth_configured: boolean; dry_run: boolean };
    embeddings: { enabled: boolean; installed: boolean; model_name: string; active_engine: string; install_hint: string | null };
    transformer: { enabled: boolean; installed: boolean; model_name: string; loaded: boolean };
    emscad_ml: { dataset_present: boolean; model_trained: boolean };
    scheduler: { enabled_in_env: boolean; running: boolean; interval_hours: number };
  };
  timestamp: string;
}

export interface FraudEvidenceItem {
  rule: string;
  severity: "critical" | "high" | "medium" | "low" | "positive";
  penalty?: number;
  bonus?: number;
  detail: string;
}

export interface FraudAssessment {
  id: number;
  job_id: number;
  trust_score: number;
  classification: "high_confidence" | "needs_manual_verification" | "suspicious" | "high_risk" | "unverified";
  insufficient_evidence: boolean;
  rule_score: number;
  ml_fraud_probability: number | null;
  ml_model_name: string | null;
  transformer_score: number | null;
  transformer_model_name: string | null;
  website_status: string;
  domain_match_score: number | null;
  cross_source_count: number;
  evidence: FraudEvidenceItem[];
  signals: Record<string, unknown>;
  summary: string;
  evaluated_at: string;
}

export interface EmailVerification {
  id: number;
  syntax_valid: boolean;
  dns_resolves: boolean | null;
  mx_valid: boolean | null;
  mx_records: string[];
  is_disposable: boolean;
  is_free_email: boolean;
  company_domain_match: boolean | null;
  company_domain_score: number | null;
  duplicate_across_companies_count: number;
  verification_status: "verified_domain" | "risky" | "invalid" | "unverified";
  mailbox_caveat: string;
  notes: string[];
  checked_at: string;
}

export interface RecruitmentContact {
  id: number;
  job_id: number;
  email: string;
  domain: string;
  source_type: string;
  source_url: string | null;
  published_evidence: string;
  is_generic_role_inbox: boolean;
  bounce_count: number;
  last_delivery_status: string | null;
  discovered_at: string;
  verification: EmailVerification | null;
}

export interface JobListItem {
  id: number;
  source_name: string;
  source_url: string;
  apply_url: string | null;
  company_website: string | null;
  title: string;
  company: string;
  domain: string;
  job_type: string;
  work_mode: string;
  location: string;
  location_scope: string;
  experience_level?: string;
  is_senior_role?: boolean;
  is_paid: boolean | null;
  salary_text: string | null;
  skills: string[];
  posted_at: string | null;
  discovered_at: string;
  is_active: boolean;
  availability_status: string;
  repost_count?: number;
  ghost_score?: number | null;
  ghost_classification?: string | null;
  care_score?: number | null;
  care_tier?: string | null;
  care_recommendation?: string | null;
  trust_score: number | null;
  classification: string | null;
  insufficient_evidence: boolean | null;
  verified_email_count: number;
  best_email: string | null;
  best_match_score: number | null;
  match_score?: number | null;
  matching_skills?: string[];
  missing_skills?: string[];
  eligibility_concerns?: string[];
  match_explanation?: string | null;
  is_relevant?: boolean;
  is_saved?: boolean;
  application_status: string | null;
  cross_source_count: number;
  prompt_injection_flagged: boolean;
}

export interface ResumeMatch {
  id: number;
  resume_id: number;
  resume_title: string;
  resume_category: string;
  overall_score: number;
  semantic_score: number;
  skills_score: number;
  education_score: number;
  eligibility_score: number;
  scoring_engine: string;
  matching_skills: string[];
  missing_skills: string[];
  eligibility_concerns: string[];
  explanation: string;
  is_recommended: boolean;
}

export interface JobDetail extends JobListItem {
  description_text: string;
  education_req: string | null;
  experience_req: string | null;
  last_checked_at: string | null;
  availability_http_status: number | null;
  ghost_evidence?: { signal: string; weight: number; detail: string }[];
  care_breakdown?: {
    weights?: Record<string, number>;
    components?: Record<string, { score: number; weight: number; note: string }>;
    missing_evidence?: string[];
    override_triggered?: boolean;
    override_reason?: string | null;
    calibration_note?: string;
  };
  company_dna?: {
    display_name: string;
    official_domain: string | null;
    official_website: string | null;
    website_status: string;
    domain_trust_score: number | null;
    jobs_observed: number;
    high_risk_count: number;
    verified_email_count: number;
    delivery_failure_count: number;
    known_emails: string[];
    known_sources: string[];
  } | null;
  sources: { id: number; source_name: string; source_url: string; discovered_at: string }[];
  fraud_assessment: FraudAssessment | null;
  contacts: RecruitmentContact[];
  matches: ResumeMatch[];
  applications: { id: number; status: string; recipient_email: string | null; application_channel: string; gmail_message_id: string | null; updated_at: string }[];
}

export interface ResumeItem {
  id: number;
  title: string;
  category: string;
  original_filename: string;
  file_extension: string;
  file_size_bytes: number;
  version?: number;
  candidate_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url?: string | null;
  university?: string | null;
  graduation_year?: string | null;
  cgpa?: string | null;
  education: string[];
  skills: string[];
  soft_skills?: string[];
  experience: string[];
  internships?: string[];
  projects: string[];
  certifications: string[];
  achievements: string[];
  research_papers?: string[];
  languages?: string[];
  is_default: boolean;
  is_active_selected?: boolean;
  created_at: string;
  updated_at?: string | null;
}

export interface EmailDraft {
  id: number;
  application_id: number | null;
  job_id: number;
  job_title: string | null;
  resume_id: number | null;
  recipient_email: string | null;
  subject: string;
  body: string;
  generator_provider: string;
  model_name: string | null;
  prompt_injection_flagged: boolean;
  user_edited: boolean;
  version: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ApplicationEventItem {
  id: number;
  from_status: string | null;
  to_status: string;
  actor: string;
  reason: string;
  evidence: Record<string, unknown>;
  created_at: string;
}

export interface ApplicationItem {
  id: number;
  job_id: number;
  job_title: string;
  company: string;
  location: string;
  source_name: string;
  source_url: string;
  apply_url: string | null;
  resume_id: number | null;
  resume_filename: string | null;
  resume_title: string | null;
  recipient_email: string | null;
  application_channel: "email" | "portal";
  status: string;
  is_dry_run?: boolean;
  approved_at: string | null;
  approved_by: string | null;
  sent_at: string | null;
  gmail_message_id: string | null;
  gmail_thread_id: string | null;
  last_evidence_note: string | null;
  last_error: string | null;
  notes: string | null;
  has_draft: boolean;
  draft_subject: string | null;
  draft_id: number | null;
  created_at: string;
  updated_at: string;
  events: ApplicationEventItem[];
}

export interface GmailStatus {
  oauth_configured: boolean;
  redirect_uri: string;
  dry_run: boolean;
  daily_send_limit: number;
  min_seconds_between_sends: number;
  connected: boolean;
  account: {
    id: number;
    email: string;
    scopes: string[];
    reply_tracking_enabled: boolean;
    connected_at: string;
    last_sync_at: string | null;
    daily_sent_count: number;
    daily_remaining: number;
  } | null;
  setup_note: string | null;
}
