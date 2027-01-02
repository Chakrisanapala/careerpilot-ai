import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Bookmark,
  Briefcase,
  Calendar,
  Compass,
  FileText,
  MailCheck,
  RefreshCw,
  Sparkles,
  Upload,
} from "lucide-react";
import { api } from "../api/client";
import { StatusBadge, TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";

function greetingFor(name: string): string {
  const hr = new Date().getHours();
  const part = hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
  const first = (name || "").trim().split(/\s+/)[0];
  return first ? `${part}, ${first}` : part;
}

function formatRelative(iso?: string | null): string {
  if (!iso) return "Not refreshed yet";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "—";
  const diffMin = Math.round((Date.now() - dt.getTime()) / 60000);
  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const hrs = Math.round(diffMin / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return dt.toLocaleDateString();
}

export const OverviewPage: React.FC = () => {
  const { user, activeResumeId } = useAuth();
  const navigate = useNavigate();
  const [brief, setBrief] = useState<Awaited<ReturnType<typeof api.careerBrief>> | null>(null);
  const [skills, setSkills] = useState<Record<string, unknown> | null>(null);
  const [savedIds, setSavedIds] = useState<number[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [b, s, sg] = await Promise.all([
        api.careerBrief(),
        api.savedJobs(),
        api.skillGaps().catch(() => null),
      ]);
      setBrief(b);
      setSavedIds(s.ids);
      setSkills(sg);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, user?.id, activeResumeId]);

  const handleRefreshJobs = async () => {
    setRefreshing(true);
    setNotice("");
    setError("");
    try {
      const res = await api.discoverJobs({
        query: String((skills?.resume_title as string) || "intern fresher"),
        location: "India",
        posted_within_days: 30,
        max_per_source: 20,
      });
      setNotice(`Refreshed: ${res.jobs_added} new listing(s) added (${res.duplicates_skipped} duplicates skipped).`);
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setRefreshing(false);
    }
  };

  const toggleSave = async (jobId: number) => {
    const isSaved = savedIds.includes(jobId);
    const res = await api.setSavedJob(jobId, !isSaved);
    setSavedIds(res.ids);
    if (brief) {
      setBrief({
        ...brief,
        metrics: { ...brief.metrics, saved_jobs: res.ids.length },
      });
    }
  };

  if (loading) return <LoadingBlock rows={5} />;
  if (error && !brief) return <ErrorBanner message={error} onDismiss={() => setError("")} />;
  if (!brief) return null;

  const m = brief.metrics;
  const displayName = user?.display_name || user?.full_name || "";
  const activeRes = brief.active_resume || null;
  const missingSkills = ((skills?.missing_skill_priorities as { skill: string; job_count: number; priority: string }[]) || []).slice(0, 5);
  const recentApps = brief.recent_applications || [];

  const kpis = [
    { label: "Matched Jobs", value: m.matched_jobs ?? m.total_jobs ?? 0, icon: Compass, to: "/discover?matched=true", bg: "var(--pink-secondary)", color: "var(--pink-accent)" },
    { label: "Saved Jobs", value: m.saved_jobs ?? savedIds.length, icon: Bookmark, to: "/saved", bg: "var(--status-ai-bg)", color: "var(--status-ai-text)" },
    { label: "Applications Sent", value: m.applications_sent ?? 0, icon: MailCheck, to: "/applications?tab=sent", bg: "var(--status-applied-bg)", color: "var(--status-applied-text)" },
    { label: "Interviews", value: m.interviews_scheduled ?? 0, icon: Calendar, to: "/applications?tab=interviews", bg: "var(--status-verified-bg)", color: "var(--status-verified-text)" },
  ];

  return (
    <div className="space-y-4 max-w-[1360px]">
      {/* Compact Header (No big welcome banner, no duplicate buttons) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="space-y-0.5">
          <h1 className="page-title">{greetingFor(displayName)}</h1>
          <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
            {brief.summary_lines[0] || "Your personalized job search workspace."}
          </p>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <span className="meta-text hidden sm:inline">
            Updated {formatRelative(brief.last_updated_at)}
          </span>
          <button type="button" onClick={handleRefreshJobs} disabled={refreshing} className="btn-primary btn-sm">
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Refreshing..." : "Refresh Jobs"}
          </button>
        </div>
      </div>

      {!user?.is_email_verified && (
        <div
          className="rounded-[10px] px-3.5 py-2 text-[12px] flex flex-wrap items-center justify-between gap-2"
          style={{ backgroundColor: "var(--status-warn-bg)", color: "var(--status-warn-text)" }}
        >
          <span>
            Email verification pending ({user?.email}).{" "}
            {!user?.smtp_configured ? "SMTP delivery is not configured on this server." : "Check your inbox for the verification link."}
          </span>
          <Link to="/settings?tab=security" className="font-semibold underline">
            Account settings
          </Link>
        </div>
      )}

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div
          className="rounded-[10px] px-3.5 py-2 text-[12.5px]"
          style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}
        >
          {notice}
        </div>
      )}

      {/* Row 1: Four Compact User-Specific KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        {kpis.map(({ label, value, icon: Icon, to, bg, color }) => (
          <Link key={label} to={to} className="card card-hover px-4 py-3.5 flex items-center justify-between gap-2">
            <div>
              <p className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>{label}</p>
              <p className="stat-number mt-0.5">{value}</p>
            </div>
            <div
              className="w-9 h-9 rounded-[10px] flex items-center justify-center shrink-0"
              style={{ backgroundColor: bg, color }}
            >
              <Icon className="w-[17px] h-[17px]" />
            </div>
          </Link>
        ))}
      </div>

      {/* Row 2: 70% Recommended for You | 30% My Resume + Skills to Improve */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <section className="card p-4 lg:col-span-8 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="section-title">Recommended for You</h2>
            <Link to="/discover" className="text-[12px] font-medium hover:underline" style={{ color: "var(--pink-accent)" }}>
              Browse all →
            </Link>
          </div>

          {!activeRes ? (
            <EmptyState
              icon={<Upload className="w-5 h-5" />}
              title="Upload your resume to see personalized matches"
              description="Matches, recommendations, and skill gaps are calculated strictly from your own active resume and preferences."
              action={<Link to="/resumes" className="btn-primary btn-sm">Upload Resume</Link>}
            />
          ) : brief.best_opportunities.length === 0 ? (
            <EmptyState
              icon={<Compass className="w-5 h-5" />}
              title="No matching jobs yet"
              description="Refresh discovery or widen your preferred roles, domains, or locations to find relevant openings."
              action={<Link to="/discover" className="btn-primary btn-sm">Explore Opportunities</Link>}
            />
          ) : (
            <div className="divide-y" style={{ borderColor: "var(--divider-color)" }}>
              {brief.best_opportunities.map((j) => {
                const initials = j.company.split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "CO";
                const saved = savedIds.includes(j.id);
                return (
                  <div
                    key={j.id}
                    className="py-3 first:pt-1 last:pb-1 flex items-start gap-3"
                    style={{ borderColor: "var(--divider-color)" }}
                  >
                    <div
                      className="w-9 h-9 rounded-[9px] text-[12px] font-semibold flex items-center justify-center shrink-0 mt-0.5"
                      style={{ backgroundColor: "var(--pink-secondary)", color: "var(--pink-accent)" }}
                    >
                      {initials}
                    </div>
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2 justify-between">
                        <Link to={`/discover?job=${j.id}`} className="card-title hover:underline truncate">
                          {j.title}
                        </Link>
                        {j.match_score !== null && j.match_score !== undefined && (
                          <span
                            className="rounded-full px-2 py-0.5 text-[11.5px] font-semibold font-mono shrink-0"
                            style={{ backgroundColor: "var(--pink-active)", color: "var(--pink-accent)" }}
                          >
                            {Math.round(j.match_score)}% match
                          </span>
                        )}
                      </div>
                      <p className="meta-text truncate">
                        {j.company} · {j.location} · <span className="capitalize">{j.work_mode}</span>
                        {j.salary_text ? ` · ${j.salary_text}` : ""}
                      </p>
                      <div className="flex flex-wrap items-center gap-2 pt-0.5">
                        <TrustBadge classification={j.classification || "unverified"} />
                        {j.posted_at && (
                          <span className="meta-text">Posted {formatRelative(j.posted_at)}</span>
                        )}
                        <div className="ml-auto flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => toggleSave(j.id)}
                            className="p-1.5 rounded-lg hover:bg-[var(--pink-hover)]"
                            style={{ color: saved ? "var(--pink-accent)" : "var(--text-muted)" }}
                            aria-label={saved ? "Unsave job" : "Save job"}
                          >
                            <Bookmark className={`w-4 h-4 ${saved ? "fill-current" : ""}`} />
                          </button>
                          <button
                            type="button"
                            onClick={() => navigate(`/discover?job=${j.id}`)}
                            className="btn-secondary btn-sm"
                          >
                            View details
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <aside className="lg:col-span-4 space-y-4">
          {/* My Resume Card */}
          <div className="card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="card-title flex items-center gap-1.5">
                <FileText className="w-4 h-4" style={{ color: "var(--pink-accent)" }} /> My Resume
              </h2>
              <Link to="/resumes" className="text-[12px] font-medium hover:underline" style={{ color: "var(--pink-accent)" }}>
                Manage
              </Link>
            </div>
            {!activeRes ? (
              <div className="space-y-2">
                <p className="meta-text">No active resume uploaded yet.</p>
                <Link to="/resumes" className="btn-primary btn-sm w-full">Upload Resume</Link>
              </div>
            ) : (
              <div className="space-y-2.5">
                <div>
                  <p className="text-[13px] font-semibold truncate">{activeRes.original_filename}</p>
                  <p className="meta-text">
                    {activeRes.category} · Updated {formatRelative(activeRes.updated_at)}
                  </p>
                </div>
                {activeRes.skills.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {activeRes.skills.slice(0, 8).map((sk) => (
                      <span
                        key={sk}
                        className="rounded-md px-2 py-0.5 text-[11px]"
                        style={{ backgroundColor: "var(--bg-main)", border: "1px solid var(--border-color)", color: "var(--text-secondary)" }}
                      >
                        {sk}
                      </span>
                    ))}
                  </div>
                )}
                <div className="flex gap-2 pt-1">
                  <Link to="/resumes" className="btn-secondary btn-sm flex-1">Replace Resume</Link>
                  <Link to={`/resumes?view=${activeRes.id}`} className="btn-pink btn-sm flex-1">View Resume</Link>
                </div>
              </div>
            )}
          </div>

          {/* Skills to Improve Card */}
          <div className="card p-4 space-y-2.5">
            <h2 className="card-title flex items-center gap-1.5">
              <Sparkles className="w-4 h-4" style={{ color: "var(--status-ai-text)" }} /> Skills to Improve
            </h2>
            {missingSkills.length === 0 ? (
              <p className="meta-text">
                {activeRes
                  ? "No recurring missing skills detected across your current matched jobs."
                  : "Upload a resume to see skills missing from your target roles."}
              </p>
            ) : (
              <div className="space-y-1.5">
                {missingSkills.map((s) => (
                  <div key={s.skill} className="flex items-center justify-between text-[12.5px] py-1 divider-b last:border-0">
                    <span className="capitalize font-medium">{s.skill}</span>
                    <span className="meta-text font-mono">{s.job_count} role{s.job_count === 1 ? "" : "s"}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Row 3: Recent Application Activity */}
      <section className="card p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="section-title">Recent Application Activity</h2>
          <Link to="/applications" className="text-[12px] font-medium hover:underline" style={{ color: "var(--pink-accent)" }}>
            View all →
          </Link>
        </div>
        {recentApps.length === 0 ? (
          <div className="py-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Briefcase className="w-5 h-5" style={{ color: "var(--text-muted)" }} />
              <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
                You haven&apos;t applied to any jobs yet. Shortlist a verified match to prepare a personalized email.
              </p>
            </div>
            <Link to="/discover" className="btn-secondary btn-sm shrink-0">Discover Jobs</Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead>
                <tr className="divider-b text-left text-[12px]" style={{ color: "var(--text-muted)" }}>
                  <th className="py-2 pr-3 font-medium">Company</th>
                  <th className="py-2 pr-3 font-medium">Role</th>
                  <th className="py-2 pr-3 font-medium">Updated</th>
                  <th className="py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {recentApps.map((a) => (
                  <tr key={a.id} className="divider-b last:border-0">
                    <td className="py-2.5 pr-3 font-medium">{a.company}</td>
                    <td className="py-2.5 pr-3">{a.job_title}</td>
                    <td className="py-2.5 pr-3 meta-text">{new Date(a.updated_at).toLocaleDateString()}</td>
                    <td className="py-2.5">
                      <StatusBadge status={a.is_dry_run ? "draft_ready" : a.status} />
                      {a.is_dry_run && <span className="ml-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>(dry-run)</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
