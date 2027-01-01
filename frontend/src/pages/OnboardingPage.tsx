import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, CheckCircle2, Compass, Upload } from "lucide-react";
import { api } from "../api/client";
import { ErrorBanner } from "../components/EmptyState";

const DOMAIN_OPTIONS = [
  "Data Analyst",
  "AI Engineer",
  "Machine Learning",
  "Data Engineering",
  "Python Development",
  "Research",
  "Software Development",
  "Cybersecurity",
  "Cloud & DevOps",
  "Product & Design",
  "Finance & Accounting",
  "Marketing & Growth",
];

export const OnboardingPage: React.FC = () => {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const [name, setName] = useState("");
  const [education, setEducation] = useState("");
  const [university, setUniversity] = useState("");
  const [gradYear, setGradYear] = useState("");
  const [domains, setDomains] = useState<string[]>([]);
  const [location, setLocation] = useState("India");
  const [workPrefs, setWorkPrefs] = useState<string[]>(["remote", "hybrid", "onsite"]);
  const [availability, setAvailability] = useState("Immediate");
  const [minStipend, setMinStipend] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploadedName, setUploadedName] = useState("");

  const toggleDomain = (d: string) => setDomains((prev) => prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d]);
  const toggleWork = (w: string) => setWorkPrefs((prev) => prev.includes(w) ? prev.filter((x) => x !== w) : [...prev, w]);

  const handleUpload = async () => {
    if (!file) return;
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("category", domains[0] || "General");
      fd.append("is_default", "true");
      const res = await api.uploadResume(fd);
      setUploadedName(res.original_filename);
      if (res.candidate_name && !name) setName(res.candidate_name);
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  const applySampleTemplate = () => {
    setName("Sanapala Chakradhar");
    setEducation("B.Tech Artificial Intelligence and Data Science");
    setUniversity("Amrita Vishwa Vidyapeetham, Nagercoil");
    setGradYear("2028");
    setDomains(["Data Analyst", "AI Engineer", "Machine Learning", "Data Engineering", "Python Development", "Research", "Software Development"]);
    setLocation("India");
    setWorkPrefs(["remote", "hybrid", "onsite"]);
    setAvailability("Immediate");
  };

  const finish = async () => {
    setSaving(true);
    setError("");
    try {
      await api.saveProfile({
        onboarding_completed: true,
        name,
        education,
        university,
        graduation_year: gradYear,
        primary_interest: domains[0] || "",
        secondary_interest: domains[1] || "",
        additional_interests: domains.slice(2),
        location,
        work_preferences: workPrefs,
        availability,
        experience_level: "student_fresher",
        min_stipend_inr: minStipend ? Number(minStipend) : null,
      });
      navigate("/overview");
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto py-8 px-4 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[#B84468] dark:text-[#E28AA5]">Step {step} of 7</p>
          <h1 className="font-display text-[20px] font-semibold tracking-tight mt-0.5">Personalize CareerPilot AI</h1>
        </div>
        <button onClick={applySampleTemplate} className="btn-secondary text-xs py-1.5">
          Load student profile template
        </button>
      </div>

      <div className="h-1.5 rounded-full bg-[#EDE4E7] dark:bg-[#2B1E23] overflow-hidden">
        <div className="h-full bg-[#B84468] transition-all duration-300" style={{ width: `${(step / 7) * 100}%` }} />
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}

      <div className="card p-6 space-y-4">
        {step === 1 && (
          <div className="space-y-3">
            <h2 className="font-display text-lg font-semibold">1. Upload your resume (optional now)</h2>
            <p className="text-xs text-[#68716E]">PDF or DOCX files are parsed locally to extract skills, projects, and education.</p>
            <input type="file" accept=".pdf,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} className="input-field py-2" />
            <button type="button" onClick={handleUpload} disabled={!file} className="btn-secondary text-xs"><Upload className="w-3.5 h-3.5" /> Parse resume</button>
            {uploadedName && <p className="text-xs text-[#079669] inline-flex items-center gap-1"><CheckCircle2 className="w-3.5 h-3.5" /> Parsed {uploadedName}</p>}
          </div>
        )}
        {step === 2 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <h2 className="font-display text-lg font-semibold sm:col-span-2">2. Review profile details</h2>
            <div><label className="label-text">Full name</label><input className="input-field" value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" /></div>
            <div><label className="label-text">Graduation year</label><input className="input-field" value={gradYear} onChange={(e) => setGradYear(e.target.value)} placeholder="e.g. 2028" /></div>
            <div className="sm:col-span-2"><label className="label-text">Education / Degree</label><input className="input-field" value={education} onChange={(e) => setEducation(e.target.value)} placeholder="e.g. B.Tech AI & Data Science" /></div>
            <div className="sm:col-span-2"><label className="label-text">University / College</label><input className="input-field" value={university} onChange={(e) => setUniversity(e.target.value)} /></div>
          </div>
        )}
        {step === 3 && (
          <div className="space-y-3">
            <h2 className="font-display text-lg font-semibold">3. Preferred domains & roles</h2>
            <div className="flex flex-wrap gap-2">
              {DOMAIN_OPTIONS.map((d) => (
                <button key={d} type="button" onClick={() => toggleDomain(d)} className={`rounded-full border px-3 py-1 text-xs font-medium ${domains.includes(d) ? "border-[#B84468] bg-[#B84468] text-white" : "border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]"}`}>
                  {d}
                </button>
              ))}
            </div>
          </div>
        )}
        {step === 4 && (
          <div className="space-y-3">
            <h2 className="font-display text-lg font-semibold">4. Location & work preferences</h2>
            <div><label className="label-text">Preferred location / country</label><input className="input-field" value={location} onChange={(e) => setLocation(e.target.value)} /></div>
            <div className="flex gap-2">
              {["remote", "hybrid", "onsite"].map((w) => (
                <button key={w} type="button" onClick={() => toggleWork(w)} className={`rounded-full border px-3 py-1 text-xs capitalize ${workPrefs.includes(w) ? "border-[#B84468] bg-[#F9E4EA] text-[#B84468] dark:bg-[#2B1E23]" : "border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]"}`}>
                  {w}
                </button>
              ))}
            </div>
          </div>
        )}
        {step === 5 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <h2 className="font-display text-lg font-semibold sm:col-span-2">5. Compensation & availability</h2>
            <div><label className="label-text">Minimum stipend (INR/month, optional)</label><input type="number" className="input-field" value={minStipend} onChange={(e) => setMinStipend(e.target.value)} placeholder="e.g. 15000" /></div>
            <div><label className="label-text">Availability</label><input className="input-field" value={availability} onChange={(e) => setAvailability(e.target.value)} placeholder="Immediate" /></div>
          </div>
        )}
        {step === 6 && (
          <div className="space-y-2">
            <h2 className="font-display text-lg font-semibold">6. Gmail OAuth (optional)</h2>
            <p className="text-sm text-[#68716E]">You can connect Gmail later from <strong>Integrations</strong>. Initial permission is limited strictly to <code className="font-mono text-xs">gmail.send</code>, and no email is ever sent without your approval.</p>
          </div>
        )}
        {step === 7 && (
          <div className="space-y-2">
            <h2 className="font-display text-lg font-semibold flex items-center gap-2"><Compass className="w-5 h-5 text-[#B84468]" /> 7. Ready to launch Discovery</h2>
            <p className="text-sm text-[#68716E]">Your editable profile is saved locally in SQLite and can be updated anytime in <strong>My Profile</strong>.</p>
          </div>
        )}

        <div className="flex justify-between pt-4 border-t border-[#EDE4E7] dark:border-[#322A2E]">
          <button onClick={() => setStep((s) => Math.max(1, s - 1))} disabled={step === 1} className="btn-secondary text-xs">
            <ArrowLeft className="w-3.5 h-3.5" /> Back
          </button>
          {step < 7 ? (
            <button onClick={() => setStep((s) => s + 1)} className="btn-primary text-xs">
              Next <ArrowRight className="w-3.5 h-3.5" />
            </button>
          ) : (
            <button onClick={finish} disabled={saving} className="btn-primary text-xs">
              {saving ? "Saving..." : "Save & Open Overview"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
