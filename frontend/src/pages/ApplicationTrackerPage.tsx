import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckSquare, Download, Search } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { ApplicationItem } from "../types";

export const ApplicationTrackerPage: React.FC = () => {
  const [items, setItems] = useState<ApplicationItem[]>([]);
  const [statuses, setStatuses] = useState<string[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [active, setActive] = useState<ApplicationItem | null>(null);
  const [newStatus, setNewStatus] = useState("");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.listApplications(statusFilter, search);
      setItems(res.items);
      setStatuses(res.statuses);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!active || !newStatus || !reason.trim()) return;
    setError("");
    try {
      const updated = await api.updateApplicationStatus(active.id, {
        status: newStatus,
        reason: reason.trim(),
        actor: "user",
      });
      setActive(updated);
      setReason("");
      await load();
    } catch (err: unknown) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Application Tracker</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            13-stage evidence-backed history with duplicate prevention and formula-safe CSV export.
          </p>
        </div>
        <a
          href={`/api/v1/applications/export/csv${statusFilter !== "all" ? `?status=${statusFilter}` : ""}`}
          className="btn-secondary"
        >
          <Download className="w-4 h-4" /> Export CSV
        </a>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      <div className="card p-4 flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search role, company, or email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && load()}
          />
        </div>
        <select className="input-field w-48" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">All Statuses</option>
          {statuses.map((st) => (
            <option key={st} value={st}>{st.replace(/_/g, " ")}</option>
          ))}
        </select>
        <button onClick={load} className="btn-secondary text-xs">Filter</button>
      </div>

      {loading ? (
        <LoadingBlock rows={5} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<CheckSquare className="w-6 h-6" />}
          title="No tracked applications yet"
          description="Shortlist jobs from Discover or Job Details to begin tracking their complete lifecycle."
          action={<Link to="/discover" className="btn-primary">Discover Jobs</Link>}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card overflow-hidden lg:col-span-2">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 dark:bg-slate-800/50 text-xs text-slate-500">
                  <tr>
                    <th className="text-left px-4 py-3 font-medium">Role & Company</th>
                    <th className="text-left px-4 py-3 font-medium">Channel</th>
                    <th className="text-left px-4 py-3 font-medium">Status</th>
                    <th className="text-right px-4 py-3 font-medium">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {items.map((a) => (
                    <tr
                      key={a.id}
                      onClick={() => { setActive(a); setNewStatus(a.status); }}
                      className={`cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40 ${active?.id === a.id ? "bg-indigo-50/50 dark:bg-indigo-950/30" : ""}`}
                    >
                      <td className="px-4 py-3">
                        <p className="font-medium">{a.job_title}</p>
                        <p className="text-xs text-slate-500">{a.company}</p>
                      </td>
                      <td className="px-4 py-3 text-xs capitalize">{a.application_channel}</td>
                      <td className="px-4 py-3"><StatusBadge status={a.status} /></td>
                      <td className="px-4 py-3 text-right text-xs text-slate-500">{new Date(a.updated_at).toLocaleDateString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card p-5 space-y-4">
            {active ? (
              <>
                <div>
                  <h2 className="text-base font-semibold">{active.job_title}</h2>
                  <p className="text-xs text-slate-500">{active.company} · {active.recipient_email || "Portal URL"}</p>
                  {active.gmail_message_id && (
                    <p className="text-[11px] font-mono text-slate-500 mt-1 break-all">Gmail ID: {active.gmail_message_id}</p>
                  )}
                </div>

                <form onSubmit={handleUpdate} className="space-y-3 border-t border-slate-100 dark:border-slate-800 pt-3">
                  <div>
                    <label className="label-text">Update Status</label>
                    <select className="input-field" value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
                      {statuses.map((st) => (
                        <option key={st} value={st}>{st.replace(/_/g, " ")}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="label-text">Evidence / Reason *</label>
                    <textarea className="input-field min-h-[68px]" required value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Received coding test invite via email on..." />
                  </div>
                  <button type="submit" className="btn-primary w-full text-xs">Record Status Update</button>
                </form>

                <div className="border-t border-slate-100 dark:border-slate-800 pt-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-2">Audit History</h3>
                  <div className="space-y-2 max-h-60 overflow-y-auto">
                    {active.events.map((ev) => (
                      <div key={ev.id} className="text-xs rounded-lg bg-slate-50 dark:bg-slate-800/50 p-2.5">
                        <div className="flex items-center justify-between font-medium">
                          <span>{ev.from_status ? `${ev.from_status} → ${ev.to_status}` : ev.to_status}</span>
                          <span className="text-[10px] font-mono text-slate-400">{ev.actor}</span>
                        </div>
                        <p className="text-slate-600 dark:text-slate-300 mt-0.5">{ev.reason}</p>
                        <p className="text-[10px] text-slate-400 mt-0.5">{new Date(ev.created_at).toLocaleString()}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            ) : (
              <p className="text-xs text-slate-500 py-8 text-center">Select an application row to inspect audit history and update its status.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
