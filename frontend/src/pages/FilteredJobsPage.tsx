import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { JobListItem } from "../types";

interface Props {
  mode: "verified" | "suspicious";
}

export const FilteredJobsPage: React.FC<Props> = ({ mode }) => {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  const isVerified = mode === "verified";
  const classificationQuery = isVerified ? "high_confidence" : "suspicious,high_risk";

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.listJobs({ classification: classificationQuery, limit: 150 });
      setJobs(res.items);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [mode]);

  const handleReeval = async () => {
    setRunning(true);
    try {
      await api.reevaluateAllFraud();
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-[20px] font-semibold tracking-tight">
            {isVerified ? "Verified Opportunities" : "Suspicious & High-Risk Jobs"}
          </h1>
          <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
            {isVerified
              ? "Opportunities corroborated by structured sources, domain checks, and zero fraud triggers."
              : "Postings flagged for fee demands, disposable contacts, impersonation signals, or risky URLs."}
          </p>
        </div>
        <button onClick={handleReeval} disabled={running} className="btn-secondary">
          <RefreshCw className={`w-4 h-4 ${running ? "animate-spin" : ""}`} />
          Re-evaluate All
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {loading ? (
        <LoadingBlock rows={5} />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={isVerified ? <ShieldCheck className="w-6 h-6" /> : <ShieldAlert className="w-6 h-6" />}
          title={isVerified ? "No high-confidence opportunities yet" : "No suspicious jobs flagged"}
          description={
            isVerified
              ? "Jobs lacking strong verification evidence are intentionally kept as 'Unverified' or 'Needs Verification' until verified."
              : "Discovered jobs that trigger fee, impersonation, disposable email, or suspicious URL rules appear here."
          }
          action={<Link to="/discover" className="btn-primary">Go to Discover Jobs</Link>}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-xs text-[#68716E]">
                <tr>
                  <th className="text-left px-4 py-3 font-medium">Role & Company</th>
                  <th className="text-left px-4 py-3 font-medium">Contact / Portal</th>
                  <th className="text-left px-4 py-3 font-medium">Cross-Source</th>
                  <th className="text-left px-4 py-3 font-medium">Classification</th>
                  <th className="text-right px-4 py-3 font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427]">
                {jobs.map((job) => (
                  <tr key={job.id} className="hover:bg-[#FFF5F7]/70 dark:hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <Link to={`/jobs/${job.id}`} className="font-medium hover:text-[#B84468] dark:hover:text-[#E28AA5]">
                        {job.title}
                      </Link>
                      <p className="text-xs text-[#68716E]">{job.company} · {job.location}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {job.best_email ? (
                        <span className="font-mono">{job.best_email}</span>
                      ) : (
                        <a href={job.apply_url || job.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#B84468] dark:text-[#E28AA5] hover:underline">
                          Official portal <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs font-mono">{job.cross_source_count} source(s)</td>
                    <td className="px-4 py-3">
                      <TrustBadge classification={job.classification} score={job.trust_score} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/jobs/${job.id}`} className="btn-secondary text-xs py-1.5 px-3">View Evidence</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
