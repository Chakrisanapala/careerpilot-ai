import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Mail, Save, ShieldAlert, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { EmailDraft, JobListItem, ResumeItem } from "../types";

export const EmailComposerPage: React.FC = () => {
  const [params] = useSearchParams();
  const initJobId = params.get("jobId") ? Number(params.get("jobId")) : 0;

  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<number>(initJobId);
  const [selectedResumeId, setSelectedResumeId] = useState<number>(0);
  const [recipient, setRecipient] = useState("");
  const [tone, setTone] = useState("professional");
  const [customNote, setCustomNote] = useState("");
  const [providerOverride, setProviderOverride] = useState("auto");

  const [draft, setDraft] = useState<EmailDraft | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    Promise.all([api.listJobs({ limit: 150 }), api.listResumes()])
      .then(([jRes, rRes]) => {
        setJobs(jRes.items);
        setResumes(rRes.items);
        const chosenJob = initJobId && jRes.items.some((x) => x.id === initJobId) ? initJobId : jRes.items[0]?.id || 0;
        setSelectedJobId(chosenJob);
        const jobObj = jRes.items.find((x) => x.id === chosenJob);
        if (jobObj?.best_email) setRecipient(jobObj.best_email);
        const defRes = rRes.items.find((x) => x.is_default) || rRes.items[0];
        if (defRes) setSelectedResumeId(defRes.id);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedJobId) return;
    const jobObj = jobs.find((x) => x.id === selectedJobId);
    if (jobObj?.best_email) setRecipient(jobObj.best_email);
    else setRecipient("");
    api.listDrafts(selectedJobId).then((drafts) => {
      const active = drafts.find((d) => d.is_active) || drafts[0] || null;
      setDraft(active);
      setSubject(active?.subject || "");
      setBody(active?.body || "");
    }).catch(() => {});
  }, [selectedJobId, jobs]);

  const handleGenerate = async () => {
    if (!selectedJobId || !selectedResumeId) return;
    setGenerating(true);
    setError("");
    setNotice("");
    try {
      const d = await api.generateDraft({
        job_id: selectedJobId,
        resume_id: selectedResumeId,
        recipient_email: recipient.trim() || undefined,
        custom_note: customNote.trim() || undefined,
        tone,
        provider_override: providerOverride,
      });
      setDraft(d);
      setSubject(d.subject);
      setBody(d.body);
      setNotice(`Draft v${d.version} generated using ${d.generator_provider} (${d.model_name}).`);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveAndQueue = async () => {
    if (!draft) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await api.updateDraft(draft.id, {
        recipient_email: recipient.trim() || undefined,
        subject,
        body,
      });
      setDraft(updated);
      // Ensure application record exists in draft_ready (never auto-approved or auto-sent!)
      const apps = await api.listApplications("all");
      const existing = apps.items.find((a) => a.job_id === selectedJobId && a.application_channel === "email");
      if (!existing) {
        await api.createApplication({
          job_id: selectedJobId,
          resume_id: selectedResumeId,
          recipient_email: recipient.trim() || undefined,
          application_channel: "email",
          status: "draft_ready",
        });
      }
      setNotice("Draft saved. Review recipient and attachment in Application Queue before approving.");
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingBlock rows={6} />;

  if (jobs.length === 0 || resumes.length === 0) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-semibold tracking-tight">Email Composer</h1>
        <EmptyState
          icon={<Mail className="w-6 h-6" />}
          title={jobs.length === 0 ? "No discovered jobs available" : "Upload a resume first"}
          description="Email personalization grounds strictly on your parsed resume and a real discovered job listing — never inventing qualifications."
          action={
            <Link to={jobs.length === 0 ? "/discover" : "/resumes"} className="btn-primary">
              {jobs.length === 0 ? "Discover Jobs" : "Upload Resume"}
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Email Composer</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Generate grounded, personalized application emails. Drafts are never sent automatically — explicit approval is required in the Application Queue.
        </p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-2.5 text-sm text-emerald-800 dark:text-emerald-200">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card p-5 space-y-4">
          <h2 className="text-sm font-semibold">Generation Inputs</h2>
          <div>
            <label className="label-text">Vacancy</label>
            <select className="input-field" value={selectedJobId} onChange={(e) => setSelectedJobId(Number(e.target.value))}>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>{j.title} — {j.company}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label-text">Resume Attachment</label>
            <select className="input-field" value={selectedResumeId} onChange={(e) => setSelectedResumeId(Number(e.target.value))}>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>{r.title} ({r.original_filename})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label-text">Recipient Email (published contact only)</label>
            <input className="input-field font-mono text-xs" type="email" value={recipient} onChange={(e) => setRecipient(e.target.value)} placeholder="No published email? Leave blank & apply via portal" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label-text">Tone</label>
              <select className="input-field" value={tone} onChange={(e) => setTone(e.target.value)}>
                <option value="professional">Professional</option>
                <option value="concise">Concise</option>
                <option value="enthusiastic">Enthusiastic</option>
              </select>
            </div>
            <div>
              <label className="label-text">Generator</label>
              <select className="input-field" value={providerOverride} onChange={(e) => setProviderOverride(e.target.value)}>
                <option value="auto">Auto (LLM / Fallback)</option>
                <option value="gemini">Gemini API</option>
                <option value="openai_compatible">OpenAI-Compatible</option>
                <option value="template">Local Template</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">Optional Personal Note (truthful only)</label>
            <textarea className="input-field min-h-[80px]" value={customNote} onChange={(e) => setCustomNote(e.target.value)} placeholder="e.g. Available to join immediately from July." />
          </div>
          <button onClick={handleGenerate} disabled={generating} className="btn-primary w-full">
            <Sparkles className="w-4 h-4" />
            {generating ? "Generating..." : draft ? "Regenerate Draft" : "Generate Draft"}
          </button>
        </div>

        <div className="card p-5 lg:col-span-2 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">Preview & Edit</h2>
            {draft && (
              <span className="text-xs font-mono text-slate-500">
                v{draft.version} · {draft.generator_provider} {draft.user_edited ? "· edited" : ""}
              </span>
            )}
          </div>

          {draft?.prompt_injection_flagged && (
            <div className="rounded-lg border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 p-3 text-xs text-amber-900 dark:text-amber-200 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              Untrusted job posting contained instruction-override markers; isolated safely inside delimiter fences during generation.
            </div>
          )}

          <div>
            <label className="label-text">Subject</label>
            <input className="input-field" value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Generate or write a subject line..." />
          </div>
          <div>
            <label className="label-text">Email Body</label>
            <textarea className="input-field min-h-[340px] font-sans leading-relaxed" value={body} onChange={(e) => setBody(e.target.value)} placeholder="Click 'Generate Draft' on the left to produce a grounded email..." />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100 dark:border-slate-800">
            <span className="text-xs text-slate-500">
              Saving keeps status at <strong className="font-medium">Draft Ready</strong> — never sends automatically.
            </span>
            <div className="flex gap-2">
              <Link to="/queue" className="btn-secondary text-xs">Open Queue</Link>
              <button onClick={handleSaveAndQueue} disabled={!draft || saving} className="btn-primary">
                <Save className="w-4 h-4" />
                {saving ? "Saving..." : "Save Draft & Queue"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
