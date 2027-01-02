import React, { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Mail, User } from "lucide-react";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";

function passwordStrength(pw: string): { score: number; label: string; color: string } {
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score += 1;
  if (/\d/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw) || pw.length >= 12) score += 1;
  if (!pw) return { score: 0, label: "", color: "#EDE4E7" };
  if (score <= 1) return { score, label: "Weak", color: "#B42336" };
  if (score === 2) return { score, label: "Fair", color: "#A16207" };
  if (score === 3) return { score, label: "Good", color: "#315EA8" };
  return { score, label: "Strong", color: "#18794E" };
}

export const SignUpPage: React.FC = () => {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const strength = useMemo(() => passwordStrength(password), [password]);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const res = await register(fullName.trim(), email.trim(), password, confirmPassword);
      navigate("/onboarding", {
        replace: true,
        state: { emailDeliveryNote: res.emailDeliveryNote, emailSent: res.emailSent },
      });
    } catch (err: unknown) {
      setError((err as Error).message || "Could not create account.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10" style={{ backgroundColor: "var(--bg-main)" }}>
      <div className="w-full max-w-[420px] space-y-6">
        <div className="flex flex-col items-center text-center gap-2">
          <Link to="/">
            <BrandLogo size={32} />
          </Link>
          <h1 className="page-title mt-1">Create your workspace</h1>
          <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Each account has isolated resumes, matches, saved jobs, and applications.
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
            <label className="label-text" htmlFor="signup-name">Full name</label>
            <div className="relative">
              <User className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="signup-name"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Sanapala Chakradhar"
                className="input-field pl-9"
              />
            </div>
          </div>

          <div>
            <label className="label-text" htmlFor="signup-email">Email address</label>
            <div className="relative">
              <Mail className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="signup-email"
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
            <label className="label-text" htmlFor="signup-password">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="signup-password"
                type={showPw ? "text" : "password"}
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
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
            {password && (
              <div className="mt-2 space-y-1">
                <div className="flex gap-1">
                  {[1, 2, 3, 4].map((idx) => (
                    <div
                      key={idx}
                      className="h-1.5 flex-1 rounded-full transition-colors"
                      style={{ backgroundColor: idx <= strength.score ? strength.color : "var(--border-color)" }}
                    />
                  ))}
                </div>
                <p className="text-[11px]" style={{ color: strength.color }}>
                  Strength: {strength.label}
                </p>
              </div>
            )}
          </div>

          <div>
            <label className="label-text" htmlFor="signup-confirm">Confirm password</label>
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="signup-confirm"
                type={showPw ? "text" : "password"}
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter password"
                className="input-field pl-9"
              />
            </div>
          </div>

          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Creating account..." : "Create Account"}
          </button>
        </form>

        <p className="text-center text-[13px]" style={{ color: "var(--text-secondary)" }}>
          Already have an account?{" "}
          <Link to="/signin" className="font-semibold hover:underline" style={{ color: "var(--pink-accent)" }}>
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
};
