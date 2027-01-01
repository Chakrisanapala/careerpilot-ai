import React, { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { api } from "../api/client";
import { ConfigBadge } from "../components/Badges";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<Awaited<ReturnType<typeof api.getSettings>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [defaultLocation, setDefaultLocation] = useState("India");
  const [defaultDomain, setDefaultDomain] = useState("");
  const [greenhouseBoards, setGreenhouseBoards] = useState("");
  const [leverCompanies, setLeverCompanies] = useState("");
  const [careerUrls, setCareerUrls] = useState("");
  const [llmProvider, setLlmProvider] = useState("auto");

  useEffect(() => {
    api.getSettings()
      .then((res) => {
        setSettings(res);
        const p = res.preferences;
        setDefaultLocation(String(p.default_location || "India"));
        setDefaultDomain(String(p.default_domain || ""));
        setGreenhouseBoards(((p.greenhouse_boards as string[]) || []).join(", "));
        setLeverCompanies(((p.lever_companies as string[]) || []).join(", "));
        setCareerUrls(((p.company_career_urls as string[]) || []).join("\n"));
        setLlmProvider(String(p.preferred_llm_provider || "auto"));
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api.updateSettings({
        default_location: defaultLocation,
        default_domain: defaultDomain,
        greenhouse_boards: greenhouseBoards.split(",").map((x) => x.trim()).filter(Boolean),
        lever_companies: leverCompanies.split(",").map((x) => x.trim()).filter(Boolean),
        company_career_urls: careerUrls.split(/\r?\n/).map((x) => x.trim()).filter(Boolean),
        preferred_llm_provider: llmProvider,
      });
      setNotice("Preferences saved. API keys and OAuth secrets remain strictly in your local .env file.");
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingBlock rows={6} />;
  if (!settings) return <ErrorBanner message={error || "Failed to load settings."} />;

  const env = settings.environment_status as Record<string, boolean | string | number>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-[20px] font-semibold tracking-tight">Settings & Integrations</h1>
        <p className="text-sm text-[#68716E] dark:text-[#9A8F94]">
          Secrets are never displayed or stored in the database — configure them in <code className="font-mono text-xs">.env</code>.
        </p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/40 px-4 py-2.5 text-sm text-emerald-800 dark:text-emerald-200">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleSave} className="card p-5 space-y-4">
          <h2 className="text-sm font-semibold">Discovery & Generator Preferences</h2>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label-text">Default Location</label>
              <input className="input-field" value={defaultLocation} onChange={(e) => setDefaultLocation(e.target.value)} />
            </div>
            <div>
              <label className="label-text">Default Domain</label>
              <input className="input-field" value={defaultDomain} onChange={(e) => setDefaultDomain(e.target.value)} placeholder="All domains" />
            </div>
          </div>
          <div>
            <label className="label-text">Preferred Email Generator</label>
            <select className="input-field" value={llmProvider} onChange={(e) => setLlmProvider(e.target.value)}>
              <option value="auto">Auto (Gemini → OpenAI-Compatible → Template)</option>
              <option value="gemini">Gemini API</option>
              <option value="openai_compatible">OpenAI-Compatible</option>
              <option value="template">Local Grounded Template</option>
            </select>
          </div>
          <div>
            <label className="label-text">Greenhouse Public Board Tokens (comma-separated)</label>
            <input className="input-field font-mono text-xs" value={greenhouseBoards} onChange={(e) => setGreenhouseBoards(e.target.value)} placeholder="e.g. stripe, databricks" />
          </div>
          <div>
            <label className="label-text">Lever Public Company Slugs (comma-separated)</label>
            <input className="input-field font-mono text-xs" value={leverCompanies} onChange={(e) => setLeverCompanies(e.target.value)} placeholder="e.g. cred, meesho" />
          </div>
          <div>
            <label className="label-text">Official Company Career URLs (JSON-LD, one per line)</label>
            <textarea className="input-field min-h-[84px] font-mono text-xs" value={careerUrls} onChange={(e) => setCareerUrls(e.target.value)} placeholder="https://example.com/careers" />
          </div>
          <button type="submit" disabled={saving} className="btn-primary text-xs">
            <Save className="w-4 h-4" /> {saving ? "Saving..." : "Save Preferences"}
          </button>
        </form>

        <div className="space-y-6">
          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold">Environment Secret Status (Read-Only)</h2>
            <div className="divide-y divide-[#F0E8EB] dark:divide-[#2B2427] text-xs">
              {[
                ["TOKEN_ENCRYPTION_KEY (Fernet at rest)", !!env.token_encryption_key_set],
                ["Gmail OAuth (GOOGLE_CLIENT_ID/SECRET)", !!env.gmail_oauth_configured],
                ["Gemini API (GEMINI_API_KEY)", !!env.gemini_configured],
                ["OpenAI-Compatible LLM", !!env.openai_compat_configured],
                ["Adzuna India API", !!env.adzuna_configured],
                ["RapidAPI JSearch", !!env.jsearch_configured],
                ["SerpAPI Google Jobs", !!env.serpapi_configured],
              ].map(([label, ok]) => (
                <div key={String(label)} className="py-2 flex items-center justify-between">
                  <span>{label}</span>
                  <ConfigBadge status={ok ? "ready" : "configuration_required"} />
                </div>
              ))}
            </div>
            <p className="text-[11px] text-[#68716E]">
              Active LLM provider: <code className="font-mono">{String(env.active_llm_provider)}</code> · Scheduler: <code className="font-mono">{settings.scheduler.running ? "running" : "stopped"}</code>
            </p>
          </div>

          <div className="card p-5 space-y-2">
            <h2 className="text-sm font-semibold">Registered Job Discovery Sources</h2>
            {settings.job_sources.map((src) => (
              <div key={src.id} className="flex items-center justify-between text-xs py-1.5 border-b last:border-0 border-[#F0E8EB] dark:border-[#322A2E]">
                <div>
                  <p className="font-medium">{src.name}</p>
                  <p className="text-slate-400 font-mono text-[11px]">{src.id} {src.requires_key ? "· API key required" : "· keyless"}</p>
                </div>
                <ConfigBadge status={src.status} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
