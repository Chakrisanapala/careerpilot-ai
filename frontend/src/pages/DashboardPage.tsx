import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, Compass, FileText, Mail, ShieldAlert, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";

const BAR_COLORS: Record<string, string> = {
  high_confidence: "#10b981",
  needs_manual_verification: "#0ea5e9",
  unverified: "#94a3b8",
  suspicious: "#f59e0b",
  high_risk: "#f43f5e",
};

export const DashboardPage: React.FC = () => {
  const [data, setData] = useState<Awaited<ReturnType<typeof api.dashboard>> | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .dashboard()
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingBlock rows={6} />;
  if (error) return <ErrorBanner message={error} />;
  if (!data) return null;

  const k = data.kpis;
  const ml = data.ml_status as { dataset_present?: boolean; model_trained?: boolean; instructions?: string | null };

  const cards = [
    { label: "Discovered Jobs", value: k.total_jobs ?? 0, sub: `${k.active_jobs ?? 0} active`, icon: Compass, to: "/discover" },
    { label: "High Confidence", value: k.verified_jobs ?? 0, sub: "Corroborated roles", icon: ShieldCheck, to: "/verified" },
    { label: "Suspicious / High Risk", value: k.suspicious_and_high_risk ?? 0, sub: `${k.unverified_or_manual ?? 0} unverified/manual`, icon: ShieldAlert, to: "/suspicious" },
    { label: "Resumes Uploaded", value: k.resumes_uploaded ?? 0, sub: "PDF & DOCX parsed", icon: FileText, to: "/resumes" },
    { label: "Applications Tracked", value: k.total_applications ?? 0, sub: `${k.approved_queue_count ?? 0} approved · ${k.emails_sent ?? 0} sent`, icon: Mail, to: "/tracker" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Live database metrics across discovery, fraud checks, resume matching, and applications.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/resumes" className="btn-secondary">Upload Resume</Link>
          <Link to="/discover" className="btn-primary">
            <Compass className="w-4 h-4" />
            Discover Jobs
          </Link>
        </div>
      </div>

      {!ml.model_trained && (
        <div className="rounded-xl border border-amber-200 dark:border-amber-900/80 bg-amber-50/80 dark:bg-amber-950/30 p-4 text-sm text-amber-900 dark:text-amber-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <span className="font-semibold">ML Baseline Not Trained Yet:</span> Rule-based, DNS/MX, URL, and impersonation verification are active. Place the real EMSCAD CSV in <code className="font-mono text-xs bg-amber-100 dark:bg-amber-900/50 px-1.5 py-0.5 rounded">data/datasets/fake_job_postings.csv</code> to train XGBoost & scikit-learn models.
          </div>
          <Link to="/analytics" className="text-xs font-semibold underline whitespace-nowrap">View ML Status</Link>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {cards.map(({ label, value, sub, icon: Icon, to }) => (
          <Link key={label} to={to} className="card p-4 hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors">
            <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
              <span className="text-xs font-medium">{label}</span>
              <Icon className="w-4 h-4" />
            </div>
            <p className="text-2xl font-bold mt-2 font-mono">{value}</p>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{sub}</p>
          </Link>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card p-5 lg:col-span-1">
          <h2 className="text-sm font-semibold mb-4">Trust Classification Distribution</h2>
          {data.trust_distribution.every((d) => d.count === 0) ? (
            <p className="text-sm text-slate-500 dark:text-slate-400 py-10 text-center">
              No evaluated jobs yet. Run live discovery to populate real classifications.
            </p>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.trust_distribution} layout="vertical" margin={{ left: 16, right: 16 }}>
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={115} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[0, 6, 6, 0]}>
                    {data.trust_distribution.map((entry) => (
                      <Cell key={entry.key} fill={BAR_COLORS[entry.key] || "#6366f1"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Recently Discovered Jobs</h2>
            <Link to="/discover" className="text-xs font-medium text-indigo-600 dark:text-indigo-400 inline-flex items-center gap-1 hover:underline">
              Explore all <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          {data.recent_jobs.length === 0 ? (
            <EmptyState
              icon={<Compass className="w-6 h-6" />}
              title="No jobs discovered yet"
              description="Start a real internet-connected discovery run using public keyless APIs (Remotive, Arbeitnow, RemoteOK) or your configured India job APIs."
              action={<Link to="/discover" className="btn-primary">Open Discover Jobs</Link>}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="py-2 pr-3 font-medium">Role & Company</th>
                    <th className="py-2 px-3 font-medium">Location</th>
                    <th className="py-2 px-3 font-medium">Source</th>
                    <th className="py-2 pl-3 font-medium text-right">Trust</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.recent_jobs.map((job) => (
                    <tr key={job.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 pr-3">
                        <Link to={`/jobs/${job.id}`} className="font-medium text-slate-900 dark:text-slate-100 hover:text-indigo-600 dark:hover:text-indigo-400">
                          {job.title}
                        </Link>
                        <p className="text-xs text-slate-500">{job.company}</p>
                      </td>
                      <td className="py-2.5 px-3 text-xs text-slate-600 dark:text-slate-400">{job.location}</td>
                      <td className="py-2.5 px-3 text-xs font-mono text-slate-500">{job.source_name}</td>
                      <td className="py-2.5 pl-3 text-right">
                        <TrustBadge classification={job.classification} score={job.trust_score} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {data.recent_discovery_runs.length > 0 && (
        <div className="card p-5">
          <h2 className="text-sm font-semibold mb-3">Recent Discovery Runs</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <th className="py-2 pr-3 font-medium">Query</th>
                  <th className="py-2 px-3 font-medium">Status</th>
                  <th className="py-2 px-3 font-medium">Found</th>
                  <th className="py-2 px-3 font-medium">Added</th>
                  <th className="py-2 px-3 font-medium">Duplicates</th>
                  <th className="py-2 pl-3 font-medium text-right">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.recent_discovery_runs.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-3 font-medium">{r.query}</td>
                    <td className="py-2 px-3 capitalize">{r.status.replace(/_/g, " ")}</td>
                    <td className="py-2 px-3 font-mono">{r.jobs_found}</td>
                    <td className="py-2 px-3 font-mono text-emerald-600 dark:text-emerald-400">{r.jobs_added}</td>
                    <td className="py-2 px-3 font-mono text-slate-500">{r.duplicates_skipped}</td>
                    <td className="py-2 pl-3 text-right text-slate-500">{new Date(r.started_at).toLocaleString()}</td>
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
