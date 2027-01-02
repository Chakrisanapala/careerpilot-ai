import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { TrustBadge } from "../components/Badges";
import { EmptyState, LoadingBlock } from "../components/EmptyState";
import type { JobListItem } from "../types";

export const SavedOpportunitiesPage: React.FC = () => {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [sIds, jRes] = await Promise.all([api.savedJobs(), api.listJobs({ limit: 200 })]);
      setJobs(jRes.items.filter((j) => sIds.ids.includes(j.id)));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const unsave = async (id: number) => {
    await api.setSavedJob(id, false);
    setJobs((prev) => prev.filter((j) => j.id !== id));
  };

  if (loading) return <LoadingBlock rows={4} />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="page-title">Saved Jobs</h1>
          <p className="meta-text">Shortlisted roles saved strictly to your account for comparison and application preparation.</p>
        </div>
        {jobs.length >= 2 && (
          <Link to="/compare" className="btn-secondary btn-sm">Compare Saved Jobs</Link>
        )}
      </div>
      {jobs.length === 0 ? (
        <EmptyState
          icon={<Bookmark className="w-6 h-6" />}
          title="No saved opportunities yet"
          description="Click Save on any opportunity in Overview or Discover Jobs to keep it here."
          action={<Link to="/discover" className="btn-primary text-xs">Explore Discover Jobs</Link>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {jobs.map((j) => (
            <div key={j.id} className="card p-4 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <Link to={`/jobs/${j.id}`} className="font-semibold text-sm hover:text-[#B84468]">{j.title}</Link>
                  <p className="text-xs text-[#68716E]">{j.company} · {j.location}</p>
                </div>
                <TrustBadge classification={j.classification} score={j.trust_score} />
              </div>
              <div className="flex justify-between items-center pt-2 border-t border-[#EDE4E7] dark:border-[#322A2E] text-xs">
                <span className="font-mono text-[#68716E]">CARE {j.care_score ?? "—"}</span>
                <div className="flex gap-2">
                  <button onClick={() => unsave(j.id)} className="btn-ghost text-xs py-1 px-2 text-[#DC3545]"><Trash2 className="w-3.5 h-3.5" /></button>
                  <Link to={`/queue?jobId=${j.id}`} className="btn-primary text-xs py-1 px-3">Prepare</Link>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
