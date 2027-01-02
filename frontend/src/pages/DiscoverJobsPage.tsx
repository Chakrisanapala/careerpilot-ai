import React, { useCallback, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Bookmark,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Compass,
  ExternalLink,
  MapPin,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { TrustBadge } from "../components/Badges";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";
import type { JobDetail, JobListItem } from "../types";

type QuickFilter = "all" | "internship" | "fresher" | "remote" | "recent" | "high_confidence";

const QUICK_FILTERS: { id: QuickFilter; label: string }[] = [
  { id: "all", label: "All Jobs" },
  { id: "internship", label: "Internships" },
  { id: "fresher", label: "Fresher Jobs" },
  { id: "remote", label: "Remote" },
  { id: "recent", label: "Recently Posted" },
  { id: "high_confidence", label: "High Confidence" },
];

const PAGE_SIZE = 20;

export const DiscoverJobsPage: React.FC = () => {
  const { user, activeResumeId } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();

  const [query, setQuery] = useState(params.get("q") || "");
  const [location, setLocation] = useState(params.get("location") || "");
  const [quick, setQuick] = useState<QuickFilter>(
    (params.get("quick") as QuickFilter) || "all"
  );
  const [filtersOpen, setFiltersOpen] = useState(false);

  // Advanced expandable filters
  const [domain, setDomain] = useState("");
  const [workMode, setWorkMode] = useState("all");
  const [jobType, setJobType] = useState("all");
  const [paid, setPaid] = useState("all");
  const [days, setDays] = useState("30");
  const [excludeSenior, setExcludeSenior] = useState(true);
  const [matchedOnly, setMatchedOnly] = useState(params.get("matched") === "true");
  const [sortBy, setSortBy] = useState("match_score");

  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [savedIds, setSavedIds] = useState<number[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(
    params.get("job") ? Number(params.get("job")) : null
  );
  const [detail, setDetail] = useState<JobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const fetchJobs = useCallback(
    async (pageIdx = 0) => {
      setLoading(true);
      setError("");
      try {
        const effJobType = quick === "internship" ? "internship" : quick === "fresher" ? "fresher" : jobType;
        const effWorkMode = quick === "remote" ? "remote" : workMode;
        const effClass = quick === "high_confidence" ? "high_confidence" : "all";
        const effDays = quick === "recent" ? 3 : Number(days || 30);
        const res = await api.listJobs({
          q: query.trim() || undefined,
          location: location.trim() || undefined,
          domain: domain || undefined,
          job_type: effJobType,
          work_mode: effWorkMode,
          paid,
          classification: effClass,
          posted_within_days: effDays,
          exclude_senior: excludeSenior,
          matched_only: matchedOnly,
          sort_by: sortBy,
          limit: PAGE_SIZE,
          offset: pageIdx * PAGE_SIZE,
        });
        setJobs(res.items);
        setTotal(res.total);
        setPage(pageIdx);
        if (res.items.length > 0 && (!selectedId || !res.items.some((x) => x.id === selectedId))) {
          setSelectedId(res.items[0].id);
        } else if (res.items.length === 0) {
          setSelectedId(null);
          setDetail(null);
        }
      } catch (e: unknown) {
        setError((e as Error).message);
      } finally {
        setLoading(false);
      }
    },
    [query, location, quick, domain, workMode, jobType, paid, days, excludeSenior, matchedOnly, sortBy, selectedId]
  );

  useEffect(() => {
    api.savedJobs().then((r) => setSavedIds(r.ids)).catch(() => {});
  }, [user?.id]);

  useEffect(() => {
    fetchJobs(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quick, matchedOnly, excludeSenior, sortBy, activeResumeId, user?.id]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setDetailLoading(true);
    api
      .getJob(selectedId)
      .then(setDetail)
      .catch(() => setDetail(null))
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const next = new URLSearchParams(params);
    if (query.trim()) next.set("q", query.trim());
    else next.delete("q");
    if (location.trim()) next.set("location", location.trim());
    else next.delete("location");
    setParams(next, { replace: true });
    fetchJobs(0);
  };

  const handleRefreshDiscovery = async () => {
    setDiscovering(true);
    setError("");
    setNotice("");
    try {
      const res = await api.discoverJobs({
        query: query.trim() || "intern fresher",
        location: location.trim() || "India",
        domain,
        posted_within_days: Number(days || 30),
        max_per_source: 25,
      });
      setNotice(`Discovery complete: ${res.jobs_added} new role(s) added (${res.duplicates_skipped} duplicates skipped).`);
      await fetchJobs(0);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setDiscovering(false);
    }
  };

  const toggleSave = async (jobId: number, e?: React.MouseEvent) => {
    e?.stopPropagation();
    const isSaved = savedIds.includes(jobId);
    const res = await api.setSavedJob(jobId, !isSaved);
    setSavedIds(res.ids);
  };

  const handleApplyNow = async (job: JobDetail) => {
    if (!job.best_email && job.apply_url) {
      window.open(job.apply_url, "_blank", "noopener,noreferrer");
      return;
    }
    navigate(`/composer?jobId=${job.id}${job.best_email ? `&email=${encodeURIComponent(job.best_email)}` : ""}`);
  };

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-3.5 max-w-[1440px]">
      {/* Page Title */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h1 className="page-title">Discover Jobs</h1>
          <p className="meta-text">
            {total} {matchedOnly ? "personalized match(es)" : "opportunity(ies)"} · Authenticity and resume compatibility scored separately.
          </p>
        </div>
        <button type="button" onClick={handleRefreshDiscovery} disabled={discovering} className="btn-secondary btn-sm self-start sm:self-auto">
          <RefreshCw className={`w-3.5 h-3.5 ${discovering ? "animate-spin" : ""}`} />
          {discovering ? "Searching sources..." : "Refresh Jobs"}
        </button>
      </div>

      {/* Compact Top Search Bar */}
      <form onSubmit={handleSearch} className="card p-2.5 flex flex-col md:flex-row gap-2">
        <div className="relative flex-1 min-w-0">
          <Search className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by job title, company or skill"
            className="input-field pl-9"
          />
        </div>
        <div className="relative md:w-52">
          <MapPin className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
          <input
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="Location (e.g. India)"
            className="input-field pl-9"
          />
        </div>
        <button type="submit" className="btn-primary md:w-28">Search</button>
        <button
          type="button"
          onClick={() => setFiltersOpen((v) => !v)}
          className="btn-secondary"
        >
          <SlidersHorizontal className="w-4 h-4" />
          Filters
        </button>
      </form>

      {/* Expandable Advanced Filters Drawer */}
      {filtersOpen && (
        <div className="card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="card-title">Advanced Filters</h2>
            <button type="button" onClick={() => setFiltersOpen(false)} className="p-1 rounded hover:bg-[var(--pink-hover)]" aria-label="Close filters">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div>
              <label className="label-text">Domain</label>
              <select className="input-field" value={domain} onChange={(e) => setDomain(e.target.value)}>
                <option value="">All domains</option>
                <option>Data & AI</option>
                <option>Software Engineering</option>
                <option>Cybersecurity</option>
                <option>Cloud & DevOps</option>
                <option>Core Engineering</option>
                <option>Product & Design</option>
                <option>Marketing & Growth</option>
                <option>Finance & Accounting</option>
                <option>Human Resources</option>
              </select>
            </div>
            <div>
              <label className="label-text">Job Type</label>
              <select className="input-field" value={jobType} onChange={(e) => setJobType(e.target.value)}>
                <option value="all">All types</option>
                <option value="internship">Internship</option>
                <option value="fresher">Fresher</option>
                <option value="full_time">Full-time</option>
                <option value="contract">Contract</option>
              </select>
            </div>
            <div>
              <label className="label-text">Work Mode</label>
              <select className="input-field" value={workMode} onChange={(e) => setWorkMode(e.target.value)}>
                <option value="all">Any mode</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">On-site</option>
              </select>
            </div>
            <div>
              <label className="label-text">Posted Within</label>
              <select className="input-field" value={days} onChange={(e) => setDays(e.target.value)}>
                <option value="1">Last 24 hours</option>
                <option value="3">Last 3 days</option>
                <option value="7">Last 7 days</option>
                <option value="30">Last 30 days</option>
              </select>
            </div>
            <div>
              <label className="label-text">Sort By</label>
              <select className="input-field" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
                <option value="match_score">Best match</option>
                <option value="freshness">Newest first</option>
                <option value="trust_score">Highest confidence</option>
              </select>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 divider-b pb-1" style={{ borderBottom: "none" }}>
            <div className="flex flex-wrap items-center gap-4 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={excludeSenior} onChange={(e) => setExcludeSenior(e.target.checked)} />
                Hide senior / director roles
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={matchedOnly} onChange={(e) => setMatchedOnly(e.target.checked)} />
                Only jobs matching my resume
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={paid === "paid"} onChange={(e) => setPaid(e.target.checked ? "paid" : "all")} />
                Paid only
              </label>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setDomain(""); setWorkMode("all"); setJobType("all"); setPaid("all"); setDays("30"); setExcludeSenior(true); setMatchedOnly(false); setQuery(""); setLocation(""); setQuick("all");
                }}
                className="btn-ghost btn-sm"
              >
                Reset
              </button>
              <button type="button" onClick={() => { fetchJobs(0); setFiltersOpen(false); }} className="btn-primary btn-sm">
                Apply Filters
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Quick Filters Row */}
      <div className="flex flex-wrap items-center gap-1.5">
        {QUICK_FILTERS.map((f) => {
          const active = quick === f.id;
          return (
            <button
              key={f.id}
              type="button"
              onClick={() => setQuick(f.id)}
              className="rounded-full px-3 py-1 text-[12px] font-medium transition-colors border"
              style={{
                backgroundColor: active ? "var(--pink-active)" : "var(--bg-card)",
                borderColor: active ? "var(--pink-border-active)" : "var(--border-color)",
                color: active ? "var(--pink-accent)" : "var(--text-secondary)",
              }}
            >
              {f.label}
            </button>
          );
        })}
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-[10px] px-3.5 py-2 text-[12.5px]" style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}>
          {notice}
        </div>
      )}

      {/* Clean Split-Screen Workspace */}
      {loading ? (
        <LoadingBlock rows={6} />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={<Compass className="w-6 h-6" />}
          title="No opportunities match these filters"
          description={matchedOnly && !activeResumeId ? "Upload a resume first to enable personalized job matching." : "Try clearing filters or running Refresh Jobs to fetch newer listings."}
          action={<button type="button" onClick={handleRefreshDiscovery} className="btn-primary btn-sm">Refresh Jobs</button>}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* Left Panel: Compact Job Results */}
          <div className="lg:col-span-5 space-y-2.5 lg:max-h-[calc(100vh-220px)] lg:overflow-y-auto lg:pr-1">
            {jobs.map((j) => {
              const isSelected = selectedId === j.id;
              const saved = savedIds.includes(j.id);
              const initials = j.company.split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("") || "CO";
              return (
                <div
                  key={j.id}
                  onClick={() => setSelectedId(j.id)}
                  className="rounded-[12px] p-3.5 cursor-pointer transition-all border space-y-2"
                  style={{
                    backgroundColor: isSelected ? "var(--bg-secondary)" : "var(--bg-card)",
                    borderColor: isSelected ? "var(--pink-border-active)" : "var(--border-color)",
                  }}
                >
                  <div className="flex items-start gap-2.5">
                    <div
                      className="w-8 h-8 rounded-[8px] text-[11px] font-semibold flex items-center justify-center shrink-0"
                      style={{ backgroundColor: "var(--pink-secondary)", color: "var(--pink-accent)" }}
                    >
                      {initials}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="card-title line-clamp-1">{j.title}</p>
                      <p className="meta-text truncate">{j.company} · {j.location}</p>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => toggleSave(j.id, e)}
                      className="p-1 rounded hover:bg-[var(--pink-hover)] shrink-0"
                      style={{ color: saved ? "var(--pink-accent)" : "var(--text-muted)" }}
                      aria-label={saved ? "Unsave job" : "Save job"}
                    >
                      <Bookmark className={`w-4 h-4 ${saved ? "fill-current" : ""}`} />
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 text-[11.5px]">
                    <span className="capitalize rounded-md px-2 py-0.5" style={{ backgroundColor: "var(--bg-main)", border: "1px solid var(--border-color)", color: "var(--text-secondary)" }}>
                      {j.job_type.replace("_", " ")} · {j.work_mode}
                    </span>
                    {j.salary_text && (
                      <span className="rounded-md px-2 py-0.5 font-medium" style={{ color: "var(--text-primary)" }}>
                        {j.salary_text}
                      </span>
                    )}
                    <TrustBadge classification={j.classification || "unverified"} />
                    {j.match_score !== null && j.match_score !== undefined && (
                      <span className="ml-auto font-mono font-semibold" style={{ color: "var(--pink-accent)" }}>
                        {Math.round(j.match_score)}%
                      </span>
                    )}
                  </div>
                </div>
              );
            })}

            {/* Server-side Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between pt-2 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => fetchJobs(page - 1)}
                  className="btn-secondary btn-sm"
                >
                  <ChevronLeft className="w-3.5 h-3.5" /> Prev
                </button>
                <span className="font-mono">Page {page + 1} / {totalPages}</span>
                <button
                  type="button"
                  disabled={page + 1 >= totalPages}
                  onClick={() => fetchJobs(page + 1)}
                  className="btn-secondary btn-sm"
                >
                  Next <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

          {/* Right Panel: Selected Job Details */}
          <div className="lg:col-span-7 card p-5 space-y-4 lg:sticky lg:top-[76px] lg:max-h-[calc(100vh-100px)] lg:overflow-y-auto">
            {detailLoading || !detail ? (
              <LoadingBlock rows={5} />
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3 pb-3 divider-b">
                  <div className="space-y-1 min-w-0">
                    <h2 className="text-[18px] font-semibold tracking-tight">{detail.title}</h2>
                    <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
                      {detail.company} · {detail.location} · <span className="capitalize">{detail.work_mode}</span>
                      {detail.salary_text ? ` · ${detail.salary_text}` : ""}
                    </p>
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <TrustBadge classification={detail.classification || "unverified"} />
                      {detail.match_score !== null && detail.match_score !== undefined && (
                        <span className="rounded-full px-2.5 py-0.5 text-[11.5px] font-semibold" style={{ backgroundColor: "var(--pink-active)", color: "var(--pink-accent)" }}>
                          Resume Match: {Math.round(detail.match_score)}%
                        </span>
                      )}
                      {detail.posted_at && (
                        <span className="meta-text">Posted {new Date(detail.posted_at).toLocaleDateString()}</span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Primary Actions */}
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={() => handleApplyNow(detail)} className="btn-primary">
                    <Send className="w-4 h-4" />
                    {detail.best_email ? "Apply Now" : "Apply on Official Site"}
                  </button>
                  <button type="button" onClick={() => toggleSave(detail.id)} className="btn-secondary">
                    <Bookmark className={`w-4 h-4 ${savedIds.includes(detail.id) ? "fill-current" : ""}`} />
                    {savedIds.includes(detail.id) ? "Saved" : "Save Job"}
                  </button>
                  <a
                    href={detail.apply_url || detail.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-secondary"
                  >
                    <ExternalLink className="w-4 h-4" /> Official Website
                  </a>
                </div>

                {/* Why This Matches Your Resume & Missing Skills */}
                {(detail.match_explanation || (detail.matching_skills && detail.matching_skills.length > 0)) && (
                  <div className="card-blush p-3.5 space-y-2">
                    <h3 className="card-title flex items-center gap-1.5">
                      <CheckCircle2 className="w-4 h-4" style={{ color: "var(--pink-accent)" }} />
                      Why this matches your resume
                    </h3>
                    {detail.match_explanation && (
                      <p className="text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                        {detail.match_explanation}
                      </p>
                    )}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-wide mb-1" style={{ color: "var(--status-verified-text)" }}>
                          Matching Skills
                        </p>
                        <div className="flex flex-wrap gap-1">
                          {(detail.matching_skills || []).length === 0 ? (
                            <span className="meta-text">None detected</span>
                          ) : (
                            (detail.matching_skills || []).map((s) => (
                              <span key={s} className="rounded px-2 py-0.5 text-[11.5px]" style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}>
                                {s}
                              </span>
                            ))
                          )}
                        </div>
                      </div>
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-wide mb-1" style={{ color: "var(--status-warn-text)" }}>
                          Missing Skills
                        </p>
                        <div className="flex flex-wrap gap-1">
                          {(detail.missing_skills || []).length === 0 ? (
                            <span className="meta-text">No missing skills listed</span>
                          ) : (
                            (detail.missing_skills || []).map((s) => (
                              <span key={s} className="rounded px-2 py-0.5 text-[11.5px]" style={{ backgroundColor: "var(--status-warn-bg)", color: "var(--status-warn-text)" }}>
                                {s}
                              </span>
                            ))
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {/* Verification Evidence (Contextual ScamShield) */}
                <div className="rounded-[10px] border p-3.5 space-y-2" style={{ borderColor: "var(--border-color)" }}>
                  <h3 className="card-title flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4" style={{ color: "var(--status-verified-text)" }} />
                    Verification Evidence
                  </h3>
                  <p className="text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                    {detail.fraud_assessment?.summary || "Insufficient evidence collected yet; verify company independently."}
                  </p>
                  {detail.fraud_assessment?.evidence && detail.fraud_assessment.evidence.length > 0 && (
                    <ul className="space-y-1 text-[12px]" style={{ color: "var(--text-secondary)" }}>
                      {detail.fraud_assessment.evidence.slice(0, 5).map((ev, idx) => (
                        <li key={idx} className="flex gap-2">
                          <span className="font-medium capitalize shrink-0">{ev.severity}:</span>
                          <span>{ev.detail}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="meta-text pt-1">
                    Source: <strong className="capitalize">{detail.source_name}</strong> ·{" "}
                    {detail.best_email
                      ? `Published email: ${detail.best_email}`
                      : "No public recruitment email listed — portal application required."}
                  </p>
                </div>

                {/* Role Overview */}
                <div className="space-y-2">
                  <h3 className="card-title">Role Overview</h3>
                  {detail.eligibility_concerns && detail.eligibility_concerns.length > 0 && (
                    <div className="rounded-[8px] px-3 py-2 text-[12px]" style={{ backgroundColor: "var(--status-warn-bg)", color: "var(--status-warn-text)" }}>
                      {detail.eligibility_concerns.join(" ")}
                    </div>
                  )}
                  <div className="text-[13px] whitespace-pre-line leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                    {detail.description_text || "No detailed description provided by source."}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
