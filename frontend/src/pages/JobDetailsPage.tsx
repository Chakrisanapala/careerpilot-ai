import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, BookmarkPlus, BrainCircuit, CheckCircle2, ExternalLink, Ghost, Globe, Mail, RefreshCw, ShieldAlert, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge, TrustBadge } from "../components/Badges";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { JobDetail } from "../types";

export const JobDetailsPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [prep, setPrep] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const detail = await api.getJob(Number(id));
      setJob(detail);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [id]);

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await fn();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  if (loading) return <LoadingBlock rows={8} />;
  if (!job) return <ErrorBanner message={error || "Job not found."} />;

  const fa = job.fraud_assessment;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/discover" className="inline-flex items-center gap-1.5 text-sm text-[#68716E] hover:text-[#B84468]">
          <ArrowLeft className="w-4 h-4" /> Back to Jobs
        </Link>
        <div className="flex flex-wrap gap-2">
          <button
            className="btn-secondary text-xs"
            disabled={!!busy}
            onClick={() =>
              runAction("verify", async () => {
                await api.verifyJob(job.id);
                setNotice("Re-verified contacts, website, and fraud signals.");
                await load();
              })
            }
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busy === "verify" ? "animate-spin" : ""}`} />
            Re-verify
          </button>
          <button
            className="btn-secondary text-xs"
            disabled={!!busy}
            onClick={() =>
              runAction("avail", async () => {
                const res = await api.checkJobAvailability(job.id);
                setNotice(`Availability checked: ${res.availability_status} (HTTP ${res.http_status ?? "n/a"})`);
                await load();
              })
            }
          >
            <Globe className="w-3.5 h-3.5" /> Check Availability
          </button>
          <button
            className="btn-secondary text-xs"
            disabled={!!busy}
            onClick={() =>
              runAction("match", async () => {
                const res = await api.matchJobResumes(job.id);
                if (res.matches.length === 0) {
                  setNotice("Upload at least one resume first to calculate match scores.");
                } else {
                  setNotice(`Scored ${res.matches.length} resume(s) against this vacancy.`);
                }
                await load();
              })
            }
          >
            <Sparkles className="w-3.5 h-3.5" /> Match Resumes
          </button>
          <button
            className="btn-secondary text-xs"
            disabled={!!busy}
            onClick={() =>
              runAction("agents", async () => {
                const res = await api.runAgentPipeline(job.id);
                setNotice(`Executed ${res.agents.length} traceable agents (run ${res.run_id}).`);
                await load();
              })
            }
          >
            <BrainCircuit className="w-3.5 h-3.5" /> Run Agent Pipeline
          </button>
          <button
            className="btn-secondary text-xs"
            disabled={!!busy}
            onClick={() =>
              runAction("prep", async () => {
                const resumes = await api.listResumes();
                if (resumes.items.length === 0) {
                  setError("Upload a resume first to generate grounded interview prep.");
                  return;
                }
                const targetRes = job.matches.find((m) => m.is_recommended)?.resume_id || resumes.items[0].id;
                const p = await api.generateInterviewPrep(job.id, targetRes);
                setPrep(p);
                setNotice(`Interview prep generated (${String(p.generator_provider)}).`);
              })
            }
          >
            <Sparkles className="w-3.5 h-3.5" /> Interview Prep
          </button>
          <button
            className="btn-primary text-xs"
            disabled={!!busy}
            onClick={() =>
              runAction("shortlist", async () => {
                const bestMatch = job.matches.find((m) => m.is_recommended) || job.matches[0];
                const channel = job.best_email ? "email" : "portal";
                await api.createApplication({
                  job_id: job.id,
                  resume_id: bestMatch?.resume_id,
                  recipient_email: job.best_email || undefined,
                  application_channel: channel,
                  status: "shortlisted",
                });
                setNotice("Added to Application Tracker.");
                await load();
              })
            }
          >
            <BookmarkPlus className="w-3.5 h-3.5" /> Shortlist
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-2.5 text-sm text-emerald-800 dark:text-emerald-200">
          {notice}
        </div>
      )}

      {job.prompt_injection_flagged && (
        <div className="rounded-lg border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/40 p-3 text-xs text-amber-900 dark:text-amber-200 flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0" />
          External description contained suspicious prompt-override markers. Content is sanitized and fenced as untrusted data before any LLM prompt.
        </div>
      )}

      {/* Header Card */}
      <div className="card p-6">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold">{job.title}</h1>
            <p className="text-sm text-[#52605B] dark:text-[#C8BEC2] mt-1">
              {job.company} · {job.location} ({job.location_scope.replace(/_/g, " ")})
            </p>
            <div className="flex flex-wrap gap-2 mt-3 text-xs">
              <span className="rounded-md bg-slate-100 dark:bg-slate-800 px-2.5 py-1 capitalize">{job.job_type.replace(/_/g, " ")}</span>
              <span className="rounded-md bg-slate-100 dark:bg-slate-800 px-2.5 py-1 capitalize">{job.work_mode}</span>
              <span className="rounded-md bg-slate-100 dark:bg-slate-800 px-2.5 py-1">{job.domain}</span>
              {job.salary_text && <span className="rounded-md bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 px-2.5 py-1">{job.salary_text}</span>}
              <span className="rounded-md bg-slate-100 dark:bg-slate-800 px-2.5 py-1 font-mono">Source: {job.source_name}</span>
            </div>
          </div>
          <div className="flex flex-col items-start md:items-end gap-2">
            <TrustBadge classification={fa?.classification} score={fa?.trust_score} />
            <div className="text-xs text-[#68716E]">
              Availability: <span className="font-medium capitalize">{job.availability_status.replace(/_/g, " ")}</span>
            </div>
            <div className="flex gap-2 mt-1">
              <a href={job.apply_url || job.source_url} target="_blank" rel="noreferrer" className="btn-secondary text-xs py-1.5 px-3">
                Official URL <ExternalLink className="w-3.5 h-3.5" />
              </a>
              <button onClick={() => navigate(`/composer?jobId=${job.id}`)} className="btn-primary text-xs py-1.5 px-3">
                <Mail className="w-3.5 h-3.5" /> Compose Email
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Description */}
        <div className="lg:col-span-2 space-y-6">
          <div className="card p-5">
            <h2 className="text-sm font-semibold mb-3">Explainable Fraud & Trust Assessment</h2>
            {fa ? (
              <div className="space-y-4">
                <p className="text-sm text-slate-700 dark:text-[#C8BEC2]">{fa.summary}</p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
                    <p className="text-[#68716E]">Rule Score</p>
                    <p className="font-mono font-semibold text-base mt-0.5">{fa.rule_score}/100</p>
                  </div>
                  <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
                    <p className="text-[#68716E]">ML Fraud Prob</p>
                    <p className="font-mono font-semibold text-base mt-0.5">
                      {fa.ml_fraud_probability !== null ? `${(fa.ml_fraud_probability * 100).toFixed(1)}%` : "Not trained"}
                    </p>
                  </div>
                  <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
                    <p className="text-[#68716E]">Website</p>
                    <p className="font-medium mt-1 capitalize">{fa.website_status.replace(/_/g, " ")}</p>
                  </div>
                  <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
                    <p className="text-[#68716E]">Cross-Source</p>
                    <p className="font-mono font-semibold text-base mt-0.5">{fa.cross_source_count}</p>
                  </div>
                </div>
                <div className="space-y-2">
                  {fa.evidence.map((ev, i) => (
                    <div
                      key={i}
                      className={`rounded-lg border px-3 py-2 text-xs ${
                        ev.severity === "critical" || ev.severity === "high"
                          ? "border-rose-200 bg-rose-50/70 text-rose-900 dark:border-rose-900 dark:bg-rose-950/30 dark:text-rose-200"
                          : ev.severity === "positive"
                          ? "border-emerald-200 bg-emerald-50/70 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200"
                          : "border-[#EDE4E7] bg-[#FFF5F7] text-slate-700 dark:border-slate-700 dark:bg-[#2B1E23] dark:text-[#C8BEC2]"
                      }`}
                    >
                      <span className="font-mono font-semibold uppercase mr-2">[{ev.severity}]</span>
                      {ev.detail}
                    </div>
                  ))}
                  {fa.evidence.length === 0 && (
                    <p className="text-xs text-[#68716E]">No positive or negative triggers found yet; insufficient evidence.</p>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-sm text-[#68716E]">Not evaluated yet.</p>
            )}
          </div>

          {job.care_breakdown?.components && (
            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">CARE Evaluation Breakdown</h2>
                <span className="font-mono font-bold text-[#B84468] dark:text-[#E28AA5]">
                  {job.care_score !== undefined && job.care_score !== null ? `${job.care_score.toFixed(1)}/100` : "—"}
                </span>
              </div>
              {job.care_breakdown.override_triggered && (
                <p className="text-xs rounded-lg bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-900 p-2 text-rose-800 dark:text-rose-200">
                  <strong>Safety Override:</strong> {job.care_breakdown.override_reason}
                </p>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                {Object.entries(job.care_breakdown.components).map(([key, val]) => (
                  <div key={key} className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-2.5">
                    <div className="flex items-center justify-between font-medium">
                      <span className="capitalize">{key.replace(/_/g, " ")} ({Math.round(val.weight * 100)}%)</span>
                      <span className="font-mono">{val.score}</span>
                    </div>
                    <p className="text-[11px] text-[#68716E] mt-0.5">{val.note}</p>
                  </div>
                ))}
              </div>
              <p className="text-[11px] text-slate-400">{job.care_breakdown.calibration_note}</p>
            </div>
          )}

          {prep && (
            <div className="card p-5 space-y-3 text-xs">
              <h2 className="text-sm font-semibold">Interview Intelligence ({String(prep.generator_provider)})</h2>
              <p className="text-[#52605B] dark:text-[#C8BEC2]">{String(prep.role_summary)}</p>
              {([
                ["Technical Questions", prep.technical_questions],
                ["Project Deep Dives", prep.project_deep_dives],
                ["Behavioral Prompts", prep.behavioral_questions],
                ["Skill Gap Focus", prep.skill_gap_focus],
              ] as [string, string[]][]).map(([lbl, qs]) => (
                <div key={lbl}>
                  <p className="font-semibold text-slate-700 dark:text-slate-200 mb-1">{lbl}</p>
                  <ul className="list-disc pl-5 space-y-1 text-[#52605B] dark:text-[#C8BEC2]">
                    {(qs || []).map((q, i) => <li key={i}>{q}</li>)}
                  </ul>
                </div>
              ))}
            </div>
          )}

          <div className="card p-5">
            <h2 className="text-sm font-semibold mb-3">Job Description (Untrusted External Text)</h2>
            <div className="whitespace-pre-wrap text-sm text-slate-700 dark:text-[#C8BEC2] leading-relaxed max-h-[500px] overflow-y-auto">
              {job.description_text || "No description provided by source."}
            </div>
            {job.skills.length > 0 && (
              <div className="mt-4 pt-4 border-t border-[#F0E8EB] dark:border-[#322A2E]">
                <p className="text-xs font-medium text-[#68716E] mb-2">Detected Skills</p>
                <div className="flex flex-wrap gap-1.5">
                  {job.skills.map((sk) => (
                    <span key={sk} className="rounded-full bg-[#FBECEF] dark:bg-[#3A252D] text-[#963353] dark:text-[#F5E1E6] px-2.5 py-0.5 text-xs">
                      {sk}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right Sidebar: Contacts & Resume Matches */}
        <div className="space-y-6">
          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold">Published Recruitment Contacts</h2>
            {job.contacts.length === 0 ? (
              <div className="text-xs text-[#68716E] space-y-2">
                <p>No publicly published recruitment email found for this vacancy. CareerPilot AI never guesses or fabricates HR emails.</p>
                <a href={job.apply_url || job.source_url} target="_blank" rel="noreferrer" className="btn-secondary w-full text-xs">
                  Apply via Official URL <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </div>
            ) : (
              job.contacts.map((c) => (
                <div key={c.id} className="rounded-lg border border-[#EDE4E7] dark:border-[#322A2E] p-3 text-xs space-y-1.5">
                  <p className="font-mono font-semibold break-all">{c.email}</p>
                  <p className="text-[#68716E]">Status: <span className="font-medium capitalize">{c.verification?.verification_status.replace(/_/g, " ") || "unverified"}</span></p>
                  {c.verification && (
                    <>
                      <p className="text-[#68716E]">
                        Syntax: {c.verification.syntax_valid ? "Valid" : "Invalid"} · MX: {c.verification.mx_valid === true ? "Valid" : c.verification.mx_valid === false ? "Missing" : "Unknown"}
                      </p>
                      <p className="text-[11px] text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/30 rounded p-2">
                        {c.verification.mailbox_caveat}
                      </p>
                    </>
                  )}
                  <p className="text-[11px] text-slate-400 line-clamp-2">{c.published_evidence}</p>
                </div>
              ))
            )}
          </div>

          {job.company_dna && (
            <div className="card p-5 space-y-1.5 text-xs">
              <h2 className="text-sm font-semibold">Recruitment DNA</h2>
              <p><span className="text-[#68716E]">Domain:</span> <span className="font-mono">{job.company_dna.official_domain || "Not observed"}</span></p>
              <p><span className="text-[#68716E]">Observed Jobs:</span> {job.company_dna.jobs_observed} · <span className="text-[#68716E]">Verified Emails:</span> {job.company_dna.verified_email_count}</p>
              <p><span className="text-[#68716E]">High Risk Count:</span> {job.company_dna.high_risk_count} · <span className="text-[#68716E]">Bounces:</span> {job.company_dna.delivery_failure_count}</p>
              <p><span className="text-[#68716E]">Sources:</span> {job.company_dna.known_sources.join(", ")}</p>
            </div>
          )}

          <div className="card p-5 space-y-2 text-xs">
            <h2 className="text-sm font-semibold flex items-center gap-1.5">
              <Ghost className="w-4 h-4 text-[#68716E]" /> Ghost Job Risk
            </h2>
            <p>
              Status: <strong className="capitalize">{(job.ghost_classification || "insufficient_evidence").replace(/_/g, " ")}</strong> · Score: <span className="font-mono">{job.ghost_score ?? "—"}</span> · Reposts: <span className="font-mono">{job.repost_count ?? 0}</span>
            </p>
            {(job.ghost_evidence || []).map((ge, i) => (
              <p key={i} className="text-[#68716E]">• {ge.detail}</p>
            ))}
          </div>

          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold">Resume Match Breakdown</h2>
            {job.matches.length === 0 ? (
              <p className="text-xs text-[#68716E]">Click "Match Resumes" above to rank your uploaded PDF/DOCX resumes against this job.</p>
            ) : (
              job.matches.map((m) => (
                <div key={m.id} className={`rounded-lg border p-3 text-xs space-y-2 ${m.is_recommended ? "border-emerald-300 dark:border-emerald-800 bg-emerald-50/40 dark:bg-emerald-950/20" : "border-[#EDE4E7] dark:border-[#322A2E]"}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold flex items-center gap-1">
                      {m.is_recommended && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />}
                      {m.resume_title}
                    </span>
                    <span className="font-mono font-bold">{m.overall_score}/100</span>
                  </div>
                  <p className="text-[11px] text-[#68716E]">Engine: <span className="font-mono">{m.scoring_engine}</span></p>
                  <p className="text-[#52605B] dark:text-[#C8BEC2]">{m.explanation}</p>
                  {m.matching_skills.length > 0 && (
                    <p><span className="font-medium text-emerald-700 dark:text-emerald-300">Matching:</span> {m.matching_skills.join(", ")}</p>
                  )}
                  {m.missing_skills.length > 0 && (
                    <p><span className="font-medium text-amber-700 dark:text-amber-300">Missing:</span> {m.missing_skills.slice(0, 8).join(", ")}</p>
                  )}
                  {m.eligibility_concerns.map((ec, idx) => (
                    <p key={idx} className="text-rose-700 dark:text-rose-300">• {ec}</p>
                  ))}
                </div>
              ))
            )}
          </div>

          {job.applications.length > 0 && (
            <div className="card p-5 space-y-2">
              <h2 className="text-sm font-semibold">Tracked Applications</h2>
              {job.applications.map((a) => (
                <div key={a.id} className="flex items-center justify-between text-xs">
                  <StatusBadge status={a.status} />
                  <span className="text-[#68716E]">{new Date(a.updated_at).toLocaleDateString()}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
