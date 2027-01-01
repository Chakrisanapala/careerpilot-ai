import React, { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Bookmark,
  Compass,
  ExternalLink,
  GitCompare,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import { AIBadge, ConfigBadge, TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock, ToastNotice } from "../components/EmptyState";
import type { JobListItem } from "../types";

type DetailTab = "overview" | "passport" | "fit" | "verification" | "company";

export const DiscoverJobsPage: React.FC = () => {
  const [urlParams] = useSearchParams();
  const navigate = useNavigate();

  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [lastUpdated, setLastUpdated] = useState<string>("");
  const [selectedJob, setSelectedJob] = useState<JobListItem | null>(null);
  const [jobDetail, setJobDetail] = useState<Record<string, unknown> | null>(null);
  const [passport, setPassport] = useState<Record<string, unknown> | null>(null);
  const [proof, setProof] = useState<Record<string, unknown> | null>(null);
  const [tab, setTab] = useState<DetailTab>("overview");
  const [mobileDrawer, setMobileDrawer] = useState(false);

  const [savedIds, setSavedIds] = useState<number[]>([]);
  const [compareIds, setCompareIds] = useState<number[]>([]);

  // Compact filters
  const [nlInput, setNlInput] = useState("");
  const [q, setQ] = useState(urlParams.get("q") || "");
  const [location, setLocation] = useState("");
  const [domain, setDomain] = useState("");
  const [jobType, setJobType] = useState("all");
  const [workMode, setWorkMode] = useState("all");
  const [verification, setVerification] = useState("all");
  const [sortBy, setSortBy] = useState("care_score");

  // Discovery Radar
  const [sourcesMeta, setSourcesMeta] = useState<{ id: string; name: string; status: string }[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>(["remotive", "arbeitnow", "remoteok"]);
  const [discovering, setDiscovering] = useState(false);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [radar, setRadar] = useState<Awaited<ReturnType<typeof api.pollDiscoveryRun>> | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  const fetchList = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.listJobs({
        q,
        location,
        domain,
        job_type: jobType,
        work_mode: workMode,
        classification: verification,
        sort_by: sortBy,
        limit: 100,
      });
      setJobs(res.items);
      setTotal(res.total);
      setLastUpdated(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
      if (res.items.length > 0 && (!selectedJob || !res.items.some((x) => x.id === selectedJob.id))) {
        setSelectedJob(res.items[0]);
      }
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    api.getSettings().then((s) => setSourcesMeta(s.job_sources)).catch(() => {});
    api.savedJobs().then((r) => setSavedIds(r.ids)).catch(() => {});
    fetchList();
  }, []);

  useEffect(() => {
    if (!selectedJob) return;
    api.getJob(selectedJob.id).then((d) => setJobDetail(d as unknown as Record<string, unknown>)).catch(() => setJobDetail(null));
    api.opportunityPassport(selectedJob.id).then(setPassport).catch(() => setPassport(null));
    api.proofOfFit(selectedJob.id).then(setProof).catch(() => setProof(null));
  }, [selectedJob?.id]);

  const handleNLParse = async () => {
    if (!nlInput.trim()) return;
    try {
      const res = await api.nlSearch(nlInput.trim());
      const f = res.parsed_filters;
      setQ(String(f.q || ""));
      setDomain(String(f.domain || ""));
      setJobType(String(f.job_type || "all"));
      setWorkMode(String(f.work_mode || "all"));
      if (f.location) setLocation(String(f.location));
      setToast("Filters updated from your search phrase.");
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const handleRefreshDiscovery = async () => {
    setDiscovering(true);
    setError("");
    try {
      const started = await api.startDiscovery({
        query: q || nlInput || "software data intern fresher",
        location: location || "India",
        domain,
        job_type: jobType,
        work_mode: workMode,
        sources: selectedSources,
        max_per_source: 25,
        auto_verify: true,
      });
      setActiveRunId(started.run_id);
      let current: Awaited<ReturnType<typeof api.pollDiscoveryRun>> = started;
      setRadar(current);
      while (current.status === "running") {
        await new Promise((r) => setTimeout(r, 900));
        current = await api.pollDiscoveryRun(started.run_id);
        setRadar(current);
      }
      setToast(`Discovery ${current.status}: +${current.jobs_added} new (${current.duplicates_skipped} duplicates).`);
      await fetchList();
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setDiscovering(false);
      setActiveRunId(null);
    }
  };

  const clearFilters = () => {
    setNlInput("");
    setQ("");
    setLocation("");
    setDomain("");
    setJobType("all");
    setWorkMode("all");
    setVerification("all");
    setSortBy("care_score");
  };

  const toggleSave = async (id: number) => {
    const isSaved = savedIds.includes(id);
    const res = await api.setSavedJob(id, !isSaved);
    setSavedIds(res.ids);
    setToast(!isSaved ? "Saved to your opportunities." : "Removed from saved.");
  };

  const toggleCompare = (id: number) => {
    setCompareIds((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 4 ? [...prev, id] : prev);
  };

  const proofRows = (proof?.rows as { requirement: string; evidence: string; status: string }[]) || [];
  const whyRec = (passport?.why_recommended as string[]) || [];
  const whySusp = (passport?.why_suspicious as string[]) || [];
  const missing = (passport?.could_not_verify as string[]) || [];
  const fa = (jobDetail?.fraud_assessment as { summary?: string; rule_score?: number; evidence?: { severity: string; detail: string }[] } | undefined);
  const dna = (jobDetail?.company_dna as { display_name?: string; official_domain?: string; jobs_observed?: number; verified_email_count?: number; high_risk_count?: number; known_sources?: string[] } | undefined);

  return (
    <div className="space-y-3.5">
      {toast && <ToastNotice message={toast} onDismiss={() => setToast("")} />}

      {/* Compact Top Heading Area */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="page-title">Discover Jobs</h1>
          <p className="meta-text">
            {total} tracked opportunity(ies){lastUpdated ? ` · Last updated ${lastUpdated}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {compareIds.length >= 2 && (
            <button onClick={() => navigate(`/compare?ids=${compareIds.join(",")}`)} className="btn-pink btn-sm">
              <GitCompare className="w-3.5 h-3.5" /> Compare ({compareIds.length})
            </button>
          )}
          <button onClick={handleRefreshDiscovery} disabled={discovering || selectedSources.length === 0} className="btn-primary btn-sm">
            {discovering ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
            {discovering ? "Searching..." : "Refresh Jobs"}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      {/* Compact Aligned Filter Strip */}
      <div className="card p-3 space-y-2.5">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-2">
          <div className="relative md:col-span-4">
            <Search className="w-3.5 h-3.5 absolute left-3 top-3" style={{ color: "var(--text-muted)" }} />
            <input
              className="input-field pl-8"
              style={{ height: 34 }}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && fetchList()}
              placeholder="Search title, skill, company..."
            />
          </div>
          <input
            className="input-field md:col-span-2"
            style={{ height: 34 }}
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="Location"
          />
          <select className="input-field md:col-span-2" style={{ height: 34 }} value={domain} onChange={(e) => setDomain(e.target.value)}>
            <option value="">All domains</option>
            <option>Data & AI</option>
            <option>Software Engineering</option>
            <option>Cybersecurity</option>
            <option>Cloud & DevOps</option>
            <option>Product & Design</option>
            <option>Marketing & Growth</option>
            <option>Finance & Accounting</option>
          </select>
          <select className="input-field md:col-span-2" style={{ height: 34 }} value={workMode} onChange={(e) => setWorkMode(e.target.value)}>
            <option value="all">Remote / Hybrid / Onsite</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">On-site</option>
          </select>
          <select className="input-field md:col-span-2" style={{ height: 34 }} value={jobType} onChange={(e) => setJobType(e.target.value)}>
            <option value="all">Intern / Full-time</option>
            <option value="internship">Internship</option>
            <option value="fresher">Fresher</option>
            <option value="full_time">Full-time</option>
            <option value="contract">Contract</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <select className="input-field w-40" style={{ height: 32, fontSize: 12 }} value={verification} onChange={(e) => setVerification(e.target.value)}>
              <option value="all">All verification</option>
              <option value="high_confidence">Verified</option>
              <option value="needs_manual_verification">Needs verification</option>
              <option value="unverified">Insufficient evidence</option>
              <option value="suspicious,high_risk">Suspicious / High risk</option>
            </select>
            <select className="input-field w-36" style={{ height: 32, fontSize: 12 }} value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="care_score">Sort: CARE Score</option>
              <option value="freshness">Sort: Newest</option>
              <option value="trust_score">Sort: Trust</option>
              <option value="discovered_at">Sort: Discovered</option>
            </select>
            <div className="hidden xl:flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" style={{ color: "var(--pink-accent)" }} />
              <input
                className="input-field w-64"
                style={{ height: 32, fontSize: 12 }}
                value={nlInput}
                onChange={(e) => setNlInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleNLParse()}
                placeholder="Natural language: paid remote data intern..."
              />
              <button onClick={handleNLParse} className="btn-ghost btn-sm">Parse</button>
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <button onClick={clearFilters} className="btn-ghost btn-sm"><RotateCcw className="w-3.5 h-3.5" /> Clear filters</button>
            <button onClick={fetchList} className="btn-secondary btn-sm">Apply</button>
          </div>
        </div>

        {/* Compact Source Selector Pills */}
        {sourcesMeta.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1" style={{ borderTop: "1px solid var(--divider-color)" }}>
            {sourcesMeta.map((s) => {
              const active = selectedSources.includes(s.id);
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setSelectedSources((prev) => prev.includes(s.id) ? prev.filter((x) => x !== s.id) : [...prev, s.id])}
                  className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium transition-colors"
                  style={{
                    backgroundColor: active ? "var(--pink-active)" : "var(--bg-main)",
                    color: active ? "var(--text-primary)" : "var(--text-muted)",
                    border: `1px solid ${active ? "var(--pink-border-active)" : "var(--border-color)"}`,
                  }}
                >
                  {s.name.split(" (")[0]}
                  <ConfigBadge status={s.status} />
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Live Radar Bar (shown only while searching or right after search) */}
      {(discovering || radar) && (
        <div className="card-blush px-4 py-3 flex flex-wrap items-center gap-3 text-[12px]">
          <svg viewBox="0 0 40 40" className="w-9 h-9 shrink-0">
            <circle cx="20" cy="20" r="16" fill="none" stroke="#B84468" strokeOpacity="0.25" strokeWidth="1.2" />
            <circle cx="20" cy="20" r="9" fill="none" stroke="#B84468" strokeOpacity="0.25" strokeWidth="1.2" />
            {discovering && <line x1="20" y1="20" x2="20" y2="4" stroke="#B84468" strokeWidth="1.8" className="animate-radar" />}
            <circle cx="20" cy="20" r="2.2" fill="#182421" />
          </svg>
          <div className="flex-1 min-w-[200px] space-y-1">
            <p className="font-semibold">
              Discovery Radar — {radar?.status.replace(/_/g, " ")} ({radar?.progress_pct ?? 0}%) · Found {radar?.jobs_found ?? 0} · Added {radar?.jobs_added ?? 0} · Dupes {radar?.duplicates_skipped ?? 0}
            </p>
            <div className="h-1.5 rounded-full bg-white overflow-hidden">
              <div className="h-full transition-all duration-300" style={{ width: `${Math.max(radar?.progress_pct ?? 8, 8)}%`, backgroundColor: "var(--pink-accent)" }} />
            </div>
          </div>
          {discovering && activeRunId ? (
            <button onClick={() => api.cancelDiscoveryRun(activeRunId)} className="btn-danger btn-sm">Cancel</button>
          ) : (
            <button onClick={() => setRadar(null)} className="btn-secondary btn-sm">Dismiss</button>
          )}
        </div>
      )}

      {/* Flagship 45% / 55% Independent-Scroll Split-Screen */}
      {loading ? (
        <LoadingBlock rows={6} />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Compass className="w-5 h-5" />}
          title="No jobs match your filters"
          description="Click Refresh Jobs to discover live opportunities from public boards or clear your active filters."
          action={<button onClick={handleRefreshDiscovery} className="btn-primary btn-sm">Refresh Jobs</button>}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* LEFT PANEL (~45% -> 5/12) */}
          <div className="lg:col-span-5 space-y-2 lg:max-h-[calc(100vh-225px)] lg:overflow-y-auto lg:pr-1">
            {jobs.map((j) => {
              const active = selectedJob?.id === j.id;
              const isSaved = savedIds.includes(j.id);
              const isCmp = compareIds.includes(j.id);
              const initials = j.company.split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "CO";
              return (
                <div
                  key={j.id}
                  onClick={() => { setSelectedJob(j); setMobileDrawer(true); }}
                  className="rounded-[12px] p-3.5 cursor-pointer transition-all duration-150 space-y-2"
                  style={{
                    backgroundColor: active ? "var(--pink-hover)" : "var(--bg-card)",
                    border: `1px solid ${active ? "var(--pink-border-active)" : "var(--border-color)"}`,
                  }}
                >
                  <div className="flex items-start gap-2.5">
                    <div
                      className="w-8 h-8 rounded-[8px] text-[11px] font-semibold flex items-center justify-center shrink-0"
                      style={{
                        backgroundColor: active ? "var(--pink-primary)" : "var(--bg-secondary)",
                        color: "var(--pink-accent)",
                      }}
                    >
                      {initials}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-[14px] font-semibold leading-snug line-clamp-1">{j.title}</p>
                      <p className="meta-text truncate">{j.company} · {j.location}</p>
                    </div>
                    <button
                      onClick={(e) => { e.stopPropagation(); toggleSave(j.id); }}
                      className="p-1 rounded hover:bg-[var(--pink-secondary)]"
                      style={{ color: isSaved ? "var(--pink-accent)" : "var(--text-muted)" }}
                      aria-label="Save job"
                    >
                      <Bookmark className={`w-4 h-4 ${isSaved ? "fill-current" : ""}`} />
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <TrustBadge classification={j.classification} />
                    <span className="rounded-full px-2 py-0.5 capitalize" style={{ backgroundColor: "var(--bg-main)", color: "var(--text-secondary)", border: "1px solid var(--divider-color)" }}>
                      {j.work_mode}
                    </span>
                    <span className="rounded-full px-2 py-0.5 capitalize" style={{ backgroundColor: "var(--bg-main)", color: "var(--text-secondary)", border: "1px solid var(--divider-color)" }}>
                      {j.job_type.replace(/_/g, " ")}
                    </span>
                    <span className="ml-auto font-mono font-semibold text-[12px]" style={{ color: "var(--text-primary)" }}>
                      CARE {j.care_score ?? "—"}
                    </span>
                  </div>

                  {j.skills.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1 text-[11px]">
                      {j.skills.slice(0, 3).map((sk) => (
                        <span key={sk} className="rounded px-1.5 py-0.5" style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-secondary)" }}>
                          {sk}
                        </span>
                      ))}
                      <button
                        onClick={(e) => { e.stopPropagation(); toggleCompare(j.id); }}
                        className="ml-auto text-[11px] font-medium hover:underline"
                        style={{ color: isCmp ? "var(--pink-accent)" : "var(--text-muted)" }}
                      >
                        {isCmp ? "✓ Comparing" : "+ Compare"}
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* RIGHT PANEL (~55% -> 7/12) — Independent Scroll Details with 5 Tabs */}
          <div className={`lg:col-span-7 card p-5 space-y-4 lg:sticky lg:top-[76px] lg:max-h-[calc(100vh-225px)] lg:overflow-y-auto ${mobileDrawer ? "block" : "hidden lg:block"}`}>
            {!selectedJob ? (
              <p className="text-[13px] py-16 text-center" style={{ color: "var(--text-muted)" }}>
                Select an opportunity from the list to inspect details and verification evidence.
              </p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3 pb-3" style={{ borderBottom: "1px solid var(--divider-color)" }}>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h2 className="section-title text-[17px]">{selectedJob.title}</h2>
                      {(selectedJob.care_score ?? 0) >= 75 && <AIBadge label="Top Match" />}
                    </div>
                    <p className="meta-text mt-0.5">
                      {selectedJob.company} · {selectedJob.location} · Source: <span className="font-mono">{selectedJob.source_name}</span>
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <a href={selectedJob.apply_url || selectedJob.source_url} target="_blank" rel="noreferrer" className="btn-secondary btn-sm">
                      Official link <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                    <Link to={`/queue?jobId=${selectedJob.id}`} className="btn-primary btn-sm">
                      Review Application
                    </Link>
                  </div>
                </div>

                {/* 5 Organized Tabs */}
                <div className="flex flex-wrap gap-1 pb-2" style={{ borderBottom: "1px solid var(--divider-color)" }}>
                  {([
                    ["overview", "Overview"],
                    ["passport", "Opportunity Passport"],
                    ["fit", "Proof of Fit"],
                    ["verification", "Verification"],
                    ["company", "Company Details"],
                  ] as [DetailTab, string][]).map(([k, lbl]) => (
                    <button
                      key={k}
                      onClick={() => setTab(k)}
                      className="px-3 py-1.5 rounded-[8px] text-[12px] font-medium transition-colors"
                      style={{
                        backgroundColor: tab === k ? "var(--pink-active)" : "transparent",
                        color: tab === k ? "var(--text-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>

                {tab === "overview" && (
                  <div className="space-y-3 text-[13px]">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-[12px]">
                      {[
                        ["CARE Score", selectedJob.care_score !== null ? `${selectedJob.care_score}/100` : "—"],
                        ["Work Mode", selectedJob.work_mode],
                        ["Compensation", selectedJob.salary_text || "Not disclosed"],
                        ["Method", selectedJob.best_email ? "Email / Portal" : "Official Portal"],
                      ].map(([k, v]) => (
                        <div key={String(k)} className="rounded-[9px] p-2.5" style={{ backgroundColor: "var(--bg-main)", border: "1px solid var(--divider-color)" }}>
                          <p className="meta-text text-[11px]">{k}</p>
                          <p className="font-semibold capitalize mt-0.5 truncate">{v}</p>
                        </div>
                      ))}
                    </div>
                    <div className="whitespace-pre-wrap leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {String(jobDetail?.description_text || "No description provided by source.")}
                    </div>
                    {selectedJob.skills.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-2">
                        {selectedJob.skills.map((s) => (
                          <span key={s} className="rounded-full px-2.5 py-0.5 text-[12px]" style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-primary)" }}>
                            {s}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {tab === "passport" && (
                  <div className="space-y-2.5 text-[12.5px]">
                    {whyRec.length > 0 && (
                      <div className="rounded-[10px] p-3 space-y-1" style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}>
                        <p className="font-semibold">Why recommended</p>
                        {whyRec.map((r, i) => <p key={i}>• {r}</p>)}
                      </div>
                    )}
                    {whySusp.length > 0 && (
                      <div className="rounded-[10px] p-3 space-y-1" style={{ backgroundColor: "var(--status-risk-bg)", color: "var(--status-risk-text)" }}>
                        <p className="font-semibold flex items-center gap-1"><ShieldAlert className="w-3.5 h-3.5" /> Why suspicious</p>
                        {whySusp.map((r, i) => <p key={i}>• {r}</p>)}
                      </div>
                    )}
                    <div className="rounded-[10px] p-3 space-y-1" style={{ backgroundColor: "var(--bg-main)", border: "1px solid var(--border-color)" }}>
                      <p className="font-semibold">Missing / unverified information</p>
                      {missing.length === 0 ? <p className="meta-text">Core fields present.</p> : missing.map((m, i) => <p key={i} className="meta-text">• {m}</p>)}
                      <p className="text-[11px] pt-1" style={{ color: "var(--status-warn-text)" }}>Missing evidence does NOT prove fraud.</p>
                    </div>
                  </div>
                )}

                {tab === "fit" && (
                  <div className="space-y-2.5 text-[12.5px]">
                    {proof?.status === "resume_required" ? (
                      <div className="card-blush p-5 text-center space-y-2">
                        <p>Upload a PDF/DOCX resume to generate grounded Proof of Fit comparisons.</p>
                        <Link to="/resumes" className="btn-primary btn-sm">Upload Resume</Link>
                      </div>
                    ) : (
                      <div className="overflow-x-auto rounded-[10px]" style={{ border: "1px solid var(--border-color)" }}>
                        <table className="w-full text-[12px]">
                          <thead style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-secondary)" }}>
                            <tr>
                              <th className="text-left px-3 py-2 font-medium">Requirement</th>
                              <th className="text-left px-3 py-2 font-medium">Resume Evidence</th>
                              <th className="text-left px-3 py-2 font-medium">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--divider-color)]">
                            {proofRows.length === 0 ? (
                              <tr><td colSpan={3} className="px-3 py-4 text-center meta-text">No structured skill tokens detected in JD.</td></tr>
                            ) : proofRows.map((r) => (
                              <tr key={r.requirement}>
                                <td className="px-3 py-2 font-medium capitalize">{r.requirement}</td>
                                <td className="px-3 py-2" style={{ color: "var(--text-secondary)" }}>{r.evidence}</td>
                                <td className="px-3 py-2 font-medium whitespace-nowrap" style={{ color: r.status === "proven_in_project" ? "var(--status-verified-text)" : r.status === "listed_skill" ? "var(--status-applied-text)" : "var(--status-warn-text)" }}>
                                  {r.status.replace(/_/g, " ")}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}

                {tab === "verification" && (
                  <div className="space-y-2.5 text-[12.5px]">
                    <div className="flex items-center justify-between">
                      <TrustBadge classification={selectedJob.classification} score={selectedJob.trust_score} />
                      <span className="meta-text">Rule score: <span className="font-mono">{fa?.rule_score ?? "—"}</span></span>
                    </div>
                    <p style={{ color: "var(--text-secondary)" }}>{fa?.summary || "Not yet evaluated."}</p>
                    {(fa?.evidence || []).map((ev, i) => (
                      <div key={i} className="rounded-[9px] px-3 py-2 text-[12px]" style={{ backgroundColor: ev.severity === "positive" ? "var(--status-verified-bg)" : ev.severity === "critical" || ev.severity === "high" ? "var(--status-risk-bg)" : "var(--bg-main)", border: "1px solid var(--divider-color)" }}>
                        <strong className="uppercase font-mono text-[10px] mr-1.5">{ev.severity}</strong>{ev.detail}
                      </div>
                    ))}
                  </div>
                )}

                {tab === "company" && (
                  <div className="space-y-2 text-[13px]">
                    {dna ? (
                      <div className="rounded-[10px] p-4 space-y-1.5" style={{ backgroundColor: "var(--bg-main)", border: "1px solid var(--border-color)" }}>
                        <p className="card-title">{dna.display_name}</p>
                        <p className="meta-text">Domain: <span className="font-mono">{dna.official_domain || "Not observed"}</span></p>
                        <p className="meta-text">Observed postings: {dna.jobs_observed} · Verified emails: {dna.verified_email_count} · High risk: {dna.high_risk_count}</p>
                        <p className="meta-text">Sources: {(dna.known_sources || []).join(", ")}</p>
                      </div>
                    ) : (
                      <p className="meta-text">No aggregated company profile yet.</p>
                    )}
                    <Link to={`/jobs/${selectedJob.id}`} className="text-[12px] font-medium hover:underline inline-block" style={{ color: "var(--pink-accent)" }}>
                      Open full Job Details & Interview Prep →
                    </Link>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
