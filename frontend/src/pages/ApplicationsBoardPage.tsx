import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Kanban, Table2 } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { ApplicationItem } from "../types";

const KANBAN_COLS: { key: string; label: string; statuses: string[] }[] = [
  { key: "shortlisted", label: "Saved / Preparing", statuses: ["discovered", "unverified", "verified", "shortlisted"] },
  { key: "draft_ready", label: "Ready", statuses: ["draft_ready", "approved"] },
  { key: "sent", label: "Applied", statuses: ["sent"] },
  { key: "reply_received", label: "Response", statuses: ["reply_received"] },
  { key: "assessment", label: "Assessment", statuses: ["assessment"] },
  { key: "interview", label: "Interview", statuses: ["interview"] },
  { key: "selected", label: "Offer", statuses: ["selected"] },
  { key: "rejected", label: "Rejected / Closed", statuses: ["rejected", "delivery_failed"] },
];

export const ApplicationsBoardPage: React.FC = () => {
  const [items, setItems] = useState<ApplicationItem[]>([]);
  const [view, setView] = useState<"kanban" | "table">("kanban");
  const [dragId, setDragId] = useState<number | null>(null);
  const [active, setActive] = useState<ApplicationItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.listApplications("all");
      setItems(res.items);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleDrop = async (targetStatus: string) => {
    if (!dragId) return;
    setDragId(null);
    setError("");
    try {
      await api.updateApplicationStatus(dragId, {
        status: targetStatus,
        reason: `Moved to ${targetStatus.replace(/_/g, " ")} via Kanban board.`,
        actor: "user",
      });
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-[20px] font-semibold tracking-tight">Applications</h1>
          <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">Drag-and-drop Kanban pipeline & evidence-backed audit tracker.</p>
        </div>
        <div className="flex gap-2">
          <div className="inline-flex rounded-[10px] border border-[#EDE4E7] dark:border-[#322A2E] bg-white dark:bg-[#1E1A1D] p-0.5">
            <button onClick={() => setView("kanban")} className={`inline-flex items-center gap-1 rounded-[8px] px-2.5 py-1 text-xs font-medium ${view === "kanban" ? "bg-[#B84468] text-white" : "text-[#68716E]"}`}><Kanban className="w-3.5 h-3.5" /> Board</button>
            <button onClick={() => setView("table")} className={`inline-flex items-center gap-1 rounded-[8px] px-2.5 py-1 text-xs font-medium ${view === "table" ? "bg-[#B84468] text-white" : "text-[#68716E]"}`}><Table2 className="w-3.5 h-3.5" /> Table</button>
          </div>
          <a href="/api/v1/applications/export/csv" className="btn-secondary text-xs py-1.5"><Download className="w-3.5 h-3.5" /> Export CSV</a>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {loading ? <LoadingBlock rows={5} /> : items.length === 0 ? (
        <EmptyState
          icon={<Kanban className="w-6 h-6" />}
          title="No tracked applications yet"
          description="Shortlist roles from Discover Jobs or prepare drafts in the Gmail Application Studio."
          action={<Link to="/discover" className="btn-primary text-xs">Discover Jobs</Link>}
        />
      ) : view === "kanban" ? (
        <div className="flex gap-3 overflow-x-auto pb-3">
          {KANBAN_COLS.map((col) => {
            const colItems = items.filter((a) => col.statuses.includes(a.status));
            return (
              <div
                key={col.key}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => handleDrop(col.key)}
                className="w-64 shrink-0 rounded-[14px] border border-[#EDE4E7] dark:border-[#322A2E] bg-white/70 dark:bg-[#1E1A1D] p-3 space-y-2.5 min-h-[260px]"
              >
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span>{col.label}</span>
                  <span className="font-mono text-[#68716E]">{colItems.length}</span>
                </div>
                {colItems.map((a) => (
                  <div
                    key={a.id}
                    draggable
                    onDragStart={() => setDragId(a.id)}
                    onClick={() => setActive(a)}
                    className="card p-3 cursor-grab active:cursor-grabbing space-y-1.5 hover:border-[#B84468]/40"
                  >
                    <p className="text-xs font-semibold line-clamp-2">{a.job_title}</p>
                    <p className="text-[11px] text-[#68716E]">{a.company}</p>
                    <StatusBadge status={a.status} />
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
              <tr>
                <th className="text-left px-4 py-2.5">Role & Company</th>
                <th className="text-left px-4 py-2.5">Channel</th>
                <th className="text-left px-4 py-2.5">Status</th>
                <th className="text-left px-4 py-2.5">Gmail ID</th>
                <th className="text-right px-4 py-2.5">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EDE4E7] dark:divide-[#322A2E]">
              {items.map((a) => (
                <tr key={a.id} onClick={() => setActive(a)} className="cursor-pointer hover:bg-[#FFF5F7]/60 dark:hover:bg-[#2B1E23]/40">
                  <td className="px-4 py-2.5"><p className="font-semibold">{a.job_title}</p><p className="text-[#68716E]">{a.company}</p></td>
                  <td className="px-4 py-2.5 capitalize">{a.application_channel}</td>
                  <td className="px-4 py-2.5"><StatusBadge status={a.status} /></td>
                  <td className="px-4 py-2.5 font-mono text-[#68716E]">{a.gmail_message_id || "—"}</td>
                  <td className="px-4 py-2.5 text-right text-[#68716E]">{new Date(a.updated_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {active && (
        <div className="card p-5 space-y-3 text-xs">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="font-display text-base font-semibold">{active.job_title} — {active.company}</h2>
              <p className="text-[#68716E]">Channel: {active.application_channel} · Recipient: {active.recipient_email || "Official portal"} · Resume: {active.resume_filename || "None"}</p>
            </div>
            <button onClick={() => setActive(null)} className="btn-ghost text-xs">Close</button>
          </div>
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {active.events.map((ev) => (
              <div key={ev.id} className="rounded-lg bg-[#FFF5F7] dark:bg-[#1A1619] p-2.5 flex justify-between gap-3">
                <div>
                  <span className="font-semibold">{ev.from_status ? `${ev.from_status} → ${ev.to_status}` : ev.to_status}</span>
                  <span className="text-[#68716E] ml-2">{ev.reason}</span>
                </div>
                <span className="font-mono text-[10px] text-[#68716E] shrink-0">{new Date(ev.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
