import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ExternalLink, LogOut, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
import type { GmailStatus } from "../types";

export const GmailConnectionPage: React.FC = () => {
  const [params] = useSearchParams();
  const [status, setStatus] = useState<GmailStatus | null>(null);
  const [logs, setLogs] = useState<Awaited<ReturnType<typeof api.gmailLogs>>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(params.get("oauth_error") ? `OAuth error: ${params.get("oauth_error")}` : "");
  const [notice, setNotice] = useState(params.get("connected") ? `Connected Gmail account: ${params.get("connected")}` : "");

  const load = async () => {
    setLoading(true);
    try {
      const [s, l] = await Promise.all([api.gmailStatus(), api.gmailLogs()]);
      setStatus(s);
      setLogs(l);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const startOAuth = async (includeReply = false) => {
    setError("");
    try {
      const res = await api.gmailConnectUrl(includeReply);
      window.location.href = res.authorization_url;
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const handleDisconnect = async () => {
    await api.gmailDisconnect();
    setNotice("Gmail account disconnected and local encrypted tokens removed.");
    await load();
  };

  if (loading) return <LoadingBlock rows={5} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[20px] font-semibold tracking-tight">Gmail Connection</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          OAuth 2.0 integration with minimal initial <code className="font-mono text-xs">gmail.send</code> permission. Passwords are never requested or stored.
        </p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-2.5 text-sm text-emerald-800 dark:text-emerald-200">
          {notice}
        </div>
      )}

      <div className="card p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-base font-semibold flex items-center gap-2">
              <ShieldCheck className={`w-5 h-5 ${status?.connected ? "text-emerald-600" : "text-slate-400"}`} />
              {status?.connected ? `Connected: ${status.account?.email}` : "Not Connected"}
            </h2>
            <p className="text-xs text-[#68716E]">
              OAuth Configured: <strong>{status?.oauth_configured ? "Yes" : "Configuration Required"}</strong> · Dry-Run Safety: <strong>{status?.dry_run ? "ON" : "OFF"}</strong> · Daily Limit: <span className="font-mono">{status?.daily_send_limit}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {status?.connected ? (
              <>
                {!status.account?.reply_tracking_enabled && (
                  <button onClick={() => startOAuth(true)} className="btn-secondary text-xs">
                    Authorize Reply Tracking (gmail.readonly)
                  </button>
                )}
                <button onClick={handleDisconnect} className="btn-danger text-xs">
                  <LogOut className="w-3.5 h-3.5" /> Disconnect
                </button>
              </>
            ) : (
              <button onClick={() => startOAuth(false)} disabled={!status?.oauth_configured} className="btn-primary text-xs">
                Connect Gmail (gmail.send only) <ExternalLink className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {status?.account && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs border-t border-[#F0E8EB] dark:border-[#322A2E] pt-4">
            <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
              <p className="text-[#68716E]">Sent Today</p>
              <p className="font-mono text-base font-semibold mt-0.5">{status.account.daily_sent_count}</p>
            </div>
            <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
              <p className="text-[#68716E]">Daily Remaining</p>
              <p className="font-mono text-base font-semibold mt-0.5">{status.account.daily_remaining}</p>
            </div>
            <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
              <p className="text-[#68716E]">Reply Tracking</p>
              <p className="font-medium mt-1">{status.account.reply_tracking_enabled ? "Authorized" : "Not authorized"}</p>
            </div>
            <div className="rounded-lg bg-[#FFF5F7] dark:bg-[#2B1E23] p-3">
              <p className="text-[#68716E]">Scopes</p>
              <p className="font-mono text-[10px] mt-1 truncate" title={status.account.scopes.join(" ")}>{status.account.scopes.length} granted</p>
            </div>
          </div>
        )}

        {!status?.oauth_configured && (
          <div className="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/30 p-4 text-xs space-y-2 text-amber-900 dark:text-amber-200">
            <p className="font-semibold">Google Cloud Console Setup Required</p>
            <ol className="list-decimal pl-5 space-y-1">
              <li>Create a project in Google Cloud Console and enable the <strong>Gmail API</strong>.</li>
              <li>Configure the OAuth consent screen (External, Testing mode) and add your Gmail as a test user.</li>
              <li>Create an <strong>OAuth 2.0 Client ID (Web application)</strong> with authorized redirect URI: <code className="font-mono bg-amber-100 dark:bg-amber-900/60 px-1 rounded">{status?.redirect_uri}</code>.</li>
              <li>Set <code className="font-mono">GOOGLE_CLIENT_ID</code>, <code className="font-mono">GOOGLE_CLIENT_SECRET</code>, and a generated <code className="font-mono">TOKEN_ENCRYPTION_KEY</code> in your <code className="font-mono">.env</code> file, then restart the backend.</li>
            </ol>
            <p className="text-[11px]">Full guide: <code className="font-mono">docs/gmail_oauth_setup.md</code></p>
          </div>
        )}
      </div>

      <div className="card p-5">
        <h2 className="text-sm font-semibold mb-3">Transmission Audit Log</h2>
        {logs.length === 0 ? (
          <p className="text-xs text-[#68716E] py-6 text-center">No email transmission attempts recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left border-b border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]">
                  <th className="py-2 pr-3">Recipient</th>
                  <th className="py-2 px-3">Subject</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3">Gmail Message ID</th>
                  <th className="py-2 pl-3 text-right">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427]">
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 pr-3 font-mono">{l.recipient_email}</td>
                    <td className="py-2 px-3 max-w-[240px] truncate">{l.subject}</td>
                    <td className="py-2 px-3 font-medium capitalize">{l.status.replace(/_/g, " ")}</td>
                    <td className="py-2 px-3 font-mono text-[#68716E]">{l.gmail_message_id || l.error_message || "—"}</td>
                    <td className="py-2 pl-3 text-right text-[#68716E]">{new Date(l.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
