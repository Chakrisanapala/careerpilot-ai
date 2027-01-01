import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { GitCompare } from "lucide-react";
import { api } from "../api/client";
import { TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { JobListItem } from "../types";

export const CompareStudioPage: React.FC = () => {
  const [params] = useSearchParams();
  const [allJobs, setAllJobs] = useState<JobListItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<number[]>(() => {
    const raw = params.get("ids") || "";
    return raw.split(",").map(Number).filter((n) => n > 0).slice(0, 4);
  });
  const [priorities, setPriorities] = useState({ authenticity: 1, relevance: 1, stipend: 0.5, remote: 0.5 });
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.compareJobs>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.listJobs({ limit: 80 }).then((r) => setAllJobs(r.items)).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (selectedIds.length === 0) {
      setResult(null);
      return;
    }
    api.compareJobs(selectedIds, priorities).then(setResult).catch((e) => setError(e.message));
  }, [selectedIds, priorities]);

  const toggle = (id: number) => {
    setSelectedIds((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 4 ? [...prev, id] : prev);
  };

  if (loading) return <LoadingBlock rows={5} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-[20px] font-semibold tracking-tight">Job Comparison Studio</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Select up to 4 opportunities side by side. Missing information is shown honestly and never invented.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="card p-4 space-y-3">
        <p className="text-xs font-semibold">Priority weights</p>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          {(["authenticity", "relevance", "stipend", "remote"] as const).map((k) => (
            <label key={k} className="space-y-1">
              <span className="capitalize flex justify-between text-[#68716E]"><span>{k}</span><span className="font-mono">{priorities[k].toFixed(1)}</span></span>
              <input
                type="range"
                min={0}
                max={2}
                step={0.1}
                value={priorities[k]}
                onChange={(e) => setPriorities((p) => ({ ...p, [k]: Number(e.target.value) }))}
                className="w-full accent-[#B84468]"
              />
            </label>
          ))}
        </div>
        <div className="flex flex-wrap gap-1.5 pt-2 border-t border-[#EDE4E7] dark:border-[#322A2E]">
          {allJobs.slice(0, 16).map((j) => (
            <button
              key={j.id}
              onClick={() => toggle(j.id)}
              className={`rounded-full border px-2.5 py-1 text-[11px] font-medium ${selectedIds.includes(j.id) ? "border-[#B84468] bg-[#F9E4EA] text-[#B84468] dark:bg-[#2B1E23] dark:text-[#E28AA5]" : "border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]"}`}
            >
              {j.company}: {j.title.slice(0, 22)}
            </button>
          ))}
        </div>
      </div>

      {!result || result.items.length === 0 ? (
        <EmptyState
          icon={<GitCompare className="w-6 h-6" />}
          title="Select 2 to 4 jobs to compare"
          description="Pick jobs above or select them directly from the Discover Jobs workspace."
          action={<Link to="/discover" className="btn-primary text-xs">Open Discover Jobs</Link>}
        />
      ) : (
        <>
          {result.recommended && (
            <div className="card p-4 border-[#079669]/30 bg-[#079669]/5 text-xs flex flex-wrap items-center justify-between gap-2">
              <span>
                <strong className="text-[#079669]">Recommended pick:</strong> {result.recommended.title} at {result.recommended.company} — {result.recommended.reason}
              </span>
              <Link to={`/jobs/${result.recommended.job_id}`} className="font-semibold text-[#079669] underline">Open Passport →</Link>
            </div>
          )}
          <div className="card overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
                <tr>
                  <th className="text-left px-4 py-3 w-36">Dimension</th>
                  {result.items.map((it) => (
                    <th key={String(it.id)} className="text-left px-4 py-3 min-w-[200px]">
                      <p className="text-sm font-semibold text-[#17231F] dark:text-[#F8FAFC]">{String(it.title)}</p>
                      <p className="font-normal text-[#68716E]">{String(it.company)}</p>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EDE4E7] dark:divide-[#322A2E]">
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Compensation</td>
                  {result.items.map((it) => <td key={String(it.id)} className={`px-4 py-2.5 ${it.id === result.best_salary_id && Number(it.salary_max) > 0 ? "text-[#079669] font-semibold" : ""}`}>{String(it.salary_text)}</td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Location / Mode</td>
                  {result.items.map((it) => <td key={String(it.id)} className="px-4 py-2.5 capitalize">{String(it.location)} · {String(it.work_mode)}</td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Resume Match</td>
                  {result.items.map((it) => <td key={String(it.id)} className={`px-4 py-2.5 font-mono ${it.id === result.best_match_id && it.match_score !== null ? "text-[#079669] font-bold" : ""}`}>{it.match_score !== null ? `${it.match_score}/100` : "Not matched"}</td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Verification</td>
                  {result.items.map((it) => <td key={String(it.id)} className="px-4 py-2.5"><TrustBadge classification={String(it.classification)} score={it.trust_score as number | null} /></td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">CARE Score</td>
                  {result.items.map((it) => <td key={String(it.id)} className="px-4 py-2.5 font-mono font-bold text-[#B84468] dark:text-[#E28AA5]">{it.care_score !== null ? String(it.care_score) : "—"}</td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Required Skills</td>
                  {result.items.map((it) => <td key={String(it.id)} className="px-4 py-2.5">{((it.skills as string[]) || []).join(", ") || "Not disclosed"}</td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Deadline</td>
                  {result.items.map((it) => <td key={String(it.id)} className="px-4 py-2.5">{String(it.expires_at)}</td>)}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium text-[#68716E]">Method</td>
                  {result.items.map((it) => <td key={String(it.id)} className="px-4 py-2.5">{String(it.application_method)}</td>)}
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};
