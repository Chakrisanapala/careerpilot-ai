import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckSquare, Send, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { ApplicationItem, GmailStatus } from "../types";

export const ApplicationQueuePage: React.FC = () => {
  const [items, setItems] = useState<ApplicationItem[]>([]);
  const [failures, setFailures] = useState<Awaited<ReturnType<typeof api.deliveryFailures>>>([]);
  const [viewTab, setViewTab] = useState<"queue" | "failures">("queue");
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [confirmApprove, setConfirmApprove] = useState(false);
  const [confirmSend, setConfirmSend] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const [res, gm, fails] = await Promise.all([
        api.listApplications("shortlisted,draft_ready,approved"),
        api.gmailStatus(),
        api.deliveryFailures(),
      ]);
      setItems(res.items);
      setGmail(gm);
      setFailures(fails);
      setSelectedIds([]);
      setConfirmApprove(false);
      setConfirmSend(false);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const toggle = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleBatchApprove = async () => {
    if (selectedIds.length === 0 || !confirmApprove) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.approveBatch(selectedIds, true);
      setNotice(`Approved ${res.approved_ids.length} application(s). Skipped: ${res.skipped.length}.`);
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleBatchSend = async () => {
    if (selectedIds.length === 0 || !confirmSend) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.gmailSendBatch(selectedIds, true);
      const okCount = res.results.filter((r) => r.ok).length;
      const failCount = res.results.length - okCount;
      setNotice(`Processed ${res.results.length}: ${okCount} succeeded, ${failCount} failed/blocked.`);
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const approvedSelected = selectedIds.filter((id) => items.find((i) => i.id === id)?.status === "approved");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Application Queue</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Review every recipient, subject line, and resume attachment. Nothing is sent without explicit user approval and confirmation.
        </p>
      </div>

      {gmail && !gmail.connected && !gmail.dry_run && (
        <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/30 p-4 text-sm text-amber-900 dark:text-amber-200 flex items-center justify-between gap-3">
          <span>Gmail is not connected yet. You can review and approve drafts now, then connect Gmail OAuth before sending.</span>
          <Link to="/gmail" className="text-xs font-semibold underline whitespace-nowrap">Connect Gmail</Link>
        </div>
      )}

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-2.5 text-sm text-emerald-800 dark:text-emerald-200">
          {notice}
        </div>
      )}

      {/* Explicit Approval & Send Action Bar */}
      {items.length > 0 && (
        <div className="card p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="text-xs text-slate-600 dark:text-slate-300 font-medium">
            Selected: <span className="font-mono">{selectedIds.length}</span> application(s) ({approvedSelected.length} approved)
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <label className="inline-flex items-center gap-2 text-xs">
              <input type="checkbox" checked={confirmApprove} onChange={(e) => setConfirmApprove(e.target.checked)} />
              I verified recipient & resume attachment
            </label>
            <button onClick={handleBatchApprove} disabled={busy || selectedIds.length === 0 || !confirmApprove} className="btn-secondary text-xs">
              <ShieldCheck className="w-4 h-4" /> Approve Selected
            </button>
            <label className="inline-flex items-center gap-2 text-xs">
              <input type="checkbox" checked={confirmSend} onChange={(e) => setConfirmSend(e.target.checked)} />
              Confirm send ({gmail?.dry_run ? "DRY RUN" : "Gmail API"})
            </label>
            <button onClick={handleBatchSend} disabled={busy || approvedSelected.length === 0 || !confirmSend} className="btn-primary text-xs">
              <Send className="w-4 h-4" /> Send Approved
            </button>
          </div>
        </div>
      )}

      <div className="flex gap-2">
        <button onClick={() => setViewTab("queue")} className={viewTab === "queue" ? "btn-primary text-xs" : "btn-secondary text-xs"}>
          Approval Queue ({items.length})
        </button>
        <button onClick={() => setViewTab("failures")} className={viewTab === "failures" ? "btn-danger text-xs" : "btn-secondary text-xs"}>
          Delivery Failures ({failures.length})
        </button>
      </div>

      {viewTab === "failures" ? (
        <div className="card overflow-hidden">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500">
              <tr>
                <th className="text-left px-4 py-2.5">Recipient</th>
                <th className="text-left px-4 py-2.5">Subject</th>
                <th className="text-left px-4 py-2.5">Status</th>
                <th className="text-left px-4 py-2.5">Error / Reason</th>
                <th className="text-right px-4 py-2.5">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {failures.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-500">No delivery failures or blocked sends logged.</td></tr>
              ) : failures.map((f) => (
                <tr key={f.id}>
                  <td className="px-4 py-2.5 font-mono">{f.recipient_email}</td>
                  <td className="px-4 py-2.5">{f.subject}</td>
                  <td className="px-4 py-2.5 capitalize font-medium text-rose-600">{f.status.replace(/_/g, " ")}</td>
                  <td className="px-4 py-2.5 text-slate-500">{f.error_message}</td>
                  <td className="px-4 py-2.5 text-right text-slate-500">{new Date(f.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : loading ? (
        <LoadingBlock rows={4} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<CheckSquare className="w-6 h-6" />}
          title="Queue is empty"
          description="Shortlist opportunities and compose personalized drafts first. Approved applications appear here for final send review."
          action={<Link to="/composer" className="btn-primary">Open Email Composer</Link>}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-3 w-10"></th>
                  <th className="text-left px-4 py-3 font-medium">Vacancy</th>
                  <th className="text-left px-4 py-3 font-medium">Recipient</th>
                  <th className="text-left px-4 py-3 font-medium">Draft Subject</th>
                  <th className="text-left px-4 py-3 font-medium">Attachment</th>
                  <th className="text-left px-4 py-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                    <td className="px-4 py-3">
                      <input type="checkbox" checked={selectedIds.includes(a.id)} onChange={() => toggle(a.id)} aria-label={`Select application ${a.id}`} />
                    </td>
                    <td className="px-4 py-3">
                      <Link to={`/jobs/${a.job_id}`} className="font-medium hover:text-indigo-600">{a.job_title}</Link>
                      <p className="text-xs text-slate-500">{a.company}</p>
                    </td>
                    <td className="px-4 py-3 text-xs font-mono">
                      {a.recipient_email || <span className="text-amber-600">Portal only</span>}
                    </td>
                    <td className="px-4 py-3 text-xs max-w-[240px] truncate">{a.draft_subject || "— no draft —"}</td>
                    <td className="px-4 py-3 text-xs font-mono">{a.resume_filename || "— none —"}</td>
                    <td className="px-4 py-3"><StatusBadge status={a.status} /></td>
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
