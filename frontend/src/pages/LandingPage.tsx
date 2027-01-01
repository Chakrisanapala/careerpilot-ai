import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronDown, Compass, FileCheck2, Lock, Mail, Moon, ShieldCheck, Sparkles, Sun } from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";
import { useTheme } from "../context/ThemeContext";

const JOURNEY = [
  { id: "discover", label: "Job Discovery", desc: "Real public APIs & boards", icon: Compass },
  { id: "verify", label: "Verification", desc: "ScamShield & DNS/MX", icon: ShieldCheck },
  { id: "match", label: "Proof of Fit", desc: "Grounded resume evidence", icon: FileCheck2 },
  { id: "draft", label: "Email Studio", desc: "Personalized & reviewed", icon: Mail },
  { id: "track", label: "Tracking", desc: "Pipeline & Smart Inbox", icon: Sparkles },
];

const FAQS = [
  {
    q: "Does CareerPilot AI ever send emails without my approval?",
    a: "Never. Every email waits in the Application Queue until you explicitly verify recipient, content, and resume attachment and confirm sending.",
  },
  {
    q: "Are discovered jobs and trust classifications real?",
    a: "Yes. Listings come from real public APIs, ATS boards, or imported URLs. When evidence is missing, jobs are labeled Insufficient Evidence rather than guaranteed genuine.",
  },
  {
    q: "Do I need paid API keys to get started?",
    a: "No. Remotive, Arbeitnow, RemoteOK, public Greenhouse/Lever boards, and the grounded local template fallback work immediately without keys.",
  },
];

