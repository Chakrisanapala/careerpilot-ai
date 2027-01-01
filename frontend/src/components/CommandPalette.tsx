import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bookmark,
  Bot,
  Briefcase,
  Building2,
  Compass,
  FileText,
  GitCompare,
  Home,
  Inbox,
  LayoutDashboard,
  MessageSquareText,
  Plug,
  Search,
  Send,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  User,
} from "lucide-react";

interface CommandItem {
  label: string;
  section: string;
  to: string;
  icon: React.ReactNode;
}

const COMMANDS: CommandItem[] = [
  { label: "Overview Dashboard", section: "Workspace", to: "/overview", icon: <LayoutDashboard className="w-4 h-4" /> },
  { label: "Discover Jobs (Split-Screen Radar)", section: "Workspace", to: "/discover", icon: <Compass className="w-4 h-4" /> },
  { label: "Saved Opportunities", section: "Workspace", to: "/saved", icon: <Bookmark className="w-4 h-4" /> },
  { label: "Gmail Application Studio & Queue", section: "Workspace", to: "/queue", icon: <Send className="w-4 h-4" /> },
  { label: "AI Career Assistant", section: "Intelligence", to: "/assistant", icon: <Bot className="w-4 h-4" /> },
  { label: "Company Intelligence (Recruitment DNA)", section: "Intelligence", to: "/companies", icon: <Building2 className="w-4 h-4" /> },
  { label: "ScamShield AI Safety Center", section: "Intelligence", to: "/scamshield", icon: <ShieldAlert className="w-4 h-4" /> },
  { label: "Skill Gap Analysis", section: "Intelligence", to: "/skills", icon: <Sparkles className="w-4 h-4" /> },
  { label: "Job Comparison Studio", section: "Intelligence", to: "/compare", icon: <GitCompare className="w-4 h-4" /> },
  { label: "Career What-If Engine", section: "Intelligence", to: "/what-if", icon: <SlidersHorizontal className="w-4 h-4" /> },
  { label: "Applications Kanban & Tracker", section: "Applications", to: "/applications", icon: <Briefcase className="w-4 h-4" /> },
  { label: "Smart Inbox", section: "Applications", to: "/inbox", icon: <Inbox className="w-4 h-4" /> },
  { label: "Interview Preparation", section: "Applications", to: "/interviews", icon: <MessageSquareText className="w-4 h-4" /> },
  { label: "Analytics & Self-Learning", section: "Applications", to: "/analytics", icon: <BarChart3 className="w-4 h-4" /> },
  { label: "Resume Manager", section: "Personal", to: "/resumes", icon: <FileText className="w-4 h-4" /> },
  { label: "My Profile", section: "Personal", to: "/profile", icon: <User className="w-4 h-4" /> },
  { label: "Setup Onboarding Wizard", section: "Personal", to: "/onboarding", icon: <Sparkles className="w-4 h-4" /> },
  { label: "Settings", section: "System", to: "/settings", icon: <Settings className="w-4 h-4" /> },
  { label: "API Status & Gmail", section: "System", to: "/integrations", icon: <Plug className="w-4 h-4" /> },
  { label: "Help & Shortcuts", section: "System", to: "/help", icon: <Home className="w-4 h-4" /> },
  { label: "Public Landing Page", section: "Product", to: "/", icon: <Home className="w-4 h-4" /> },
];

export const CommandPalette: React.FC<{ open: boolean; onClose: () => void }> = ({ open, onClose }) => {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!open) setQuery("");
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return COMMANDS;
    return COMMANDS.filter((c) => c.label.toLowerCase().includes(q) || c.section.toLowerCase().includes(q));
  }, [query]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-[#17231F]/40 dark:bg-black/60"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
    >
      <div
        className="card-elevated w-full max-w-lg overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-[#EDE4E7] dark:border-[#322A2E]">
          <Search className="w-4 h-4 text-[#68716E] dark:text-[#9A8F94]" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") onClose();
              if (e.key === "Enter" && filtered[0]) {
                navigate(filtered[0].to);
                onClose();
              }
            }}
            placeholder="Jump to a page or workflow..."
            className="w-full bg-transparent text-sm outline-none text-[#17231F] dark:text-[#F8FAFC] placeholder-[#98A2B3]"
          />
          <kbd className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-[#EDE4E7] dark:border-[#322A2E] text-[#68716E]">
            ESC
          </kbd>
        </div>
        <div className="max-h-80 overflow-y-auto p-2 space-y-1">
          {filtered.length === 0 ? (
            <p className="text-xs text-[#68716E] py-8 text-center">No matching commands.</p>
          ) : (
            filtered.map((item) => (
              <button
                key={item.to}
                onClick={() => {
                  navigate(item.to);
                  onClose();
                }}
                className="w-full flex items-center justify-between gap-3 rounded-lg px-3 py-2 text-sm text-left text-[#17231F] dark:text-[#F8FAFC] hover:bg-[#FFF5F7] dark:hover:bg-[#1E1A1D] transition-colors"
              >
                <span className="flex items-center gap-2.5">
                  <span className="text-[#68716E] dark:text-[#9A8F94]">{item.icon}</span>
                  {item.label}
                </span>
                <span className="text-[11px] text-[#68716E] dark:text-[#9A8F94]">{item.section}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
