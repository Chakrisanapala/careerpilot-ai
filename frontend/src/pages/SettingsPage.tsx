import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Bell,
  Download,
  Lock,
  LogOut,
  Mail,
  Monitor,
  Moon,
  Palette,
  Save,
  Settings2,
  Shield,
  SlidersHorizontal,
  Sun,
  Trash2,
  User,
} from "lucide-react";
import { api } from "../api/client";
import { ConfigBadge } from "../components/Badges";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import type { GmailStatus } from "../types";

type TabId =
  | "personal"
  | "preferences"
  | "security"
  | "accounts"
  | "notifications"
  | "appearance"
  | "privacy"
  | "advanced";

const NAV_TABS: { id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "personal", label: "Personal Information", icon: User },
  { id: "preferences", label: "Career Preferences", icon: SlidersHorizontal },
  { id: "security", label: "Account & Security", icon: Lock },
  { id: "accounts", label: "Connected Accounts", icon: Mail },
  { id: "notifications", label: "Notifications", icon: Bell },
  { id: "appearance", label: "Appearance", icon: Palette },
  { id: "privacy", label: "Privacy & Data", icon: Shield },
  { id: "advanced", label: "Advanced Settings", icon: Settings2 },
];

export const SettingsPage: React.FC = () => {
  const { user, profile, refreshAuth, logout } = useAuth();
  const { themeMode, setThemeMode } = useTheme();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const initialTab = (params.get("tab") as TabId) || "personal";
  const [tab, setTab] = useState<TabId>(NAV_TABS.some((t) => t.id === initialTab) ? initialTab : "personal");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);

  // Personal + Preferences
  const [displayName, setDisplayName] = useState(String(profile.display_name || user?.full_name || ""));
  const [education, setEducation] = useState(String(profile.education || ""));
  const [university, setUniversity] = useState(String(profile.university || ""));
  const [gradYear, setGradYear] = useState(String(profile.graduation_year || ""));
  const [roles, setRoles] = useState(((profile.preferred_roles as string[]) || []).join(", "));
  const [domains, setDomains] = useState(((profile.preferred_domains as string[]) || []).join(", "));
  const [locations, setLocations] = useState(((profile.preferred_locations as string[]) || ["India"]).join(", "));
  const [workModes, setWorkModes] = useState<string[]>((profile.preferred_work_modes as string[]) || ["remote", "hybrid", "onsite"]);
  const [expLevel, setExpLevel] = useState(String(profile.experience_level || "student_fresher"));
  const [excludeSenior, setExcludeSenior] = useState(Boolean(profile.exclude_senior ?? true));
  const [excludeSuspicious, setExcludeSuspicious] = useState(Boolean(profile.exclude_suspicious ?? true));
  const [excludeUnpaid, setExcludeUnpaid] = useState(Boolean(profile.exclude_unpaid ?? false));
  const [notifEnabled, setNotifEnabled] = useState(Boolean(profile.notifications_enabled ?? true));

  // Security
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confPw, setConfPw] = useState("");
  const [sessions, setSessions] = useState<{ id: number; user_agent: string; ip_address: string; is_current: boolean; last_seen_at: string }[]>([]);

  // Connected Gmail
  const [gmail, setGmail] = useState<GmailStatus | null>(null);

  // Delete Account
  const [delPw, setDelPw] = useState("");
  const [delConfirm, setDelConfirm] = useState(false);

  // Advanced
  const [sysSettings, setSysSettings] = useState<Awaited<ReturnType<typeof api.getSettings>> | null>(null);
  const [ghBoards, setGhBoards] = useState("");
  const [leverSlugs, setLeverSlugs] = useState("");
  const [careerUrls, setCareerUrls] = useState("");

  useEffect(() => {
    if (tab === "security") api.authSessions().then(setSessions).catch(() => {});
    if (tab === "accounts") api.gmailStatus().then(setGmail).catch(() => {});
    if (tab === "advanced") {
      api
        .getSettings()
        .then((res) => {
          setSysSettings(res);
          const p = res.preferences;
          setGhBoards(((p.greenhouse_boards as string[]) || []).join(", "));
          setLeverSlugs(((p.lever_companies as string[]) || []).join(", "));
          setCareerUrls(((p.company_career_urls as string[]) || []).join("\n"));
        })
        .catch(() => {});
    }
  }, [tab]);

  const selectTab = (t: TabId) => {
    setTab(t);
    setParams({ tab: t }, { replace: true });
    setError("");
    setNotice("");
  };

  const saveProfileFields = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api.authUpdateProfile({
        display_name: displayName.trim(),
        education,
        university,
        graduation_year: gradYear,
        experience_level: expLevel,
        preferred_roles: roles.split(",").map((s) => s.trim()).filter(Boolean),
        preferred_domains: domains.split(",").map((s) => s.trim()).filter(Boolean),
        preferred_locations: locations.split(",").map((s) => s.trim()).filter(Boolean),
        preferred_work_modes: workModes,
        exclude_senior: excludeSenior,
        exclude_suspicious: excludeSuspicious,
        exclude_unpaid: excludeUnpaid,
        notifications_enabled: notifEnabled,
      });
      await refreshAuth();
      setNotice("Profile and preferences saved. Personalized recommendations recalculated.");
    } catch (err: unknown) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api.authChangePassword(curPw, newPw, confPw);
      setCurPw(""); setNewPw(""); setConfPw("");
      setNotice("Password updated. Other active sessions were signed out.");
    } catch (err: unknown) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleExport = async () => {
    try {
      const data = await api.authExportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "careerpilot_my_data.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      setError((err as Error).message);
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.authDeleteAccount(delPw, delConfirm);
      await logout();
      navigate("/signin", { replace: true });
    } catch (err: unknown) {
      setError((err as Error).message);
    }
  };

  const handleSaveAdvanced = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.updateSettings({
        greenhouse_boards: ghBoards.split(",").map((x) => x.trim()).filter(Boolean),
        lever_companies: leverSlugs.split(",").map((x) => x.trim()).filter(Boolean),
        company_career_urls: careerUrls.split(/\r?\n/).map((x) => x.trim()).filter(Boolean),
      });
      setNotice("Advanced source settings saved.");
    } catch (err: unknown) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleGmailConnect = async (replyTracking = false) => {
    setError("");
    try {
      const res = await api.gmailConnectUrl(replyTracking);
      window.location.href = res.authorization_url;
    } catch (err: unknown) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="space-y-4 max-w-[1200px]">
      <div>
        <h1 className="page-title">Settings</h1>
        <p className="meta-text">Manage your profile, career preferences, security, Gmail integration, and advanced diagnostics.</p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError("")} />}
      {notice && (
        <div className="rounded-[10px] px-3.5 py-2 text-[12.5px]" style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}>
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-start">
        <nav className="card p-2 md:col-span-3 space-y-0.5">
          {NAV_TABS.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => selectTab(id)}
                className="w-full flex items-center gap-2 rounded-[8px] px-3 py-2 text-[13px] text-left transition-colors"
                style={{
                  backgroundColor: active ? "var(--pink-active)" : undefined,
                  color: active ? "var(--text-primary)" : "var(--text-secondary)",
                  fontWeight: active ? 600 : 500,
                }}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{label}</span>
              </button>
            );
          })}
        </nav>

        <div className="md:col-span-9 card p-5 space-y-4">
          {tab === "personal" && (
            <form onSubmit={saveProfileFields} className="space-y-4">
              <h2 className="section-title">Personal Information</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label-text">Display Name (used in greetings)</label>
                  <input className="input-field" value={displayName} onChange={(e) => setDisplayName(e.target.value)} required />
                </div>
                <div>
                  <label className="label-text">Account Email</label>
                  <input className="input-field opacity-70" value={user?.email || ""} disabled />
                </div>
                <div>
                  <label className="label-text">Education / Degree</label>
                  <input className="input-field" value={education} onChange={(e) => setEducation(e.target.value)} />
                </div>
                <div>
                  <label className="label-text">Graduation Year</label>
                  <input className="input-field" value={gradYear} onChange={(e) => setGradYear(e.target.value)} />
                </div>
                <div className="sm:col-span-2">
                  <label className="label-text">University / College</label>
                  <input className="input-field" value={university} onChange={(e) => setUniversity(e.target.value)} />
                </div>
              </div>
              <button type="submit" disabled={saving} className="btn-primary btn-sm">
                <Save className="w-3.5 h-3.5" /> {saving ? "Saving..." : "Save Changes"}
              </button>
            </form>
          )}

          {tab === "preferences" && (
            <form onSubmit={saveProfileFields} className="space-y-4">
              <h2 className="section-title">Career Preferences & Exclusions</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label-text">Preferred Roles (comma-separated)</label>
                  <input className="input-field" value={roles} onChange={(e) => setRoles(e.target.value)} placeholder="Data Analyst, AI Engineer" />
                </div>
                <div>
                  <label className="label-text">Preferred Domains (comma-separated)</label>
                  <input className="input-field" value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="Data & AI, Software Engineering" />
                </div>
                <div>
                  <label className="label-text">Preferred Locations</label>
                  <input className="input-field" value={locations} onChange={(e) => setLocations(e.target.value)} placeholder="India, Bengaluru" />
                </div>
                <div>
                  <label className="label-text">Experience Level</label>
                  <select className="input-field" value={expLevel} onChange={(e) => setExpLevel(e.target.value)}>
                    <option value="student_fresher">Student / Fresher</option>
                    <option value="experienced">Experienced</option>
                  </select>
                </div>
              </div>
              <div className="flex flex-wrap gap-4 text-[12.5px]">
                {["remote", "hybrid", "onsite"].map((m) => (
                  <label key={m} className="inline-flex items-center gap-1.5 capitalize">
                    <input
                      type="checkbox"
                      checked={workModes.includes(m)}
                      onChange={() => setWorkModes((prev) => (prev.includes(m) ? prev.filter((x) => x !== m) : [...prev, m]))}
                    />
                    {m}
                  </label>
                ))}
              </div>
              <div className="space-y-2 pt-2 text-[12.5px]" style={{ borderTop: "1px solid var(--divider-color)" }}>
                <label className="flex items-center gap-2"><input type="checkbox" checked={excludeSenior} onChange={(e) => setExcludeSenior(e.target.checked)} /> Exclude senior, director, and principal roles from recommendations</label>
                <label className="flex items-center gap-2"><input type="checkbox" checked={excludeSuspicious} onChange={(e) => setExcludeSuspicious(e.target.checked)} /> Exclude suspicious & fee-based listings</label>
                <label className="flex items-center gap-2"><input type="checkbox" checked={excludeUnpaid} onChange={(e) => setExcludeUnpaid(e.target.checked)} /> Exclude unpaid internships</label>
              </div>
              <button type="submit" disabled={saving} className="btn-primary btn-sm">
                <Save className="w-3.5 h-3.5" /> {saving ? "Saving..." : "Save & Recalculate Matches"}
              </button>
            </form>
          )}

          {tab === "security" && (
            <div className="space-y-5">
              <div className="space-y-3">
                <h2 className="section-title">Change Password</h2>
                <form onSubmit={handleChangePassword} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div><label className="label-text">Current Password</label><input type="password" required className="input-field" value={curPw} onChange={(e) => setCurPw(e.target.value)} /></div>
                  <div><label className="label-text">New Password</label><input type="password" required minLength={8} className="input-field" value={newPw} onChange={(e) => setNewPw(e.target.value)} /></div>
                  <div><label className="label-text">Confirm New</label><input type="password" required minLength={8} className="input-field" value={confPw} onChange={(e) => setConfPw(e.target.value)} /></div>
                  <div className="sm:col-span-3"><button type="submit" disabled={saving} className="btn-primary btn-sm">Update Password</button></div>
                </form>
              </div>

              <div className="space-y-2.5 pt-3" style={{ borderTop: "1px solid var(--divider-color)" }}>
                <div className="flex items-center justify-between">
                  <h3 className="card-title">Active Sessions</h3>
                  <button
                    type="button"
                    onClick={async () => { await api.authLogoutAll(); await logout(); navigate("/signin", { replace: true }); }}
                    className="btn-secondary btn-sm"
                  >
                    <LogOut className="w-3.5 h-3.5" /> Sign out all devices
                  </button>
                </div>
                {sessions.map((s) => (
                  <div key={s.id} className="rounded-[9px] border px-3 py-2 flex items-center justify-between text-[12px]" style={{ borderColor: "var(--border-color)" }}>
                    <div>
                      <p className="font-medium truncate max-w-md">{s.user_agent} {s.is_current && <span className="ml-1 rounded px-1.5 py-0.5 text-[10px]" style={{ backgroundColor: "var(--pink-active)", color: "var(--pink-accent)" }}>Current</span>}</p>
                      <p className="meta-text">{s.ip_address} · Last active {new Date(s.last_seen_at).toLocaleString()}</p>
                    </div>
                    {!s.is_current && (
                      <button
                        type="button"
                        onClick={async () => { await api.authRevokeSession(s.id); setSessions((prev) => prev.filter((x) => x.id !== s.id)); }}
                        className="btn-ghost btn-sm"
                      >
                        Revoke
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "accounts" && (
            <div className="space-y-4">
              <h2 className="section-title">Connected Gmail Account</h2>
              <p className="meta-text">
                Gmail OAuth for sending job applications is strictly separate from your CareerPilot website login. Initial permission requests <code className="font-mono">gmail.send</code> only.
              </p>
              {!gmail ? (
                <LoadingBlock rows={2} />
              ) : (
                <div className="rounded-[10px] border p-4 space-y-3" style={{ borderColor: "var(--border-color)" }}>
                  <div className="flex items-center justify-between">
                    <span className="card-title">Gmail OAuth Status</span>
                    <ConfigBadge status={gmail.oauth_configured ? (gmail.connected ? "ready" : "optional_disabled") : "configuration_required"} />
                  </div>
                  {gmail.connected && gmail.account ? (
                    <div className="space-y-2 text-[12.5px]">
                      <p>Connected: <strong>{gmail.account.email}</strong></p>
                      <p className="meta-text">Daily quota used: {gmail.account.daily_sent_count} / {gmail.daily_send_limit} · Reply tracking: {gmail.account.reply_tracking_enabled ? "Authorized" : "Not authorized"}</p>
                      <div className="flex flex-wrap gap-2 pt-1">
                        {!gmail.account.reply_tracking_enabled && (
                          <button type="button" onClick={() => handleGmailConnect(true)} className="btn-secondary btn-sm">Authorize Reply Tracking</button>
                        )}
                        <button type="button" onClick={async () => { await api.gmailDisconnect(); setGmail(await api.gmailStatus()); }} className="btn-danger btn-sm">Disconnect Gmail</button>
                      </div>
                    </div>
                  ) : gmail.oauth_configured ? (
                    <button type="button" onClick={() => handleGmailConnect(false)} className="btn-primary btn-sm">Connect Gmail Account</button>
                  ) : (
                    <p className="text-[12.5px]" style={{ color: "var(--status-warn-text)" }}>{gmail.setup_note}</p>
                  )}
                  {gmail.dry_run && (
                    <p className="text-[12px]" style={{ color: "var(--text-muted)" }}>
                      Safety safeguard active: <code>GMAIL_DRY_RUN=true</code> — sending previews locally without transmitting real emails.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          {tab === "notifications" && (
            <form onSubmit={saveProfileFields} className="space-y-4">
              <h2 className="section-title">Notifications</h2>
              <label className="flex items-center gap-2 text-[13px]">
                <input type="checkbox" checked={notifEnabled} onChange={(e) => setNotifEnabled(e.target.checked)} />
                Show in-app career match and verification updates
              </label>
              <button type="submit" disabled={saving} className="btn-primary btn-sm">Save</button>
            </form>
          )}

          {tab === "appearance" && (
            <div className="space-y-4">
              <h2 className="section-title">Appearance</h2>
              <div className="grid grid-cols-3 gap-3 max-w-md">
                {([
                  { id: "light", label: "Soft Pink Light", icon: Sun },
                  { id: "dark", label: "Dark Mode", icon: Moon },
                  { id: "system", label: "System", icon: Monitor },
                ] as const).map(({ id, label, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setThemeMode(id)}
                    className="rounded-[10px] border p-3 flex flex-col items-center gap-1.5 text-[12px] font-medium transition-colors"
                    style={{
                      backgroundColor: themeMode === id ? "var(--pink-active)" : "var(--bg-card)",
                      borderColor: themeMode === id ? "var(--pink-border-active)" : "var(--border-color)",
                      color: themeMode === id ? "var(--pink-accent)" : "var(--text-secondary)",
                    }}
                  >
                    <Icon className="w-4 h-4" />
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {tab === "privacy" && (
            <div className="space-y-5">
              <div className="space-y-2">
                <h2 className="section-title">Export Personal Data</h2>
                <p className="meta-text">Download a JSON archive containing strictly your own profile, resumes, saved jobs, and applications.</p>
                <button type="button" onClick={handleExport} className="btn-secondary btn-sm">
                  <Download className="w-3.5 h-3.5" /> Export My Data (JSON)
                </button>
              </div>
              <form onSubmit={handleDeleteAccount} className="space-y-3 pt-4" style={{ borderTop: "1px solid var(--divider-color)" }}>
                <h3 className="card-title" style={{ color: "var(--status-risk-text)" }}>Delete Account</h3>
                <p className="meta-text">Permanently removes your account, sessions, uploaded resumes, saved jobs, and application records.</p>
                <input type="password" required placeholder="Confirm your current password" className="input-field max-w-sm" value={delPw} onChange={(e) => setDelPw(e.target.value)} />
                <label className="flex items-center gap-2 text-[12.5px]">
                  <input type="checkbox" checked={delConfirm} onChange={(e) => setDelConfirm(e.target.checked)} />
                  I understand this action cannot be undone.
                </label>
                <button type="submit" disabled={!delConfirm || !delPw} className="btn-danger btn-sm">
                  <Trash2 className="w-3.5 h-3.5" /> Delete My Account
                </button>
              </form>
            </div>
          )}

          {tab === "advanced" && (
            <div className="space-y-5">
              <h2 className="section-title">Advanced Settings & Diagnostics</h2>
              {!sysSettings ? (
                <LoadingBlock rows={4} />
              ) : (
                <>
                  <form onSubmit={handleSaveAdvanced} className="space-y-3">
                    <div>
                      <label className="label-text">Greenhouse Public Board Tokens (comma-separated)</label>
                      <input className="input-field font-mono text-[12px]" value={ghBoards} onChange={(e) => setGhBoards(e.target.value)} />
                    </div>
                    <div>
                      <label className="label-text">Lever Public Company Slugs (comma-separated)</label>
                      <input className="input-field font-mono text-[12px]" value={leverSlugs} onChange={(e) => setLeverSlugs(e.target.value)} />
                    </div>
                    <div>
                      <label className="label-text">Official Career Page URLs (one per line)</label>
                      <textarea className="input-field font-mono text-[12px] min-h-[72px]" value={careerUrls} onChange={(e) => setCareerUrls(e.target.value)} />
                    </div>
                    <button type="submit" disabled={saving} className="btn-primary btn-sm">Save Sources</button>
                  </form>

                  <div className="space-y-1.5 pt-3" style={{ borderTop: "1px solid var(--divider-color)" }}>
                    <h3 className="card-title">Job Discovery Source Status</h3>
                    {sysSettings.job_sources.map((src) => (
                      <div key={src.id} className="flex items-center justify-between text-[12px] py-1.5 divider-b last:border-0">
                        <span>{src.name} <code className="meta-text font-mono">({src.id})</code></span>
                        <ConfigBadge status={src.status} />
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
