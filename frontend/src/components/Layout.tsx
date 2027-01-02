import React, { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Bell,
  Bookmark,
  Bot,
  Briefcase,
  ChevronLeft,
  ChevronRight,
  Compass,
  FileText,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Search,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { type ThemeMode, useTheme } from "../context/ThemeContext";
import type { GmailStatus } from "../types";
import { BrandLogo } from "./BrandLogo";
import { CommandPalette } from "./CommandPalette";

// Clean 8-item simplified SaaS navigation
const MAIN_NAV = [
  { to: "/overview", label: "Dashboard", icon: LayoutDashboard },
  { to: "/discover", label: "Discover Jobs", icon: Compass },
  { to: "/saved", label: "Saved Jobs", icon: Bookmark },
  { to: "/applications", label: "Applications", icon: Briefcase },
  { to: "/resumes", label: "My Resumes", icon: FileText },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
];

const BOTTOM_NAV = [
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/help", label: "Help", icon: HelpCircle },
];

export const Layout: React.FC = () => {
  const { themeMode, setThemeMode } = useTheme();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("cp_sidebar_collapsed") === "true");
  const [cmdOpen, setCmdOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [acctMenuOpen, setAcctMenuOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState("");
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [briefNotice, setBriefNotice] = useState<string[]>([]);

  useEffect(() => {
    localStorage.setItem("cp_sidebar_collapsed", String(collapsed));
  }, [collapsed]);

  useEffect(() => {
    api.gmailStatus().then(setGmail).catch(() => setGmail(null));
    api.careerBrief().then((b) => setBriefNotice(b.summary_lines || [])).catch(() => {});
  }, [user?.id]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const cycleTheme = () => {
    const order: ThemeMode[] = ["light", "dark", "system"];
    setThemeMode(order[(order.indexOf(themeMode) + 1) % order.length]);
  };

  const displayName = (user?.display_name || user?.full_name || "Account").trim();
  const initials = displayName
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("") || "CP";

  const handleLogout = async () => {
    setAcctMenuOpen(false);
    await logout();
    navigate("/signin", { replace: true });
  };

  const renderLink = ({ to, label, icon: Icon }: { to: string; label: string; icon: React.ComponentType<{ className?: string }> }) => (
    <NavLink
      key={to}
      to={to}
      onClick={() => setSidebarOpen(false)}
      title={collapsed ? label : undefined}
      className={({ isActive }) =>
        `flex items-center gap-2.5 rounded-[9px] px-2.5 transition-colors duration-150 ${
          collapsed ? "justify-center" : ""
        } ${isActive ? "font-semibold" : "font-medium hover:bg-[var(--pink-hover)]"}`
      }
      style={({ isActive }) => ({
        height: 36,
        fontSize: 13,
        backgroundColor: isActive ? "var(--pink-active)" : undefined,
        color: isActive ? "var(--text-primary)" : "var(--text-secondary)",
      })}
    >
      <Icon className="w-[16px] h-[16px] shrink-0" />
      {!collapsed && <span className="truncate">{label}</span>}
    </NavLink>
  );

  return (
    <div className="min-h-screen flex overflow-x-clip" style={{ backgroundColor: "var(--bg-main)" }}>
      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />

      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Clean Collapsible White Sidebar (~210px / ~64px) */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen shrink-0 flex flex-col transition-all duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
        style={{
          width: collapsed ? 64 : 210,
          backgroundColor: "var(--bg-sidebar)",
          borderRight: "1px solid var(--border-color)",
        }}
      >
        <div
          className="h-[56px] px-3.5 flex items-center justify-between gap-2 shrink-0"
          style={{ borderBottom: "1px solid var(--divider-color)" }}
        >
          <Link to="/overview" className="min-w-0">
            <BrandLogo size={26} compact={collapsed} />
          </Link>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="hidden lg:inline-flex p-1 rounded-md transition-colors hover:bg-[var(--pink-hover)]"
            style={{ color: "var(--text-muted)" }}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
          <button
            className="lg:hidden p-1 rounded-md"
            style={{ color: "var(--text-muted)" }}
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 px-2.5 py-3 space-y-1 overflow-y-auto" aria-label="Main navigation">
          {MAIN_NAV.map(renderLink)}
        </nav>

        <div className="px-2.5 py-2 space-y-1" style={{ borderTop: "1px solid var(--divider-color)" }}>
          {BOTTOM_NAV.map(renderLink)}
        </div>

        {/* Compact User Profile & Account Menu */}
        <div className="p-2.5 relative" style={{ borderTop: "1px solid var(--divider-color)" }}>
          <button
            type="button"
            onClick={() => setAcctMenuOpen((v) => !v)}
            className={`w-full flex items-center gap-2.5 rounded-[9px] px-2 py-1.5 text-left transition-colors hover:bg-[var(--pink-hover)] ${
              collapsed ? "justify-center" : ""
            }`}
            aria-label="Account menu"
          >
            <div
              className="w-7 h-7 rounded-full text-[11px] font-semibold flex items-center justify-center shrink-0"
              style={{ backgroundColor: "var(--pink-primary)", color: "var(--pink-accent)" }}
            >
              {initials}
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="text-[12.5px] font-medium truncate" style={{ color: "var(--text-primary)" }}>{displayName}</p>
                <p className="text-[11px] truncate" style={{ color: "var(--text-muted)" }}>{user?.email || ""}</p>
              </div>
            )}
          </button>

          {acctMenuOpen && (
            <div
              className="card absolute bottom-14 left-2.5 right-2.5 z-50 p-1.5 shadow-lg space-y-0.5 text-[12.5px]"
              style={{ minWidth: 170 }}
            >
              <Link
                to="/settings"
                onClick={() => setAcctMenuOpen(false)}
                className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 hover:bg-[var(--pink-hover)]"
              >
                <Settings className="w-3.5 h-3.5" /> Account & Settings
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2 rounded-lg px-2.5 py-1.5 hover:bg-[var(--status-risk-bg)] text-left"
                style={{ color: "var(--status-risk-text)" }}
              >
                <LogOut className="w-3.5 h-3.5" /> Sign out
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header
          className="sticky top-0 z-20 h-[56px] px-4 lg:px-5 flex items-center justify-between gap-3 shrink-0"
          style={{
            backgroundColor: "var(--bg-topbar)",
            borderBottom: "1px solid var(--border-color)",
          }}
        >
          <div className="flex items-center gap-2.5 flex-1 max-w-md min-w-0">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded-lg hover:bg-[var(--pink-hover)]"
              aria-label="Open navigation"
            >
              <Menu className="w-[18px] h-[18px]" />
            </button>
            <div className="relative flex-1 min-w-0 hidden sm:block">
              <Search className="w-4 h-4 absolute left-3 top-2.5" style={{ color: "var(--text-muted)" }} />
              <input
                value={globalSearch}
                onChange={(e) => setGlobalSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && globalSearch.trim()) {
                    navigate(`/discover?q=${encodeURIComponent(globalSearch.trim())}`);
                  }
                }}
                placeholder="Search jobs, companies, skills..."
                className="w-full rounded-[9px] pl-9 pr-14 text-[13px] focus:outline-none transition-colors"
                style={{
                  height: 36,
                  backgroundColor: "var(--bg-main)",
                  border: "1px solid var(--border-color)",
                  color: "var(--text-primary)",
                }}
              />
              <button
                type="button"
                onClick={() => setCmdOpen(true)}
                className="absolute right-2 top-1.5 rounded px-1.5 py-0.5 text-[10px] font-mono"
                style={{
                  backgroundColor: "var(--bg-card)",
                  border: "1px solid var(--border-color)",
                  color: "var(--text-muted)",
                }}
                title="Open Command Palette (Ctrl+K)"
              >
                Ctrl K
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {gmail?.dry_run && (
              <span
                className="hidden md:inline-flex items-center rounded-full px-2.5 py-0.5 text-[11.5px] font-medium"
                style={{ backgroundColor: "var(--status-warn-bg)", color: "var(--status-warn-text)" }}
              >
                Dry-run mode
              </span>
            )}

            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="w-8 h-8 rounded-[8px] flex items-center justify-center transition-colors hover:bg-[var(--pink-hover)]"
                style={{ border: "1px solid var(--border-color)", color: "var(--text-secondary)" }}
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
              </button>
              {notifOpen && (
                <div className="card absolute right-0 mt-2 w-72 p-3 z-40 space-y-2 text-[12px] shadow-lg">
                  <div className="flex items-center justify-between font-semibold">
                    <span>Updates</span>
                    <button onClick={() => setNotifOpen(false)} style={{ color: "var(--text-muted)" }}>Close</button>
                  </div>
                  {briefNotice.length === 0 ? (
                    <p style={{ color: "var(--text-muted)" }}>No updates yet.</p>
                  ) : (
                    briefNotice.map((ln, idx) => (
                      <p key={idx} className="pt-1.5" style={{ borderTop: "1px solid var(--divider-color)", color: "var(--text-secondary)" }}>
                        {ln}
                      </p>
                    ))
                  )}
                </div>
              )}
            </div>

            <button
              onClick={cycleTheme}
              className="h-8 px-2 rounded-[8px] inline-flex items-center gap-1.5 text-[12px] font-medium transition-colors hover:bg-[var(--pink-hover)]"
              style={{ border: "1px solid var(--border-color)", color: "var(--text-secondary)" }}
              title={`Theme: ${themeMode}`}
              aria-label="Switch theme mode"
            >
              {themeMode === "light" ? <Sun className="w-3.5 h-3.5" /> : themeMode === "dark" ? <Moon className="w-3.5 h-3.5" /> : <Monitor className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline capitalize">{themeMode}</span>
            </button>

            <button
              type="button"
              onClick={handleLogout}
              className="hidden sm:inline-flex h-8 px-2.5 rounded-[8px] items-center gap-1.5 text-[12px] font-medium transition-colors hover:bg-[var(--pink-hover)]"
              style={{ border: "1px solid var(--border-color)", color: "var(--text-secondary)" }}
              title="Sign out"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign out
            </button>
          </div>
        </header>

        <main className="flex-1 p-5 min-w-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
