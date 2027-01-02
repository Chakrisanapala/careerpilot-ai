import React, { useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, CheckCircle2, Compass, Loader2, Upload } from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { ErrorBanner } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";

const DOMAIN_OPTIONS = [
  "Data & AI",
  "Software Engineering",
  "Web Development",
  "Cybersecurity",
  "Cloud & DevOps",
  "Core Engineering",
  "Product & Design",
  "Finance & Accounting",
  "Marketing & Growth",
  "Human Resources",
  "Education & Research",
  "Healthcare & Life Sciences",
];

export const OnboardingPage: React.FC = () => {
  const { user, refreshAuth } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fileRef = useRef<HTMLInputElement | null>(null);
  const emailDeliveryNote = (location.state as { emailDeliveryNote?: string } | null)?.emailDeliveryNote || "";

  const [step, setStep] = useState(1);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Step 1: Resume upload + editable preview
  const [stagedFile, setStagedFile] = useState<File | null>(null);
  const [parsedName, setParsedName] = useState(user?.full_name || "");
  const [parsedSkills, setParsedSkills] = useState("");
  const [education, setEducation] = useState("");
  const [university, setUniversity] = useState("");
  const [gradYear, setGradYear] = useState("");
  const [uploadedResumeId, setUploadedResumeId] = useState<number | null>(null);

  // Step 2: Career Preferences
  const [preferredRoles, setPreferredRoles] = useState("");
  const [domains, setDomains] = useState<string[]>([]);
  const [jobTypes, setJobTypes] = useState<string[]>(["internship", "fresher"]);
  const [expLevel, setExpLevel] = useState("student_fresher");
  const [locations, setLocations] = useState("India");
  const [workModes, setWorkModes] = useState<string[]>(["remote", "hybrid", "onsite"]);
  const [minStipend, setMinStipend] = useState("");
  const [availability, setAvailability] = useState("Immediate");
  const [relocate, setRelocate] = useState(true);

  // Step 3: Real discovery progress
  const [stageLog, setStageLog] = useState<string[]>([]);
  const [discoveryDone, setDiscoveryDone] = useState(false);

  const toggle = (list: string[], setList: (v: string[]) => void, item: string) =>
    setList(list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);

  const handleFilePick = async (file: File | null) => {
    if (fileRef.current) fileRef.current.value = "";
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const pv = await api.previewParseResume(fd);
      const p = pv.parsed || {};
      setStagedFile(file);
      if (p.candidate_name && !parsedName) setParsedName(String(p.candidate_name));
      setParsedSkills(((p.skills as string[]) || []).join(", "));
      if (p.university) setUniversity(String(p.university));
      if (p.graduation_year) setGradYear(String(p.graduation_year));
      if (Array.isArray(p.education) && p.education[0]) setEducation(String(p.education[0]));
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const saveResumeIfStaged = async (): Promise<boolean> => {
    if (!stagedFile || uploadedResumeId) return true;
    setBusy(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", stagedFile);
      fd.append("category", domains[0] || "General");
      fd.append("set_active", "true");
      fd.append(
        "manual_overrides_json",
        JSON.stringify({
          candidate_name: parsedName.trim() || user?.full_name || null,
          university: university.trim() || null,
          graduation_year: gradYear.trim() || null,
          skills: parsedSkills.split(",").map((x) => x.trim()).filter(Boolean),
        })
      );
      const saved = await api.uploadResume(fd);
      setUploadedResumeId(saved.id);
      return true;
    } catch (e: unknown) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const startDiscoveryStep = async () => {
    setStep(3);
    setBusy(true);
    setError("");
    setStageLog([]);
    setDiscoveryDone(false);

    const log = (msg: string) => setStageLog((prev) => [...prev, msg]);
    try {
      log("Saving your career preferences...");
      await api.authUpdateProfile({
        display_name: user?.full_name || parsedName,
        education,
        university,
        graduation_year: gradYear,
        experience_level: expLevel,
        preferred_roles: preferredRoles.split(",").map((s) => s.trim()).filter(Boolean),
        preferred_domains: domains,
        preferred_job_types: jobTypes,
        preferred_locations: locations.split(",").map((s) => s.trim()).filter(Boolean),
        preferred_work_modes: workModes,
        min_stipend_inr: minStipend ? Number(minStipend) : null,
        availability,
        willing_to_relocate: relocate,
        onboarding_completed: true,
        onboarding_step: 3,
      });

      const qText = preferredRoles.split(",")[0]?.trim() || domains[0] || "intern fresher";
      const locText = locations.split(",")[0]?.trim() || "India";
      log(`Searching connected sources for "${qText}" in ${locText}...`);
      const disc = await api.discoverJobs({
        query: qText,
        location: locText,
        posted_within_days: 30,
        max_per_source: 20,
      });
      log(`Discovered ${disc.jobs_found} listing(s); added ${disc.jobs_added} new (${disc.duplicates_skipped} duplicates removed).`);
      log("Personalized matches and verification checks updated.");
      await refreshAuth();
      setDiscoveryDone(true);
    } catch (e: unknown) {
      setError((e as Error).message);
      setDiscoveryDone(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen py-10 px-4" style={{ backgroundColor: "var(--bg-main)" }}>
      <div className="max-w-2xl mx-auto space-y-5">
        <div className="flex items-center justify-between">
          <BrandLogo size={28} />
          <span className="meta-text font-medium">Step {step} of 3</span>
        </div>

        <div className="h-1.5 rounded-full overflow-hidden" style={{ backgroundColor: "var(--border-color)" }}>
          <div className="h-full transition-all duration-300" style={{ width: `${(step / 3) * 100}%`, backgroundColor: "var(--pink-accent)" }} />
        </div>

        {emailDeliveryNote && (
          <div className="rounded-[10px] px-3.5 py-2 text-[12px]" style={{ backgroundColor: "var(--status-warn-bg)", color: "var(--status-warn-text)" }}>
            {emailDeliveryNote}
          </div>
        )}

        {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

        <div className="card p-6 space-y-4">
          {step === 1 && (
            <div className="space-y-4">
              <div>
                <h1 className="page-title">1. Upload your resume</h1>
                <p className="meta-text mt-1">PDF or DOCX files are parsed locally. Review and fix extracted details before continuing.</p>
              </div>
              <input ref={fileRef} type="file" accept=".pdf,.docx" className="hidden" onChange={(e) => handleFilePick(e.target.files?.[0] || null)} />
              <div
                onClick={() => fileRef.current?.click()}
                className="border-2 border-dashed rounded-[12px] p-6 text-center cursor-pointer transition-colors hover:bg-[var(--pink-hover)]"
                style={{ borderColor: "var(--border-color)" }}
              >
                <Upload className="w-6 h-6 mx-auto mb-1.5" style={{ color: "var(--pink-accent)" }} />
                <p className="text-[13px] font-medium">
                  {stagedFile ? `Selected: ${stagedFile.name} (click to change)` : "Click to upload PDF or DOCX"}
                </p>
              </div>

              {stagedFile && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                  <div>
                    <label className="label-text">Extracted Name (editable)</label>
                    <input className="input-field" value={parsedName} onChange={(e) => setParsedName(e.target.value)} />
                  </div>
                  <div>
                    <label className="label-text">Graduation Year</label>
                    <input className="input-field" value={gradYear} onChange={(e) => setGradYear(e.target.value)} placeholder="e.g. 2028" />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label-text">University</label>
                    <input className="input-field" value={university} onChange={(e) => setUniversity(e.target.value)} />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label-text">Extracted Skills (comma-separated)</label>
                    <input className="input-field" value={parsedSkills} onChange={(e) => setParsedSkills(e.target.value)} />
                  </div>
                </div>
              )}

              <div className="flex justify-between pt-3 divider-b" style={{ borderBottom: "none", borderTop: "1px solid var(--divider-color)" }}>
                <button type="button" onClick={() => setStep(2)} className="btn-ghost btn-sm">Skip for now</button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    if (await saveResumeIfStaged()) setStep(2);
                  }}
                  className="btn-primary"
                >
                  {busy ? "Saving..." : "Continue"} <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <div>
                <h1 className="page-title">2. Career preferences</h1>
                <p className="meta-text mt-1">Used to personalize rankings, filter out irrelevant senior roles, and tailor discovery.</p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="sm:col-span-2">
                  <label className="label-text">Preferred job roles (comma-separated)</label>
                  <input className="input-field" value={preferredRoles} onChange={(e) => setPreferredRoles(e.target.value)} placeholder="e.g. Data Analyst, Python Developer" />
                </div>
                <div>
                  <label className="label-text">Experience level</label>
                  <select className="input-field" value={expLevel} onChange={(e) => setExpLevel(e.target.value)}>
                    <option value="student_fresher">Student / Fresher</option>
                    <option value="experienced">Experienced</option>
                  </select>
                </div>
                <div>
                  <label className="label-text">Preferred locations (comma-separated)</label>
                  <input className="input-field" value={locations} onChange={(e) => setLocations(e.target.value)} placeholder="India, Bengaluru, Remote" />
                </div>
                <div>
                  <label className="label-text">Minimum stipend (INR/mo, optional)</label>
                  <input type="number" className="input-field" value={minStipend} onChange={(e) => setMinStipend(e.target.value)} />
                </div>
                <div>
                  <label className="label-text">Availability</label>
                  <input className="input-field" value={availability} onChange={(e) => setAvailability(e.target.value)} />
                </div>
              </div>

              <div>
                <p className="label-text">Domains</p>
                <div className="flex flex-wrap gap-1.5">
                  {DOMAIN_OPTIONS.map((d) => {
                    const active = domains.includes(d);
                    return (
                      <button
                        key={d}
                        type="button"
                        onClick={() => toggle(domains, setDomains, d)}
                        className="rounded-full px-3 py-1 text-[12px] border transition-colors"
                        style={{
                          backgroundColor: active ? "var(--pink-active)" : "var(--bg-card)",
                          borderColor: active ? "var(--pink-border-active)" : "var(--border-color)",
                          color: active ? "var(--pink-accent)" : "var(--text-secondary)",
                        }}
                      >
                        {d}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap gap-4 text-[12.5px]">
                <div className="flex items-center gap-2">
                  <span className="meta-text">Type:</span>
                  {["internship", "fresher", "full_time"].map((t) => (
                    <label key={t} className="inline-flex items-center gap-1 capitalize">
                      <input type="checkbox" checked={jobTypes.includes(t)} onChange={() => toggle(jobTypes, setJobTypes, t)} />
                      {t.replace("_", " ")}
                    </label>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <span className="meta-text">Mode:</span>
                  {["remote", "hybrid", "onsite"].map((m) => (
                    <label key={m} className="inline-flex items-center gap-1 capitalize">
                      <input type="checkbox" checked={workModes.includes(m)} onChange={() => toggle(workModes, setWorkModes, m)} />
                      {m}
                    </label>
                  ))}
                </div>
              </div>

              <label className="inline-flex items-center gap-2 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
                <input type="checkbox" checked={relocate} onChange={(e) => setRelocate(e.target.checked)} />
                Willing to relocate within preferred country
              </label>

              <div className="flex justify-between pt-3" style={{ borderTop: "1px solid var(--divider-color)" }}>
                <button type="button" onClick={() => setStep(1)} className="btn-secondary">
                  <ArrowLeft className="w-4 h-4" /> Back
                </button>
                <button type="button" onClick={startDiscoveryStep} className="btn-primary">
                  <Compass className="w-4 h-4" /> Find Opportunities
                </button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div className="flex items-center gap-2.5">
                {busy ? <Loader2 className="w-5 h-5 animate-spin" style={{ color: "var(--pink-accent)" }} /> : <CheckCircle2 className="w-5 h-5" style={{ color: "var(--status-verified-text)" }} />}
                <h1 className="page-title">{busy ? "Setting up your workspace..." : "Workspace ready"}</h1>
              </div>
              <div className="rounded-[10px] p-4 space-y-2 text-[12.5px]" style={{ backgroundColor: "var(--bg-main)" }}>
                {stageLog.map((ln, idx) => (
                  <p key={idx} className="flex items-start gap-2" style={{ color: "var(--text-secondary)" }}>
                    <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" style={{ color: "var(--status-verified-text)" }} />
                    <span>{ln}</span>
                  </p>
                ))}
              </div>
              {discoveryDone && (
                <div className="flex justify-end">
                  <button type="button" onClick={() => navigate("/overview", { replace: true })} className="btn-primary">
                    Open Dashboard <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
