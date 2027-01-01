import React, { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { api } from "../api/client";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";

export const ProfilePage: React.FC = () => {
  const [profile, setProfile] = useState<Record<string, unknown>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.getProfile().then(setProfile).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);

  const setField = (k: string, v: unknown) => setProfile((p) => ({ ...p, [k]: v }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await api.saveProfile(profile);
      setProfile(updated);
      setNotice("Profile saved. Your greeting and eligibility checks will use these values.");
    } catch (err: unknown) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingBlock rows={5} />;

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="font-display text-[20px] font-semibold tracking-tight">My Profile</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Editable candidate profile stored locally in SQLite — never permanently hardcoded.
        </p>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && <div className="rounded-[12px] border border-[#079669]/25 bg-[#079669]/10 px-4 py-2 text-xs text-[#079669]">{notice}</div>}

      <form onSubmit={save} className="card p-6 grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label className="label-text">Full name</label>
          <input className="input-field" value={String(profile.name || "")} onChange={(e) => setField("name", e.target.value)} placeholder="Sanapala Chakradhar" />
        </div>
        <div>
          <label className="label-text">Graduation year</label>
          <input className="input-field" value={String(profile.graduation_year || "")} onChange={(e) => setField("graduation_year", e.target.value)} placeholder="2028" />
        </div>
        <div className="sm:col-span-2">
          <label className="label-text">Education</label>
          <input className="input-field" value={String(profile.education || "")} onChange={(e) => setField("education", e.target.value)} placeholder="B.Tech Artificial Intelligence and Data Science" />
        </div>
        <div className="sm:col-span-2">
          <label className="label-text">University</label>
          <input className="input-field" value={String(profile.university || "")} onChange={(e) => setField("university", e.target.value)} placeholder="Amrita Vishwa Vidyapeetham, Nagercoil" />
        </div>
        <div>
          <label className="label-text">Primary interest</label>
          <input className="input-field" value={String(profile.primary_interest || "")} onChange={(e) => setField("primary_interest", e.target.value)} placeholder="Data Analyst" />
        </div>
        <div>
          <label className="label-text">Secondary interest</label>
          <input className="input-field" value={String(profile.secondary_interest || "")} onChange={(e) => setField("secondary_interest", e.target.value)} placeholder="AI Engineer" />
        </div>
        <div>
          <label className="label-text">Location preference</label>
          <input className="input-field" value={String(profile.location || "India")} onChange={(e) => setField("location", e.target.value)} />
        </div>
        <div>
          <label className="label-text">Availability</label>
          <input className="input-field" value={String(profile.availability || "")} onChange={(e) => setField("availability", e.target.value)} placeholder="Immediate" />
        </div>
        <div className="sm:col-span-2 flex justify-end pt-2 border-t border-[#EDE4E7] dark:border-[#322A2E]">
          <button type="submit" disabled={saving} className="btn-primary text-xs">
            <Save className="w-3.5 h-3.5" /> {saving ? "Saving..." : "Save Profile"}
          </button>
        </div>
      </form>
    </div>
  );
};
