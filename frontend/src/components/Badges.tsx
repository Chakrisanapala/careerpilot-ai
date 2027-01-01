import React from "react";
import { ShieldAlert, ShieldCheck, ShieldQuestion, AlertTriangle, Sparkles } from "lucide-react";

const TRUST_META: Record<string, { label: string; bg: string; fg: string; icon: React.ReactNode }> = {
  high_confidence: {
    label: "Verified",
    bg: "var(--status-verified-bg)",
    fg: "var(--status-verified-text)",
    icon: <ShieldCheck className="w-3.5 h-3.5" />,
  },
  needs_manual_verification: {
    label: "Needs verification",
    bg: "var(--status-warn-bg)",
    fg: "var(--status-warn-text)",
    icon: <ShieldQuestion className="w-3.5 h-3.5" />,
  },
  unverified: {
    label: "Insufficient evidence",
    bg: "var(--bg-secondary)",
    fg: "var(--text-secondary)",
    icon: <ShieldQuestion className="w-3.5 h-3.5" />,
  },
  suspicious: {
    label: "Suspicious",
    bg: "var(--status-risk-bg)",
    fg: "var(--status-risk-text)",
    icon: <AlertTriangle className="w-3.5 h-3.5" />,
  },
  high_risk: {
    label: "High risk",
    bg: "var(--status-risk-bg)",
    fg: "var(--status-risk-text)",
    icon: <ShieldAlert className="w-3.5 h-3.5" />,
  },
};

export const TrustBadge: React.FC<{ classification?: string | null; score?: number | null }> = ({ classification, score }) => {
  const meta = TRUST_META[classification || "unverified"] || TRUST_META.unverified;
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-medium whitespace-nowrap"
      style={{ backgroundColor: meta.bg, color: meta.fg }}
    >
      {meta.icon}
      {meta.label}
      {score !== null && score !== undefined && <span className="font-mono text-[11px] opacity-80">{Math.round(score)}</span>}
    </span>
  );
};

export const AIBadge: React.FC<{ label?: string }> = ({ label = "AI Recommended" }) => (
  <span
    className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-medium whitespace-nowrap"
    style={{ backgroundColor: "var(--status-ai-bg)", color: "var(--status-ai-text)" }}
  >
    <Sparkles className="w-3 h-3" /> {label}
  </span>
);

function statusStyle(status: string): { bg: string; fg: string } {
  if (["verified", "selected", "interview", "ready"].includes(status)) {
    return { bg: "var(--status-verified-bg)", fg: "var(--status-verified-text)" };
  }
  if (["sent", "applied", "reply_received", "approved"].includes(status)) {
    return { bg: "var(--status-applied-bg)", fg: "var(--status-applied-text)" };
  }
  if (["assessment", "draft_ready", "needs_verification"].includes(status)) {
    return { bg: "var(--status-warn-bg)", fg: "var(--status-warn-text)" };
  }
  if (["rejected", "delivery_failed", "high_risk", "suspicious"].includes(status)) {
    return { bg: "var(--status-risk-bg)", fg: "var(--status-risk-text)" };
  }
  if (["shortlisted"].includes(status)) {
    return { bg: "var(--status-ai-bg)", fg: "var(--status-ai-text)" };
  }
  return { bg: "var(--bg-secondary)", fg: "var(--text-secondary)" };
}

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const st = statusStyle(status);
  return (
    <span
      className="inline-flex items-center rounded-full px-2.5 py-0.5 text-[12px] font-medium capitalize whitespace-nowrap"
      style={{ backgroundColor: st.bg, color: st.fg }}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
};

export const ConfigBadge: React.FC<{ status: string }> = ({ status }) => {
  if (status === "ready" || status === "ok") {
    return (
      <span
        className="inline-flex rounded-full px-2 py-0.5 text-[12px] font-medium"
        style={{ backgroundColor: "var(--status-verified-bg)", color: "var(--status-verified-text)" }}
      >
        Ready
      </span>
    );
  }
  if (status === "configuration_required") {
    return (
      <span
        className="inline-flex rounded-full px-2 py-0.5 text-[12px] font-medium"
        style={{ backgroundColor: "var(--status-warn-bg)", color: "var(--status-warn-text)" }}
      >
        Config required
      </span>
    );
  }
  return (
    <span
      className="inline-flex rounded-full px-2 py-0.5 text-[12px] font-medium"
      style={{ backgroundColor: "var(--bg-secondary)", color: "var(--text-secondary)" }}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
};
