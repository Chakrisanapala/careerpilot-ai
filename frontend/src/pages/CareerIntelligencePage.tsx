import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BrainCircuit, Building2, Ghost, Inbox, Radar, RefreshCw, Sparkles, Target } from "lucide-react";
import { api } from "../api/client";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";

type Tab = "care" | "dna" | "skills" | "ghost" | "hidden" | "inbox" | "agents";

export const CareerIntelligencePage: React.FC<{ defaultTab?: Tab }> = ({ defaultTab = "care" }) => {
  const [tab, setTab] = useState<Tab>(defaultTab);
  useEffect(() => { setTab(defaultTab); }, [defaultTab]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [care, setCare] = useState<Awaited<ReturnType<typeof api.careRankings>> | null>(null);
  const [companies, setCompanies] = useState<Record<string, unknown>[]>([]);
  const [skills, setSkills] = useState<Record<string, unknown> | null>(null);
  const [ghosts, setGhosts] = useState<Record<string, unknown>[]>([]);
  const [inbox, setInbox] = useState<Record<string, unknown>[]>([]);
  const [traces, setTraces] = useState<Record<string, unknown>[]>([]);
  const [hiddenUrl, setHiddenUrl] = useState("");
  const [hiddenFeed, setHiddenFeed] = useState("");
  const [hiddenResult, setHiddenResult] = useState<Record<string, unknown> | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [c, d, s, g, i, t] = await Promise.all([
        api.careRankings(),
        api.companyDna(),
        api.skillGaps(),
        api.ghostJobs(),
        api.smartInbox(),
        api.agentTraces(),
      ]);
      setCare(c);
      setCompanies(d.items);
      setSkills(s);
      setGhosts(g.items);
      setInbox(i.items);
      setTraces(t);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const act = async (label: string, fn: () => Promise<void>) => {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await fn();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  const tabs: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: "care", label: "CARE Ranking", icon: <Target className="w-3.5 h-3.5" /> },
    { id: "dna", label: "Recruitment DNA", icon: <Building2 className="w-3.5 h-3.5" /> },
    { id: "skills", label: "Skill Gaps", icon: <Sparkles className="w-3.5 h-3.5" /> },
    { id: "ghost", label: "Ghost Detector", icon: <Ghost className="w-3.5 h-3.5" /> },
    { id: "hidden", label: "Hidden Opps", icon: <Radar className="w-3.5 h-3.5" /> },
    { id: "inbox", label: "Smart Inbox", icon: <Inbox className="w-3.5 h-3.5" /> },
    { id: "agents", label: "Agent Trace", icon: <BrainCircuit className="w-3.5 h-3.5" /> },
  ];

  const topSkills = ((skills?.top_market_skills as { skill: string; job_count: number; candidate_has: boolean }[]) || []).slice(0, 12);
  const missingPriorities = (skills?.missing_skill_priorities as { skill: string; job_count: number; demand_pct: number; priority: string }[]) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-[20px] font-semibold tracking-tight">Career Intelligence Hub</h1>
          <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
            CARE ranking, Recruitment DNA, Skill Gaps, Ghost Job risk, Hidden Opportunities, Smart Inbox, and Multi-Agent traces.
          </p>
        </div>
        <button onClick={loadAll} className="btn-secondary text-xs">
          <RefreshCw className="w-3.5 h-3.5" /> Refresh Intelligence
        </button>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-2.5 text-sm text-emerald-800 dark:text-emerald-200">
          {notice}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 border-b border-[#EDE4E7] dark:border-[#322A2E] pb-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              tab === t.id
                ? "bg-[#182421] text-white"
                : "text-[#52605B] dark:text-[#9A8F94] hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            {t.icon} {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingBlock rows={5} />
      ) : (
        <>
          {tab === "care" && care && (
            <div className="space-y-4">
              <div className="card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <div>
                  <p className="font-semibold text-slate-800 dark:text-[#F7F2F4]">CARE Heuristic Ranking (30% Auth · 25% Resume · 15% Fresh · 10% Contact · 10% Elig · 10% Pref)</p>
                  <p className="text-[#68716E] mt-0.5">{care.calibration_note}</p>
                </div>
                <button
                  disabled={!!busy}
                  onClick={() => act("care", async () => { const r = await api.recomputeCare(); setNotice(`Recomputed CARE scores for ${r.recomputed} job(s).`); await loadAll(); })}
                  className="btn-primary text-xs whitespace-nowrap"
                >
                  Recompute CARE
                </button>
              </div>
              <div className="card p-4 text-xs bg-[#FFF5F7] dark:bg-[#1E1A1D]">
                <strong>Outcome Feedback Learning:</strong> {String((care.feedback_status as Record<string, unknown>).note || "")}
              </div>
              <div className="card overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
                    <tr>
                      <th className="text-left px-4 py-2.5">Role & Company</th>
                      <th className="text-left px-4 py-2.5">CARE Score</th>
                      <th className="text-left px-4 py-2.5">Tier</th>
                      <th className="text-left px-4 py-2.5">Recommendation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427]">
                    {care.items.length === 0 ? (
                      <tr><td colSpan={4} className="px-4 py-8 text-center text-[#68716E]">No ranked jobs yet. Discover jobs to evaluate CARE scores.</td></tr>
                    ) : care.items.map((item) => (
                      <tr key={String(item.job_id)}>
                        <td className="px-4 py-2.5">
                          <Link to={`/jobs/${item.job_id}`} className="font-medium hover:text-[#B84468]">{String(item.title)}</Link>
                          <p className="text-[#68716E]">{String(item.company)} · {String(item.location)}</p>
                        </td>
                        <td className="px-4 py-2.5 font-mono font-bold">{item.care_score !== null ? Number(item.care_score).toFixed(1) : "—"}</td>
                        <td className="px-4 py-2.5 capitalize">{String(item.care_tier || "unranked").replace(/_/g, " ")}</td>
                        <td className="px-4 py-2.5 capitalize">{String(item.care_recommendation || "—").replace(/_/g, " ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "dna" && (
            <div className="space-y-4">
              <div className="flex justify-end">
                <button disabled={!!busy} onClick={() => act("dna", async () => { const r = await api.rebuildCompanyDna(); setNotice(`Rebuilt ${r.companies_rebuilt} company profile(s).`); await loadAll(); })} className="btn-secondary text-xs">
                  Rebuild Recruitment DNA
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {companies.length === 0 ? (
                  <p className="text-sm text-[#68716E] col-span-full py-8 text-center card">No company profiles yet.</p>
                ) : companies.map((c) => (
                  <div key={String(c.id)} className="card p-4 text-xs space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-sm">{String(c.display_name)}</h3>
                      <span className="font-mono font-bold text-[#B84468] dark:text-[#E28AA5]">
                        {c.domain_trust_score !== null ? `${c.domain_trust_score}/100` : "n/a"}
                      </span>
                    </div>
                    <p className="text-[#68716E]">Domain: <span className="font-mono">{String(c.official_domain || "Not observed")}</span></p>
                    <p className="text-[#68716E]">Jobs observed: {String(c.jobs_observed)} · Verified emails: {String(c.verified_email_count)} · High risk: {String(c.high_risk_count)} · Bounces: {String(c.delivery_failure_count)}</p>
                    <p className="text-slate-400">Sources: {((c.known_sources as string[]) || []).join(", ")}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "skills" && skills && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="card p-5 space-y-3">
                <h2 className="text-sm font-semibold">Recurring Market Skill Demand ({String(skills.jobs_analyzed)} jobs analyzed)</h2>
                {topSkills.length === 0 ? (
                  <p className="text-xs text-[#68716E] py-8 text-center">{String(skills.note)}</p>
                ) : (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={topSkills} margin={{ bottom: 30 }}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                        <XAxis dataKey="skill" tick={{ fontSize: 10 }} angle={-25} textAnchor="end" interval={0} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Bar dataKey="job_count" fill="#B84468" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
              <div className="card p-5 space-y-3">
                <h2 className="text-sm font-semibold">Missing Skill Learning Priorities</h2>
                {missingPriorities.length === 0 ? (
                  <p className="text-xs text-[#68716E] py-8 text-center">Upload a resume and discover jobs to rank missing skills.</p>
                ) : (
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {missingPriorities.map((m) => (
                      <div key={m.skill} className="flex items-center justify-between text-xs border-b border-[#F0E8EB] dark:border-[#322A2E] py-1.5">
                        <span className="font-medium capitalize">{m.skill}</span>
                        <span className="font-mono text-[#68716E]">{m.job_count} jobs ({m.demand_pct}%) · <strong className="uppercase">{m.priority}</strong></span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "ghost" && (
            <div className="space-y-4">
              <div className="flex justify-end">
                <button disabled={!!busy} onClick={() => act("ghost", async () => { const r = await api.recomputeGhostJobs(); setNotice(`Recomputed ghost risk for ${r.evaluated} job(s).`); await loadAll(); })} className="btn-secondary text-xs">
                  Recompute Ghost Risk
                </button>
              </div>
              <div className="card overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
                    <tr>
                      <th className="text-left px-4 py-2.5">Role & Company</th>
                      <th className="text-left px-4 py-2.5">Risk Score</th>
                      <th className="text-left px-4 py-2.5">Classification</th>
                      <th className="text-left px-4 py-2.5">Reposts</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427]">
                    {ghosts.length === 0 ? (
                      <tr><td colSpan={4} className="px-4 py-8 text-center text-[#68716E]">No vacancies analyzed yet.</td></tr>
                    ) : ghosts.map((g) => (
                      <tr key={String(g.id)}>
                        <td className="px-4 py-2.5">
                          <Link to={`/jobs/${g.id}`} className="font-medium hover:text-[#B84468]">{String(g.title)}</Link>
                          <p className="text-[#68716E]">{String(g.company)} · {String(g.availability_status)}</p>
                        </td>
                        <td className="px-4 py-2.5 font-mono">{g.ghost_score !== null ? Number(g.ghost_score).toFixed(1) : "—"}</td>
                        <td className="px-4 py-2.5 capitalize">{String(g.ghost_classification).replace(/_/g, " ")}</td>
                        <td className="px-4 py-2.5 font-mono">{String(g.repost_count)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "hidden" && (
            <div className="card p-5 space-y-4">
              <h2 className="text-sm font-semibold">Hidden Opportunity Finder (robots.txt & SSRF-protected)</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="label-text">Company Career Page URLs (one per line, JSON-LD)</label>
                  <textarea className="input-field min-h-[80px] font-mono text-xs" value={hiddenUrl} onChange={(e) => setHiddenUrl(e.target.value)} placeholder="https://company.com/careers" />
                </div>
                <div>
                  <label className="label-text">Authorized Public Hiring RSS / Atom Feeds (one per line)</label>
                  <textarea className="input-field min-h-[80px] font-mono text-xs" value={hiddenFeed} onChange={(e) => setHiddenFeed(e.target.value)} placeholder="https://startup.example/jobs.rss" />
                </div>
              </div>
              <button
                disabled={!!busy}
                onClick={() => act("hidden", async () => {
                  const res = await api.scanHiddenOpportunities({
                    career_urls: hiddenUrl.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
                    rss_feeds: hiddenFeed.split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
                  });
                  setHiddenResult(res);
                  await loadAll();
                })}
                className="btn-primary text-xs"
              >
                <Radar className="w-4 h-4" /> Scan Hidden Sources
              </button>
              {hiddenResult && (
                <pre className="text-xs font-mono bg-[#FFF5F7] dark:bg-[#2B1E23] rounded-lg p-3 overflow-x-auto">
                  {JSON.stringify(hiddenResult, null, 2)}
                </pre>
              )}
            </div>
          )}

          {tab === "inbox" && (
            <div className="space-y-4">
              <div className="card p-4 flex items-center justify-between gap-3 text-xs">
                <span>Smart Inbox classifies replies, assessments, interviews, rejections, and bounces. Requires separate <code className="font-mono">gmail.readonly</code> authorization.</span>
                <button
                  disabled={!!busy}
                  onClick={() => act("inbox", async () => {
                    const r = await api.syncSmartInbox();
                    setNotice(`Sync status: ${r.status} ${r.message ? `— ${r.message}` : `(synced ${r.synced ?? 0})`}`);
                    await loadAll();
                  })}
                  className="btn-primary text-xs whitespace-nowrap"
                >
                  Sync Smart Inbox
                </button>
              </div>
              <div className="card overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
                    <tr>
                      <th className="text-left px-4 py-2.5">Sender & Subject</th>
                      <th className="text-left px-4 py-2.5">Classification</th>
                      <th className="text-left px-4 py-2.5">Evidence Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427]">
                    {inbox.length === 0 ? (
                      <tr><td colSpan={3} className="px-4 py-8 text-center text-[#68716E]">No classified replies yet.</td></tr>
                    ) : inbox.map((m) => (
                      <tr key={String(m.id)}>
                        <td className="px-4 py-2.5"><p className="font-mono">{String(m.sender_email)}</p><p className="text-[#68716E]">{String(m.subject)}</p></td>
                        <td className="px-4 py-2.5 capitalize font-medium">{String(m.classification).replace(/_/g, " ")}</td>
                        <td className="px-4 py-2.5 text-[#68716E]">{String(m.evidence_reason)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "agents" && (
            <div className="card overflow-hidden">
              <table className="w-full text-xs">
                <thead className="bg-[#FFF5F7] dark:bg-[#2B1E23] text-[#68716E]">
                  <tr>
                    <th className="text-left px-4 py-2.5">Agent</th>
                    <th className="text-left px-4 py-2.5">Status</th>
                    <th className="text-left px-4 py-2.5">Duration</th>
                    <th className="text-left px-4 py-2.5">Permissions</th>
                    <th className="text-left px-4 py-2.5">Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427] font-mono">
                  {traces.length === 0 ? (
                    <tr><td colSpan={5} className="px-4 py-8 text-center font-sans text-[#68716E]">Run the 10-agent pipeline on any job from Job Details to inspect traceable agent logs.</td></tr>
                  ) : traces.map((t) => (
                    <tr key={String(t.id)}>
                      <td className="px-4 py-2 font-semibold">{String(t.agent_name)}</td>
                      <td className="px-4 py-2">{String(t.status)}</td>
                      <td className="px-4 py-2">{Number(t.duration_ms).toFixed(1)} ms</td>
                      <td className="px-4 py-2 text-[10px] text-[#68716E]">{((t.permissions_used as string[]) || []).join(", ")}</td>
                      <td className="px-4 py-2 text-[10px] text-[#68716E] max-w-xs truncate">{JSON.stringify(t.output_summary)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
};
