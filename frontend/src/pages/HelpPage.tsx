import React from "react";
import { Link } from "react-router-dom";
import { Keyboard, ShieldCheck, Mail, BookOpen } from "lucide-react";

export const HelpPage: React.FC = () => (
  <div className="space-y-4 max-w-4xl">
    <div>
      <h1 className="page-title">Help & Safety Guide</h1>
      <p className="meta-text mt-0.5">Quick shortcuts, honest verification rules, and setup pointers.</p>
    </div>

    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      <div className="card p-4 space-y-2">
        <h2 className="card-title flex items-center gap-1.5"><Keyboard className="w-4 h-4" style={{ color: "var(--pink-accent)" }} /> Keyboard Shortcuts</h2>
        <div className="text-[13px] space-y-1.5" style={{ color: "var(--text-secondary)" }}>
          <p><kbd className="font-mono text-[11px] px-1.5 py-0.5 rounded" style={{ backgroundColor: "var(--bg-secondary)" }}>Ctrl + K</kbd> — Open Command Palette</p>
          <p><kbd className="font-mono text-[11px] px-1.5 py-0.5 rounded" style={{ backgroundColor: "var(--bg-secondary)" }}>Esc</kbd> — Close modal or palette</p>
          <p><kbd className="font-mono text-[11px] px-1.5 py-0.5 rounded" style={{ backgroundColor: "var(--bg-secondary)" }}>Enter</kbd> — Submit search or jump to first command</p>
        </div>
      </div>

      <div className="card p-4 space-y-2">
        <h2 className="card-title flex items-center gap-1.5"><ShieldCheck className="w-4 h-4" style={{ color: "var(--status-verified-text)" }} /> Verification Honesty</h2>
        <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
          ScamShield never claims a vacancy is guaranteed genuine. Missing evidence results in <strong>Insufficient evidence</strong> rather than fraud accusations, and MX checks confirm mail server routing only — never mailbox existence.
        </p>
      </div>

      <div className="card p-4 space-y-2">
        <h2 className="card-title flex items-center gap-1.5"><Mail className="w-4 h-4" style={{ color: "var(--status-applied-text)" }} /> Gmail Safety & OAuth</h2>
        <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
          Initial OAuth requests <code className="font-mono text-[11px]">gmail.send</code> only. No email is ever sent automatically without your approval. Keep <code className="font-mono text-[11px]">GMAIL_DRY_RUN=true</code> during testing.
        </p>
        <Link to="/integrations" className="text-[12px] font-medium hover:underline inline-block" style={{ color: "var(--pink-accent)" }}>Open API Status & Gmail Setup →</Link>
      </div>

      <div className="card p-4 space-y-2">
        <h2 className="card-title flex items-center gap-1.5"><BookOpen className="w-4 h-4" style={{ color: "var(--status-ai-text)" }} /> Documentation Files</h2>
        <ul className="text-[12px] space-y-1 font-mono" style={{ color: "var(--text-secondary)" }}>
          <li>docs/API_SETUP_GUIDE.md</li>
          <li>docs/gmail_oauth_setup.md</li>
          <li>docs/emscad_evaluation.md</li>
          <li>docs/DESIGN_SYSTEM.md</li>
        </ul>
      </div>
    </div>
  </div>
);
