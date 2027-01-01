import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquareText, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { JobListItem, ResumeItem } from "../types";

export const InterviewPrepPage: React.FC = () => {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [preps, setPreps] = useState<Record<string, unknown>[]>([]);
  const [jobId, setJobId] = useState(0);
  const [resumeId, setResumeId] = useState(0);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const [j, r, p] = await Promise.all([api.listJobs({ limit: 60 }), api.listResumes(), api.interviewPreps()]);
      setJobs(j.items);
      setResumes(r.items);
      setPreps(p);
      if (j.items[0] && !jobId) setJobId(j.items[0].id);
      if (r.items[0] && !resumeId) setResumeId(r.items[0].id);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const generate = async () => {
    if (!jobId || !resumeId) return;
    setGenerating(true);
    setError("");
    try {
      await api.generateInterviewPrep(jobId, resumeId);
      setPreps(await api.interviewPreps());
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setGenerating(false);
    }
  };

  if (loading) return <LoadingBlock rows={5} />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="font-display text-[20px] font-semibold tracking-tight">Interview Preparation</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Role-specific technical, project deep-dive, behavioral, and skill-gap prep grounded strictly in actual JDs and your resume.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}

      {jobs.length === 0 || resumes.length === 0 ? (
        <EmptyState
          icon={<MessageSquareText className="w-6 h-6" />}
          title="Job & resume required"
          description="Discover at least one role and upload a PDF/DOCX resume to generate grounded interview questions."
          action={<Link to={jobs.length === 0 ? "/discover" : "/resumes"} className="btn-primary text-xs">{jobs.length === 0 ? "Discover Jobs" : "Upload Resume"}</Link>}
        />
      ) : (
        <div className="card p-4 grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label className="label-text">Target job</label>
            <select className="input-field text-xs" value={jobId} onChange={(e) => setJobId(Number(e.target.value))}>
              {jobs.map((j) => <option key={j.id} value={j.id}>{j.title} — {j.company}</option>)}
            </select>
          </div>
          <div>
            <label className="label-text">Your resume</label>
            <select className="input-field text-xs" value={resumeId} onChange={(e) => setResumeId(Number(e.target.value))}>
              {resumes.map((r) => <option key={r.id} value={r.id}>{r.title}</option>)}
            </select>
          </div>
          <button onClick={generate} disabled={generating} className="btn-primary text-xs py-2">
            <Sparkles className="w-3.5 h-3.5" /> {generating ? "Generating..." : "Generate Prep Guide"}
          </button>
        </div>
      )}

      {preps.length > 0 && (
        <div className="space-y-4">
          {preps.map((p) => (
            <div key={String(p.id)} className="card p-5 space-y-3 text-xs">
              <div className="flex flex-wrap justify-between gap-2">
                <p className="font-display font-semibold text-sm">{String(p.role_summary)}</p>
                <span className="font-mono text-[11px] text-[#68716E]">{String(p.generator_provider)}</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {([
                  ["Technical Questions", p.technical_questions],
                  ["Project Deep Dives", p.project_deep_dives],
                  ["Behavioral Prompts", p.behavioral_questions],
                  ["Skill Gap Focus", p.skill_gap_focus],
                ] as [string, string[]][]).map(([lbl, items]) => (
                  <div key={lbl} className="rounded-lg bg-[#FFF5F7] dark:bg-[#1A1619] p-3">
                    <p className="font-semibold mb-1.5">{lbl}</p>
                    <ul className="list-disc pl-4 space-y-1 text-[#475467] dark:text-[#CBD5E1]">
                      {(items || []).map((q, idx) => <li key={idx}>{q}</li>)}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
