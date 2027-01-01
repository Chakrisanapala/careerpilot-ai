import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Copy, FileText, Mail, RotateCcw, Save, Send, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { EmailDraft, GmailStatus, JobListItem, ResumeItem } from "../types";

const STYLES = [
  ["professional", "Professional"],
  ["concise", "Concise"],
  ["formal", "Formal"],
  ["friendly_professional", "Friendly professional"],
  ["research_oriented", "Research-oriented"],
  ["startup_oriented", "Startup-oriented"],
];

export const ApplicationStudioPage: React.FC = () => {
  const [params] = useSearchParams();
  const initJobId = params.get("jobId") ? Number(params.get("jobId")) : 0;

  const [tab, setTab] = useState<"studio" | "failures">("studio");
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [failures, setFailures] = useState<Awaited<ReturnType<typeof api.deliveryFailures>>>([]);

  const [selectedJobId, setSelectedJobId] = useState<number>(initJobId);
  const [selectedResumeId, setSelectedResumeId] = useState<number>(0);
  const [style, setStyle] = useState("professional");
  const [recipient, setRecipient] = useState("");
  const [draft, setDraft] = useState<EmailDraft | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [history, setHistory] = useState<{ subject: string; body: string }[]>([]);

  const [quality, setQuality] = useState<Awaited<ReturnType<typeof api.emailQuality>> | null>(null);
  const [readiness, setReadiness] = useState<Awaited<ReturnType<typeof api.readiness>> | null>(null);
  const [confirmApprove, setConfirmApprove] = useState(false);
  const [confirmSend, setConfirmSend] = useState(false);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadBase = async () => {
    setLoading(true);
    try {
      const [jRes, rRes, gm, fl] = await Promise.all([
        api.listJobs({ limit: 80 }),
        api.listResumes(),
        api.gmailStatus(),
        api.deliveryFailures(),
      ]);
      setJobs(jRes.items);
      setResumes(rRes.items);
      setGmail(gm);
      setFailures(fl);
      const chosen = initJobId && jRes.items.some((j) => j.id === initJobId) ? initJobId : jRes.items[0]?.id || 0;
      setSelectedJobId(chosen);
      const def = rRes.items.find((r) => r.is_default) || rRes.items[0];
      if (def) setSelectedResumeId(def.id);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadBase(); }, []);

  const currentJob = jobs.find((j) => j.id === selectedJobId) || null;
  const currentResume = resumes.find((r) => r.id === selectedResumeId) || null;

  useEffect(() => {
    if (!selectedJobId) return;
    const j = jobs.find((x) => x.id === selectedJobId);
    setRecipient(j?.best_email || "");
    api.listDrafts(selectedJobId).then((ds) => {
      const act = ds.find((d) => d.is_active) || ds[0] || null;
      setDraft(act);
      setSubject(act?.subject || "");
      setBody(act?.body || "");
      if (act?.recipient_email) setRecipient(act.recipient_email);
    }).catch(() => {});
  }, [selectedJobId, jobs]);

  useEffect(() => {
    if (!currentJob) return;
    api.readiness(currentJob.id, {
      resume_id: selectedResumeId || undefined,
      recipient_email: recipient,
      subject,
      body,
    }).then(setReadiness).catch(() => {});
    if (subject || body) {
      api.emailQuality({
        subject,
        body,
        company: currentJob.company,
        job_title: currentJob.title,
        has_attachment: !!currentResume,
        recipient_email: recipient,
      }).then(setQuality).catch(() => {});
    }
  }, [selectedJobId, selectedResumeId, recipient, subject, body]);

  const handleGenerate = async () => {
    if (!selectedJobId || !selectedResumeId) return;
    setBusy("gen");
    setError("");
    try {
      if (subject || body) setHistory((h) => [{ subject, body }, ...h.slice(0, 8)]);
      const d = await api.generateDraft({
        job_id: selectedJobId,
        resume_id: selectedResumeId,
        recipient_email: recipient.trim() || undefined,
        tone: style,
      });
      setDraft(d);
      setSubject(d.subject);
      setBody(d.body);
      setNotice(`Generated v${d.version} via ${d.generator_provider}.`);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  const handleSave = async () => {
    if (!draft) return;
    setBusy("save");
    setError("");
    try {
      const updated = await api.updateDraft(draft.id, { recipient_email: recipient.trim() || undefined, subject, body });
      setDraft(updated);
      setNotice("Draft saved cleanly. Review Readiness before approving.");
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  const handleUndo = () => {
    if (history.length === 0) return;
    const [last, ...rest] = history;
    setSubject(last.subject);
    setBody(last.body);
    setHistory(rest);
  };

  const ensureAppRecord = async () => {
    const apps = await api.listApplications("all");
    const existing = apps.items.find((a) => a.job_id === selectedJobId && a.application_channel === "email");
    if (existing) return existing;
    return api.createApplication({
      job_id: selectedJobId,
      resume_id: selectedResumeId || undefined,
      recipient_email: recipient.trim() || undefined,
      application_channel: "email",
      status: "draft_ready",
    });
  };

  const handleApproveAndSend = async (doSend: boolean) => {
    if (!currentJob || !draft || !confirmApprove) return;
    setBusy(doSend ? "send" : "approve");
    setError("");
    try {
      const appRec = await ensureAppRecord();
      await api.approveBatch([appRec.id], true);
      if (doSend && confirmSend) {
        const res = await api.gmailSend(appRec.id, true);
        setNotice(`Send outcome: ${res.status} (ID: ${res.gmail_message_id || "n/a"}).`);
        setFailures(await api.deliveryFailures());
      } else {
        setNotice("Application explicitly approved and ready in your queue.");
      }
      setConfirmApprove(false);
      setConfirmSend(false);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  if (loading) return <LoadingBlock rows={6} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-[20px] font-semibold tracking-tight">Gmail Application Studio</h1>
          <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
            Three-panel workspace: Queue · Personalized Composer · Readiness & Attachment Preview.
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setTab("studio")} className={tab === "studio" ? "btn-primary text-xs py-1.5" : "btn-secondary text-xs py-1.5"}>Studio</button>
          <button onClick={() => setTab("failures")} className={tab === "failures" ? "btn-danger text-xs py-1.5" : "btn-secondary text-xs py-1.5"}>Delivery Failures ({failures.length})</button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-[12px] border border-[#079669]/25 bg-[#079669]/10 px-4 py-2 text-xs text-[#079669]">
          {notice}
        </div>
      )}

      {tab === "failures" ? (
        <div className="card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
              <tr>
                <th className="text-left px-4 py-2.5">Recipient</th>
                <th className="text-left px-4 py-2.5">Subject</th>
                <th className="text-left px-4 py-2.5">Status</th>
                <th className="text-left px-4 py-2.5">Error</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EDE4E7] dark:divide-[#322A2E]">
              {failures.length === 0 ? (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-[#68716E]">No delivery failures recorded.</td></tr>
              ) : failures.map((f) => (
                <tr key={f.id}>
                  <td className="px-4 py-2.5 font-mono">{f.recipient_email}</td>
                  <td className="px-4 py-2.5">{f.subject}</td>
                  <td className="px-4 py-2.5 text-[#DC3545] font-medium capitalize">{f.status.replace(/_/g, " ")}</td>
                  <td className="px-4 py-2.5 text-[#68716E]">{f.error_message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : jobs.length === 0 || resumes.length === 0 ? (
        <EmptyState
          icon={<Mail className="w-6 h-6" />}
          title={jobs.length === 0 ? "Discover opportunities first" : "Upload a resume first"}
          description="Application Studio grounds every draft strictly in an actual discovered job and your uploaded PDF/DOCX resume."
          action={<Link to={jobs.length === 0 ? "/discover" : "/resumes"} className="btn-primary text-xs">{jobs.length === 0 ? "Discover Jobs" : "Upload Resume"}</Link>}
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          {/* LEFT PANEL: Queue */}
          <div className="xl:col-span-3 card p-3 space-y-2 max-h-[72vh] overflow-y-auto">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#68716E] px-1">Queue ({jobs.length})</p>
            {jobs.map((j) => (
              <button
                key={j.id}
                onClick={() => setSelectedJobId(j.id)}
                className={`w-full text-left rounded-[10px] border p-2.5 transition-colors ${selectedJobId === j.id ? "border-[#B84468] bg-[#F9E4EA]/60 dark:bg-[#2B1E23]" : "border-[#EDE4E7] dark:border-[#322A2E] hover:bg-[#FFF5F7] dark:hover:bg-[#2B1E23]/50"}`}
              >
                <p className="text-xs font-semibold line-clamp-1">{j.title}</p>
                <p className="text-[11px] text-[#68716E] truncate">{j.company}</p>
                <div className="mt-1.5 flex items-center justify-between">
                  <StatusBadge status={j.application_status || "discovered"} />
                  <span className="font-mono text-[10px] text-[#68716E]">CARE {j.care_score ?? "—"}</span>
                </div>
              </button>
            ))}
          </div>

          {/* CENTER PANEL: Composer */}
          <div className="xl:col-span-5 card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#EDE4E7] dark:border-[#322A2E]">
              <span className="text-xs font-medium text-[#68716E]">
                From: <strong className="text-[#17231F] dark:text-[#F8FAFC]">{gmail?.connected ? gmail.account?.email : gmail?.dry_run ? "Dry-run preview mode" : "Not connected"}</strong>
              </span>
              <div className="flex gap-1.5">
                <button type="button" onClick={handleUndo} disabled={history.length === 0} className="btn-ghost text-xs py-1 px-2"><RotateCcw className="w-3.5 h-3.5" /> Undo</button>
                <button type="button" onClick={handleGenerate} disabled={!!busy} className="btn-secondary text-xs py-1 px-2.5">
                  <Sparkles className="w-3.5 h-3.5" /> {draft ? "Regenerate" : "Generate"}
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label className="label-text">Recipient (published only)</label>
                <input className="input-field font-mono text-xs py-1.5" value={recipient} onChange={(e) => setRecipient(e.target.value)} placeholder="Use portal if no public email" />
              </div>
              <div>
                <label className="label-text">Writing style</label>
                <select className="input-field text-xs py-1.5" value={style} onChange={(e) => setStyle(e.target.value)}>
                  {STYLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </div>
            </div>

            <div>
              <label className="label-text">Subject</label>
              <input className="input-field text-sm" value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Application subject line..." />
            </div>

            <div>
              <label className="label-text">Body</label>
              <textarea className="input-field min-h-[280px] text-sm leading-relaxed" value={body} onChange={(e) => setBody(e.target.value)} placeholder="Click Generate to draft a grounded email..." />
            </div>

            {quality && quality.issues.length > 0 && (
              <div className="rounded-[10px] border border-[#EDE4E7] dark:border-[#322A2E] bg-[#FFF5F7] dark:bg-[#1A1619] p-3 text-xs space-y-1">
                <p className="font-semibold">Email Quality Checker ({quality.word_count} words)</p>
                {quality.issues.map((iss, i) => (
                  <p key={i} className={iss.severity === "error" ? "text-[#DC3545]" : iss.severity === "warning" ? "text-[#D97706]" : "text-[#68716E]"}>
                    • {iss.message}
                  </p>
                ))}
              </div>
            )}

            <div className="pt-2 border-t border-[#EDE4E7] dark:border-[#322A2E] space-y-2.5 text-xs">
              <div className="flex flex-wrap gap-4">
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={confirmApprove} onChange={(e) => setConfirmApprove(e.target.checked)} />
                  I verified recipient, body & attachment
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={confirmSend} onChange={(e) => setConfirmSend(e.target.checked)} />
                  Confirm send ({gmail?.dry_run ? "DRY RUN" : "Gmail API"})
                </label>
              </div>
              <div className="flex flex-wrap gap-2">
                <button onClick={handleSave} disabled={!draft || !!busy} className="btn-secondary text-xs py-1.5"><Save className="w-3.5 h-3.5" /> Save draft</button>
                <button
                  type="button"
                  onClick={() => { navigator.clipboard?.writeText(`Subject: ${subject}\n\n${body}`); setNotice("Email copied to clipboard."); }}
                  disabled={!subject && !body}
                  className="btn-secondary text-xs py-1.5"
                >
                  <Copy className="w-3.5 h-3.5" /> Copy
                </button>
                <button onClick={() => handleApproveAndSend(false)} disabled={!draft || !confirmApprove || !!busy} className="btn-secondary text-xs py-1.5"><ShieldCheck className="w-3.5 h-3.5" /> Approve</button>
                <button
                  onClick={() => handleApproveAndSend(true)}
                  disabled={!draft || !confirmApprove || !confirmSend || readiness?.outcome === "APPLICATION BLOCKED" || !!busy}
                  className="btn-primary text-xs py-1.5 ml-auto"
                >
                  <Send className="w-3.5 h-3.5" /> Send Application
                </button>
              </div>
            </div>
          </div>

          {/* RIGHT PANEL: Resume Preview & Application Readiness */}
          <div className="xl:col-span-4 space-y-4">
            <div className="card p-4 space-y-2.5 text-xs">
              <p className="font-semibold flex items-center gap-1.5"><FileText className="w-4 h-4 text-[#B84468]" /> Resume Attachment Preview</p>
              <select className="input-field text-xs py-1.5" value={selectedResumeId} onChange={(e) => setSelectedResumeId(Number(e.target.value))}>
                {resumes.map((r) => <option key={r.id} value={r.id}>{r.title} ({r.original_filename})</option>)}
              </select>
              {currentResume && (
                <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#1A1619] p-2.5 space-y-1">
                  <p className="font-medium">{currentResume.original_filename} · {Math.round(currentResume.file_size_bytes / 1024)} KB</p>
                  <p className="text-[#68716E]">{currentResume.skills.slice(0, 8).join(", ")}</p>
                  <a href={`/api/v1/resumes/${currentResume.id}/download`} className="text-[#B84468] dark:text-[#E28AA5] hover:underline font-medium inline-block pt-0.5">Preview / Download file →</a>
                </div>
              )}
            </div>

            {readiness && (
              <div className="card p-4 space-y-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <p className="font-semibold">Application Readiness</p>
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-semibold text-[10px] ${
                      readiness.outcome === "READY TO REVIEW"
                        ? "bg-[#079669]/10 text-[#079669]"
                        : readiness.outcome === "APPLICATION BLOCKED"
                        ? "bg-[#DC3545]/10 text-[#DC3545]"
                        : "bg-[#D97706]/10 text-[#D97706]"
                    }`}
                  >
                    {readiness.outcome}
                  </span>
                </div>
                <div className="space-y-1.5">
                  {readiness.checks.map((c) => (
                    <div key={c.key} className="flex items-start justify-between gap-2 py-1 border-b last:border-0 border-[#EDE4E7] dark:border-[#322A2E]">
                      <div className="flex items-start gap-2 min-w-0">
                        {c.state === "pass" ? <CheckCircle2 className="w-3.5 h-3.5 text-[#079669] shrink-0 mt-0.5" /> : c.state === "warn" ? <AlertCircle className="w-3.5 h-3.5 text-[#D97706] shrink-0 mt-0.5" /> : <XCircle className="w-3.5 h-3.5 text-[#DC3545] shrink-0 mt-0.5" />}
                        <div>
                          <p className="font-medium">{c.label}</p>
                          <p className="text-[#68716E] text-[11px]">{c.detail}</p>
                        </div>
                      </div>
                      {c.state !== "pass" && (
                        <Link to={c.fix_to} className="text-[#B84468] dark:text-[#E28AA5] hover:underline shrink-0">Fix</Link>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
