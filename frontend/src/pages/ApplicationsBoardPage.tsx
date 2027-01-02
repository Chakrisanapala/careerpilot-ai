import React, { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Briefcase, Download, Search } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { ApplicationItem } from "../types";

type TabKey = "all" | "drafts" | "sent" | "interviews" | "rejected" | "offers";

const TABS: { key: TabKey; label: string; filter: (a: ApplicationItem) => boolean }[] = [
  { key: "all", label: "All Applications", filter: () => true },
  { key: "drafts", label: "Drafts", filter: (a) => ["discovered", "unverified", "verified", "shortlisted", "draft_ready", "approved"].includes(a.status) || Boolean(a.is_dry_run) },
  { key: "sent", label: "Sent", filter: (a) => a.status === "sent" && !a.is_dry_run },
  { key: "interviews", label: "Interviews", filter: (a) => ["reply_received", "assessment", "interview"].includes(a.status) },
  { key: "rejected", label: "Rejected", filter: (a) => ["rejected", "delivery_failed"].includes(a.status) },
  { key: "offers", label: "Offers", filter: (a) => a.status === "selected" },
];

const MANUAL_STATUSES = [
  "shortlisted",
  "draft_ready",
  "reply_received",
  "assessment",
  "interview",
  "rejected",
  "selected",
];

export const ApplicationsBoardPage: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const initialTab = (params.get("tab") as TabKey) || "all";
  const [tab, setTab] = useState<TabKey>(TABS.some((t) => t.key === initialTab) ? initialTab : "all");
  const [items, setItems] = useState<ApplicationItem[]>([]);
  const [q, setQ] = useState("");
  const [active, setActive] = useState<ApplicationItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.listApplications("all", q.trim());
      setItems(res.items);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filtered = useMemo(() => {
    const def = TABS.find((t) => t.key === tab) || TABS[0];
    return items.filter(def.filter);
  }, [items, tab]);

  const handleStatusChange = async (appId: number, newStatus: string) => {
    setError("");
    try {
      const updated = await api.updateApplicationStatus(appId, {
        status: newStatus,
        reason: `Manually updated status to ${newStatus.replace(/_/g, " ")}.`,
        actor: "user",
      });
      setItems((prev) => prev.map((x) => (x.id === appId ? updated : x)));
      if (active?.id === appId) setActive(updated);
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-4 max-w-[1360px]">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h1 className="page-title">Applications</h1>
          <p className="meta-text">Track drafts, real Gmail sends, interviews, and outcomes in one place. Dry-run previews are never counted as sent.</p>
        </div>
        <div className="flex gap-2">
          <Link to="/composer" className="btn-secondary btn-sm">Open Composer</Link>
          <a href="/api/v1/applications/export/csv" className="btn-secondary btn-sm">
            <Download className="w-3.5 h-3.5" /> Export CSV
          </a>
        </div>
      </div>

      {/* Tabs + Search */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {TABS.map((t) => {
            const count = items.filter(t.filter).length;
            const isSel = tab === t.key;
            return (
              <button
                key={t.key}
                type="button"
                onClick={() => {
                  setTab(t.key);
                  setParams({ tab: t.key }, { replace: true });
                }}
                className="rounded-full px-3 py-1 text-[12px] font-medium border transition-colors"
                style={{
                  backgroundColor: isSel ? "var(--pink-active)" : "var(--bg-card)",
                  borderColor: isSel ? "var(--pink-border-active)" : "var(--border-color)",
                  color: isSel ? "var(--pink-accent)" : "var(--text-secondary)",
                }}
              >
                {t.label} <span className="font-mono opacity-75 ml-0.5">{count}</span>
              </button>
            );
          })}
        </div>
        <form
          onSubmit={(e) => { e.preventDefault(); load(); }}
          className="relative md:w-64"
        >
          <Search className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter company or role..."
            className="input-field pl-9"
          />
        </form>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {loading ? (
        <LoadingBlock rows={5} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Briefcase className="w-6 h-6" />}
          title="No applications in this view"
          description="Apply to verified opportunities from Discover Jobs to track drafts, sends, and replies."
          action={<Link to="/discover" className="btn-primary btn-sm">Discover Jobs</Link>}
        />
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="divider-b text-left text-[12px]" style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-muted)" }}>
                <th className="px-4 py-2.5 font-medium">Company</th>
                <th className="px-4 py-2.5 font-medium">Job Title</th>
                <th className="px-4 py-2.5 font-medium">Resume Used</th>
                <th className="px-4 py-2.5 font-medium">Method</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Last Update</th>
                <th className="px-4 py-2.5 font-medium text-right">Update</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((a) => (
                <tr
                  key={a.id}
                  onClick={() => setActive(a)}
                  className="divider-b last:border-0 cursor-pointer hover:bg-[var(--pink-hover)] transition-colors"
                >
                  <td className="px-4 py-2.5 font-medium">{a.company}</td>
                  <td className="px-4 py-2.5">{a.job_title}</td>
                  <td className="px-4 py-2.5 meta-text">{a.resume_filename || "—"}</td>
                  <td className="px-4 py-2.5 capitalize meta-text">{a.application_channel}</td>
                  <td className="px-4 py-2.5">
                    <StatusBadge status={a.is_dry_run ? "draft_ready" : a.status} />
                    {a.is_dry_run && <span className="ml-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>(dry-run)</span>}
                  </td>
                  <td className="px-4 py-2.5 meta-text">{new Date(a.updated_at).toLocaleDateString()}</td>
                  <td className="px-4 py-2.5 text-right" onClick={(e) => e.stopPropagation()}>
                    <select
                      value={a.status}
                      onChange={(e) => handleStatusChange(a.id, e.target.value)}
                      className="rounded-lg border px-2 py-1 text-[12px]"
                      style={{ backgroundColor: "var(--bg-card)", borderColor: "var(--border-color)" }}
                    >
                      {[a.status, ...MANUAL_STATUSES.filter((s) => s !== a.status)].map((st) => (
                        <option key={st} value={st}>{st.replace(/_/g, " ")}</option>
                      ))}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {active && (
        <div className="card p-5 space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="section-title">{active.job_title} — {active.company}</h2>
              <p className="meta-text">
                Recipient: {active.recipient_email || "Official portal"} · Resume: {active.resume_filename || "None"} · Gmail ID: {active.gmail_message_id || "—"}
              </p>
            </div>
            <button type="button" onClick={() => setActive(null)} className="btn-ghost btn-sm">Close</button>
          </div>
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {active.events.map((ev) => (
              <div key={ev.id} className="rounded-[9px] px-3 py-2 flex justify-between gap-3 text-[12px]" style={{ backgroundColor: "var(--bg-main)" }}>
                <span>
                  <strong>{ev.from_status ? `${ev.from_status} → ${ev.to_status}` : ev.to_status}</strong>{" "}
                  <span style={{ color: "var(--text-secondary)" }}>{ev.reason}</span>
                </span>
                <span className="font-mono meta-text shrink-0">{new Date(ev.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
