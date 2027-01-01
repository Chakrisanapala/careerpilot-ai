import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { SlidersHorizontal } from "lucide-react";
import { api } from "../api/client";
import { ErrorBanner } from "../components/EmptyState";

const QUICK_SKILLS = ["Power BI", "SQL", "Tableau", "Docker", "PyTorch", "Excel", "AWS", "React", "Spark", "FastAPI"];

export const WhatIfEnginePage: React.FC = () => {
  const [addedSkills, setAddedSkills] = useState<string[]>(["Power BI", "SQL"]);
  const [customSkill, setCustomSkill] = useState("");
  const [onsiteLocs, setOnsiteLocs] = useState("Bengaluru");
  const [includeUnpaid, setIncludeUnpaid] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  const simulate = async () => {
    setError("");
    try {
      const res = await api.whatIf({
        added_skills: addedSkills,
        allow_onsite_locations: onsiteLocs.split(",").map((x) => x.trim()).filter(Boolean),
        include_unpaid: includeUnpaid,
      });
      setResult(res);
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    simulate();
  }, [addedSkills, includeUnpaid]);

  const toggleSkill = (s: string) => {
    setAddedSkills((prev) => prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]);
  };

  const newlyUnlocked = (result?.newly_unlocked_jobs as { id: number; title: string; company: string; new_skill_match_pct: number }[]) || [];
  const remaining = (result?.remaining_top_missing_skills as { skill: string; jobs: number }[]) || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-[20px] font-semibold tracking-tight">Career What-If Engine</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Simulate how learning skills or adjusting preferences changes compatibility across your real discovered vacancies.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}

      <div className="card p-5 space-y-4">
        <div>
          <p className="label-text">Hypothetical skills to add</p>
          <div className="flex flex-wrap gap-2 mt-1">
            {QUICK_SKILLS.map((sk) => (
              <button
                key={sk}
                type="button"
                onClick={() => toggleSkill(sk)}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${addedSkills.includes(sk) ? "border-[#B84468] bg-[#B84468] text-white" : "border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]"}`}
              >
                + {sk}
              </button>
            ))}
          </div>
          <div className="flex gap-2 mt-3 max-w-sm">
            <input className="input-field text-xs py-1.5" value={customSkill} onChange={(e) => setCustomSkill(e.target.value)} placeholder="Add custom skill..." />
            <button
              type="button"
              onClick={() => { if (customSkill.trim()) { toggleSkill(customSkill.trim()); setCustomSkill(""); } }}
              className="btn-secondary text-xs py-1.5"
            >
              Add
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
          <div>
            <label className="label-text">Allow onsite cities (comma-separated)</label>
            <input className="input-field text-xs" value={onsiteLocs} onChange={(e) => setOnsiteLocs(e.target.value)} />
          </div>
          <div className="flex items-center justify-between gap-4 pt-4">
            <label className="inline-flex items-center gap-2 text-xs">
              <input type="checkbox" checked={includeUnpaid} onChange={(e) => setIncludeUnpaid(e.target.checked)} />
              Include unpaid research / learning internships
            </label>
            <button onClick={simulate} className="btn-primary text-xs py-2">
              <SlidersHorizontal className="w-3.5 h-3.5" /> Re-simulate
            </button>
          </div>
        </div>
      </div>

      {result && (
        <>
          <div className="rounded-[12px] border border-[#D97706]/25 bg-[#D97706]/10 px-4 py-2.5 text-xs text-[#D97706]">
            {String(result.hypothetical_disclaimer)}
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="card p-4">
              <p className="text-xs text-[#68716E]">Active vacancies analyzed</p>
              <p className="font-display text-[20px] font-semibold mt-1">{String(result.total_active_jobs)}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-[#68716E]">Current suitable</p>
              <p className="font-display text-[20px] font-semibold mt-1">{String(result.current_eligible_count)}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-[#68716E]">Potential additional matches</p>
              <p className="font-display text-[20px] font-semibold text-[#079669] mt-1">+{String(result.additional_matches)}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-[#68716E]">Skill compatibility change</p>
              <p className="font-display text-xl font-bold mt-1 font-mono">
                {String(result.avg_skill_compat_before)}% → {String(result.avg_skill_compat_after)}%
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="card p-5 space-y-2.5">
              <h2 className="font-display text-sm font-semibold">Potentially Unlocked Roles</h2>
              {newlyUnlocked.length === 0 ? (
                <p className="text-xs text-[#68716E] py-4">No additional roles crossed the 40% match threshold under this scenario yet.</p>
              ) : newlyUnlocked.map((u) => (
                <Link key={u.id} to={`/jobs/${u.id}`} className="flex items-center justify-between text-xs border-b border-[#EDE4E7] dark:border-[#322A2E] py-2 hover:text-[#B84468]">
                  <span><strong>{u.title}</strong> · {u.company}</span>
                  <span className="font-mono">{u.new_skill_match_pct}%</span>
                </Link>
              ))}
            </div>
            <div className="card p-5 space-y-2.5">
              <h2 className="font-display text-sm font-semibold">Remaining High-Demand Missing Skills</h2>
              {remaining.length === 0 ? (
                <p className="text-xs text-[#68716E] py-4">Discover vacancies to see remaining missing skill demand.</p>
              ) : remaining.map((r) => (
                <div key={r.skill} className="flex items-center justify-between text-xs border-b border-[#EDE4E7] dark:border-[#322A2E] py-1.5">
                  <span className="capitalize font-medium">{r.skill}</span>
                  <span className="font-mono text-[#68716E]">{r.jobs} job(s)</span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
