import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Bookmark, Compass, MailCheck, MessageSquare, ShieldAlert, ShieldCheck, Sparkles } from "lucide-react";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { AIBadge, TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";

function getGreeting(fullName: string): string {
  const hr = new Date().getHours();
  const part = hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
  const first = (fullName || "").trim().split(/\s+/)[0];
  return first ? `${part}, ${first}!` : `${part}!`;
}

const CHART_COLORS = ["#B84468", "#8B6CC1", "#2C9A6E", "#4C78C4", "#D9A441", "#E59DB1"];

export const OverviewPage: React.FC = () => {
  const [brief, setBrief] = useState<Awaited<ReturnType<typeof api.careerBrief>> | null>(null);
  const [profile, setProfile] = useState<Record<string, unknown>>({});
  const [skills, setSkills] = useState<Record<string, unknown> | null>(null);
  const [savedIds, setSavedIds] = useState<number[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api.careerBrief(),
      api.getProfile(),
      api.savedJobs(),
      api.skillGaps().catch(() => null),
    ])
      .then(([b, p, s, sg]) => {
        setBrief(b);
        setProfile(p);
        setSavedIds(s.ids);
        setSkills(sg);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const toggleSave = async (jobId: number) => {
    const isSaved = savedIds.includes(jobId);
    const res = await api.setSavedJob(jobId, !isSaved);
    setSavedIds(res.ids);
  };

  if (loading) return <LoadingBlock rows={5} />;
  if (error) return <ErrorBanner message={error} />;
  if (!brief) return null;

  const m = brief.metrics;
  const statCards = [
    {
      label: "Jobs Discovered",
      value: m.total_jobs,
      sub: m.newly_discovered_24h > 0 ? `+${m.newly_discovered_24h} in 24h` : "Live database",
      icon: Compass,
      bg: "#FFF0F4",
      iconBg: "#F5E1E6",
      iconColor: "#B84468",
      to: "/discover",
    },
    {
      label: "High Confidence Opportunities",
      value: m.high_confidence,
      sub: "Corroborated evidence",
      icon: ShieldCheck,
      bg: "#F0FAF5",
      iconBg: "#E0F4E9",
      iconColor: "#176B45",
      to: "/scamshield",
    },
    {
      label: "Applications Sent",
      value: brief.funnel.find((f) => f.stage === "Applied")?.count ?? 0,
      sub: `${m.pending_applications} in queue`,
      icon: MailCheck,
      bg: "#F0F5FF",
      iconBg: "#E0EAFF",
      iconColor: "#315EA8",
      to: "/applications",
    },
    {
      label: "Responses Received",
      value: m.recruiter_replies,
      sub: `${m.interviews_scheduled} interviews`,
      icon: MessageSquare,
      bg: "#F5F1FE",
      iconBg: "#EAE1FC",
      iconColor: "#6941A5",
      to: "/inbox",
    },
  ];

  const nonZeroFunnel = brief.funnel.filter((f) => f.count > 0);
  const topMissingSkills = ((skills?.missing_skill_priorities as { skill: string; job_count: number; priority: string }[]) || []).slice(0, 5);

  return (
    <div className="space-y-4">
      {/* Compact Soft Blush Welcome Banner */}
      <div
        className="rounded-[12px] px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        style={{
          backgroundColor: "var(--bg-secondary)",
          border: "1px solid var(--pink-primary)",
        }}
      >
        <div className="space-y-0.5">
          <h1 className="page-title">{getGreeting(String(profile.name || ""))}</h1>
          <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Here is your job search overview. {brief.summary_lines[0]}
          </p>
          <div className="flex flex-wrap gap-2 pt-2">
            <Link to={brief.next_action.to} className="btn-primary btn-sm">
              {brief.next_action.label} <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link to="/discover" className="btn-secondary btn-sm">Discover Jobs</Link>
            {!profile.onboarding_completed && (
              <Link to="/onboarding" className="btn-pink btn-sm">Setup Profile</Link>
            )}
          </div>
        </div>
        {/* Subtle delicate blush & charcoal line graphic */}
        <svg width="168" height="68" viewBox="0 0 168 68" fill="none" aria-hidden="true" className="hidden md:block shrink-0">
          <path d="M8 54C38 52 60 22 98 22C122 22 138 14 152 10" stroke="#B84468" strokeOpacity="0.28" strokeWidth="1.5" strokeDasharray="4 4" />
          <circle cx="8" cy="54" r="3" fill="#B84468" fillOpacity="0.4" />
          <circle cx="76" cy="29" r="2.5" fill="#176B45" fillOpacity="0.5" />
          <circle cx="122" cy="19" r="2.5" fill="#6941A5" fillOpacity="0.45" />
          <path d="M161 6L137 16L146 20L156 12L148 22L152 31L161 6Z" fill="#182421" fillOpacity="0.88" />
        </svg>
      </div>

      {/* 4 Compact Soft-Pastel Statistics Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {statCards.map(({ label, value, sub, icon: Icon, bg, iconBg, iconColor, to }) => (
          <Link
            key={label}
            to={to}
            className="rounded-[12px] p-4 transition-all duration-150 hover:-translate-y-0.5 border"
            style={{
              backgroundColor: "var(--bg-card)",
              borderColor: "var(--border-color)",
            }}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <p className="text-[12px] font-medium" style={{ color: "var(--text-secondary)" }}>{label}</p>
                <p className="stat-number">{value}</p>
                <p className="meta-text">{sub}</p>
              </div>
              <div
                className="w-9 h-9 rounded-[10px] flex items-center justify-center shrink-0"
                style={{ backgroundColor: iconBg, color: iconColor }}
                data-pastel={bg}
              >
                <Icon className="w-[17px] h-[17px]" />
              </div>
            </div>
          </Link>
        ))}
      </div>

      {/* Charts Row: Application Activity + Status Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="card p-4 lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="section-title">Application Pipeline Activity</h2>
            <span className="meta-text">Live database counts</span>
          </div>
          {brief.funnel.every((f) => f.count === 0) ? (
            <p className="text-[13px] py-10 text-center" style={{ color: "var(--text-muted)" }}>
              No pipeline records yet. Run Discover Jobs to populate live activity.
            </p>
          ) : (
            <div className="h-[210px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={brief.funnel} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <XAxis dataKey="stage" tick={{ fontSize: 11, fill: "#68716E" }} axisLine={false} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#68716E" }} axisLine={false} tickLine={false} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={38}>
                    {brief.funnel.map((e, i) => (
                      <Cell key={e.stage} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card p-4 lg:col-span-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="section-title">Status Distribution</h2>
            <Link to="/analytics" className="text-[12px] font-medium hover:underline" style={{ color: "var(--pink-accent)" }}>
              Full analytics →
            </Link>
          </div>
          {nonZeroFunnel.length === 0 ? (
            <p className="text-[13px] py-10 text-center" style={{ color: "var(--text-muted)" }}>
              Distribution appears once jobs or applications exist.
            </p>
          ) : (
            <div className="h-[210px] flex items-center">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={nonZeroFunnel} dataKey="count" nameKey="stage" innerRadius={48} outerRadius={78} paddingAngle={2}>
                    {nonZeroFunnel.map((e, i) => (
                      <Cell key={e.stage} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Bottom Grid: Opportunities + Side Panels */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="card p-4 lg:col-span-8 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <h2 className="section-title">Recommended Opportunities</h2>
              <AIBadge label="CARE ranked" />
            </div>
            <Link to="/discover" className="text-[12px] font-medium hover:underline" style={{ color: "var(--pink-accent)" }}>
              View all →
            </Link>
          </div>

          {brief.best_opportunities.length === 0 ? (
            <EmptyState
              icon={<Compass className="w-5 h-5" />}
              title="No opportunities discovered yet"
              description="Open Discover Jobs to pull live openings from public job boards or configured India APIs."
              action={<Link to="/discover" className="btn-primary btn-sm">Start Discovery</Link>}
            />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {brief.best_opportunities.map((j) => {
                const initials = j.company.split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "CO";
                const saved = savedIds.includes(j.id);
                return (
                  <div key={j.id} className="card card-hover p-3.5 space-y-2.5">
                    <div className="flex items-start gap-2.5">
                      <div
                        className="w-8 h-8 rounded-[8px] text-[11px] font-semibold flex items-center justify-center shrink-0"
                        style={{ backgroundColor: "var(--pink-secondary)", color: "var(--pink-accent)" }}
                      >
                        {initials}
                      </div>
                      <div className="min-w-0 flex-1">
                        <Link to={`/jobs/${j.id}`} className="card-title line-clamp-1 hover:underline">{j.title}</Link>
                        <p className="meta-text truncate">{j.company} · {j.location}</p>
                      </div>
                      <button
                        onClick={() => toggleSave(j.id)}
                        className="p-1 rounded hover:bg-[var(--pink-hover)]"
                        style={{ color: saved ? "var(--pink-accent)" : "var(--text-muted)" }}
                        aria-label="Save opportunity"
                      >
                        <Bookmark className={`w-4 h-4 ${saved ? "fill-current" : ""}`} />
                      </button>
                    </div>
                    <div className="flex items-center justify-between text-[12px]">
                      <TrustBadge classification={j.care_tier === "blocked" ? "high_risk" : j.care_tier === "top_pick" ? "high_confidence" : "needs_manual_verification"} />
                      <span className="font-mono font-semibold" style={{ color: "var(--text-primary)" }}>
                        CARE {j.care_score ?? "—"}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="lg:col-span-4 space-y-4">
          <div className="card p-4 space-y-2.5">
            <h2 className="card-title flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4" style={{ color: "var(--status-risk-text)" }} /> ScamShield Alerts
            </h2>
            <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
              {m.suspicious_blocked > 0
                ? `${m.suspicious_blocked} suspicious or high-risk posting(s) flagged for manual review.`
                : "No suspicious postings flagged in your database."}
            </p>
            <Link to="/scamshield" className="text-[12px] font-medium hover:underline inline-block" style={{ color: "var(--pink-accent)" }}>
              Open ScamShield →
            </Link>
          </div>

          <div className="card p-4 space-y-2.5">
            <h2 className="card-title flex items-center gap-1.5">
              <Sparkles className="w-4 h-4" style={{ color: "var(--status-ai-text)" }} /> Skill Insights
            </h2>
            {topMissingSkills.length === 0 ? (
              <p className="meta-text">Upload a resume and discover jobs to rank missing skills.</p>
            ) : (
              <div className="space-y-1.5 text-[12px]">
                {topMissingSkills.map((s) => (
                  <div key={s.skill} className="flex justify-between divider-b pb-1 last:border-0">
                    <span className="capitalize font-medium">{s.skill}</span>
                    <span className="font-mono" style={{ color: "var(--text-muted)" }}>{s.job_count} jobs</span>
                  </div>
                ))}
              </div>
            )}
            <Link to="/skills" className="text-[12px] font-medium hover:underline inline-block" style={{ color: "var(--pink-accent)" }}>
              Skill Gap Analysis →
            </Link>
          </div>

          <div className="card p-4 space-y-2">
            <h2 className="card-title">Upcoming Deadlines</h2>
            {brief.upcoming_deadlines.length === 0 ? (
              <p className="meta-text">No deadlines within 14 days recorded.</p>
            ) : (
              brief.upcoming_deadlines.map((d) => (
                <Link key={d.id} to={`/jobs/${d.id}`} className="block text-[12px] rounded-lg px-2 py-1.5 hover:bg-[var(--pink-hover)]">
                  <p className="font-medium truncate">{d.title}</p>
                  <p className="meta-text">{d.company} · {d.expires_at ? new Date(d.expires_at).toLocaleDateString() : ""}</p>
                </Link>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