export const LandingPage: React.FC = () => {
  const { theme, toggleTheme } = useTheme();
  const [step, setStep] = useState(0);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  return (
    <div className="min-h-screen" style={{ backgroundColor: "var(--bg-main)", color: "var(--text-primary)" }}>
      <header
        className="sticky top-0 z-30 h-[56px]"
        style={{ backgroundColor: "var(--bg-topbar)", borderBottom: "1px solid var(--border-color)" }}
      >
        <div className="max-w-6xl mx-auto h-full px-5 flex items-center justify-between gap-4">
          <BrandLogo size={26} />
          <nav className="hidden md:flex items-center gap-6 text-[13px] font-medium" style={{ color: "var(--text-secondary)" }}>
            <a href="#workflow" className="hover:opacity-75">How it works</a>
            <a href="#features" className="hover:opacity-75">Features</a>
            <a href="#faq" className="hover:opacity-75">Safety & FAQ</a>
          </nav>
          <div className="flex items-center gap-2">
            <button
              onClick={toggleTheme}
              className="w-8 h-8 rounded-[8px] flex items-center justify-center hover:bg-[var(--pink-hover)]"
              style={{ border: "1px solid var(--border-color)", color: "var(--text-secondary)" }}
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            <Link to="/overview" className="btn-ghost hidden sm:inline-flex">Sign in</Link>
            <Link to="/onboarding" className="btn-primary btn-sm">Get started</Link>
          </div>
        </div>
      </header>

      <section className="max-w-6xl mx-auto px-5 pt-14 pb-12">
        <div className="max-w-2xl mx-auto text-center space-y-4">
          <span
            className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-medium"
            style={{ backgroundColor: "var(--pink-secondary)", color: "var(--pink-accent)" }}
          >
            Discover smarter. Apply with confidence.
          </span>
          <h1 className="text-3xl sm:text-[42px] font-bold tracking-tight leading-[1.12]">
            Your next opportunity,{" "}
            <span style={{ color: "var(--pink-accent)" }}>intelligently discovered.</span>
          </h1>
          <p className="text-[15px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            Find relevant opportunities, verify recruiters and prepare personalized applications from one calm, intelligent workspace.
          </p>
          <div className="flex flex-wrap justify-center gap-2.5 pt-2">
            <Link to="/discover" className="btn-primary">
              Find opportunities <ArrowRight className="w-4 h-4" />
            </Link>
            <a href="#workflow" className="btn-secondary">Explore how it works</a>
          </div>
        </div>

        {/* Interactive Pipeline Card */}
        <div id="workflow" className="mt-10 card p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--pink-accent)" }}>Workflow</p>
              <h2 className="section-title mt-0.5">From live vacancy to verified application</h2>
            </div>
            <span className="meta-text font-mono rounded-full px-2.5 py-0.5" style={{ backgroundColor: "var(--bg-secondary)", border: "1px solid var(--pink-primary)" }}>
              Demonstration preview
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-5 gap-3">
            {JOURNEY.map((st, idx) => {
              const Icon = st.icon;
              const active = step === idx;
              return (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => setStep(idx)}
                  className="rounded-[10px] p-3.5 text-left transition-all duration-150"
                  style={{
                    backgroundColor: active ? "var(--pink-active)" : "var(--bg-main)",
                    border: `1px solid ${active ? "var(--pink-border-active)" : "var(--border-color)"}`,
                  }}
                >
                  <div
                    className="w-8 h-8 rounded-[8px] flex items-center justify-center mb-2.5"
                    style={{
                      backgroundColor: active ? "#182421" : "var(--bg-card)",
                      color: active ? "#FFFFFF" : "var(--pink-accent)",
                    }}
                  >
                    <Icon className="w-4 h-4" />
                  </div>
                  <p className="text-[13px] font-semibold">{st.label}</p>
                  <p className="meta-text mt-0.5">{st.desc}</p>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <section id="features" className="py-12" style={{ backgroundColor: "var(--bg-card)", borderTop: "1px solid var(--divider-color)", borderBottom: "1px solid var(--divider-color)" }}>
        <div className="max-w-6xl mx-auto px-5 space-y-6">
          <h2 className="section-title text-[20px]">Built like a serious commercial career platform</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              { icon: ShieldCheck, title: "ScamShield AI", desc: "Detects registration/training fees, disposable emails, impersonation, and suspicious links with transparent evidence." },
              { icon: FileCheck2, title: "Proof of Fit", desc: "Side-by-side mapping of job requirements against actual projects and skills from your uploaded resume." },
              { icon: Mail, title: "Gmail Application Studio", desc: "Clean composer with quality checks, attachment preview, least-privilege OAuth, and explicit approval." },
              { icon: Compass, title: "Split-Screen Discovery", desc: "Compact 45/55 workspace with natural-language search, Live Discovery Radar, and Opportunity Passport." },
              { icon: Sparkles, title: "Compare & What-If", desc: "Side-by-side comparison for up to 4 roles plus skill scenario simulations over real vacancies." },
              { icon: Lock, title: "Local-First Privacy", desc: "Fernet-encrypted tokens, SSRF & XXE defenses, prompt-injection isolation, and zero hardcoded secrets." },
            ].map(({ icon: Icon, title, desc }) => (
              <div key={title} className="rounded-[12px] p-4 space-y-2" style={{ backgroundColor: "var(--bg-main)", border: "1px solid var(--border-color)" }}>
                <div className="w-8 h-8 rounded-[8px] flex items-center justify-center" style={{ backgroundColor: "var(--pink-secondary)", color: "var(--pink-accent)" }}>
                  <Icon className="w-4 h-4" />
                </div>
                <h3 className="card-title">{title}</h3>
                <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="faq" className="max-w-3xl mx-auto px-5 py-12 space-y-4">
        <h2 className="section-title text-center text-[20px]">Frequently asked questions</h2>
        <div className="card overflow-hidden">
          {FAQS.map((f, i) => (
            <div key={f.q} style={{ borderBottom: i < FAQS.length - 1 ? "1px solid var(--divider-color)" : undefined }}>
              <button
                type="button"
                onClick={() => setOpenFaq(openFaq === i ? null : i)}
                className="w-full px-4 py-3.5 text-left flex items-center justify-between gap-3 text-[13px] font-semibold"
              >
                <span>{f.q}</span>
                <ChevronDown className={`w-4 h-4 transition-transform ${openFaq === i ? "rotate-180" : ""}`} style={{ color: "var(--text-muted)" }} />
              </button>
              {openFaq === i && (
                <p className="px-4 pb-4 text-[13px]" style={{ color: "var(--text-secondary)" }}>{f.a}</p>
              )}
            </div>
          ))}
        </div>
      </section>

      <footer className="py-6" style={{ borderTop: "1px solid var(--divider-color)" }}>
        <div className="max-w-6xl mx-auto px-5 flex flex-col sm:flex-row items-center justify-between gap-3 meta-text">
          <BrandLogo size={22} />
          <p>Discover smarter. Apply with confidence.</p>
          <div className="flex gap-4">
            <Link to="/overview" className="hover:underline">Overview</Link>
            <Link to="/discover" className="hover:underline">Discover Jobs</Link>
            <Link to="/help" className="hover:underline">Help</Link>
          </div>
        </div>
      </footer>
    </div>
  );
};
