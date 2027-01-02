import React, { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Mail } from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";

export const SignInPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from || "/overview";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [googleConfigured, setGoogleConfigured] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.authConfig().then((c) => setGoogleConfigured(c.google_login_configured)).catch(() => {});
  }, []);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const user = await login(email.trim(), password, rememberMe);
      navigate(user.onboarding_completed ? from : "/onboarding", { replace: true });
    } catch (err: unknown) {
      setError((err as Error).message || "Invalid email or password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10" style={{ backgroundColor: "var(--bg-main)" }}>
      <div className="w-full max-w-[410px] space-y-6">
        <div className="flex flex-col items-center text-center gap-2">
          <Link to="/">
            <BrandLogo size={32} />
          </Link>
          <h1 className="page-title mt-1">Sign in to CareerPilot</h1>
          <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Access your private resumes, personalized matches, and applications.
          </p>
        </div>

        <form onSubmit={onSubmit} className="card p-6 space-y-4">
          {error && (
            <div
              className="rounded-[9px] px-3 py-2 text-[12.5px]"
              style={{ backgroundColor: "var(--status-risk-bg)", color: "var(--status-risk-text)" }}
              role="alert"
            >
              {error}
            </div>
          )}

          <div>
            <label className="label-text" htmlFor="signin-email">Email address</label>
            <div className="relative">
              <Mail className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="signin-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="input-field pl-9"
              />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="label-text mb-0" htmlFor="signin-password">Password</label>
              <Link to="/forgot-password" className="text-[12px] font-medium hover:underline" style={{ color: "var(--pink-accent)" }}>
                Forgot password?
              </Link>
            </div>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="signin-password"
                type={showPw ? "text" : "password"}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="input-field pl-9 pr-10"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-2.5 top-[9px] p-1 rounded"
                style={{ color: "var(--text-muted)" }}
                aria-label={showPw ? "Hide password" : "Show password"}
              >
                {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <label className="inline-flex items-center gap-2 text-[12.5px] cursor-pointer" style={{ color: "var(--text-secondary)" }}>
            <input type="checkbox" checked={rememberMe} onChange={(e) => setRememberMe(e.target.checked)} />
            Keep me signed in on this device
          </label>

          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Signing in..." : "Sign In"}
          </button>

          {googleConfigured ? (
            <button type="button" disabled className="btn-secondary w-full">
              Continue with Google
            </button>
          ) : (
            <p className="text-[11px] text-center" style={{ color: "var(--text-muted)" }}>
              Google Sign-In is optional and not configured on this server. Gmail OAuth for sending applications is connected separately inside Settings.
            </p>
          )}
        </form>

        <p className="text-center text-[13px]" style={{ color: "var(--text-secondary)" }}>
          New to CareerPilot AI?{" "}
          <Link to="/signup" className="font-semibold hover:underline" style={{ color: "var(--pink-accent)" }}>
            Create account
          </Link>
        </p>
      </div>
    </div>
  );
};
