import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Mail } from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<string>("");
  const [error, setError] = useState("");

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    setMessage("");
    try {
      const res = await api.authForgotPassword(email.trim());
      setStatus(res.email_delivery_status);
      setMessage(res.message);
    } catch (err: unknown) {
      setError((err as Error).message);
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
          <h1 className="page-title mt-1">Reset your password</h1>
          <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
            We&apos;ll send a secure reset link when SMTP delivery is configured.
          </p>
        </div>

        <form onSubmit={onSubmit} className="card p-6 space-y-4">
          {error && (
            <div className="rounded-[9px] px-3 py-2 text-[12.5px]" style={{ backgroundColor: "var(--status-risk-bg)", color: "var(--status-risk-text)" }}>
              {error}
            </div>
          )}
          {message && (
            <div
              className="rounded-[9px] px-3 py-2.5 text-[12.5px]"
              style={{
                backgroundColor: status === "configuration_required" ? "var(--status-warn-bg)" : "var(--status-verified-bg)",
                color: status === "configuration_required" ? "var(--status-warn-text)" : "var(--status-verified-text)",
              }}
            >
              {message}
            </div>
          )}

          <div>
            <label className="label-text" htmlFor="fp-email">Email address</label>
            <div className="relative">
              <Mail className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
              <input
                id="fp-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="input-field pl-9"
              />
            </div>
          </div>

          <button type="submit" disabled={submitting} className="btn-primary w-full">
            {submitting ? "Requesting..." : "Send Reset Link"}
          </button>
        </form>

        <p className="text-center text-[13px]">
          <Link to="/signin" className="inline-flex items-center gap-1 font-medium hover:underline" style={{ color: "var(--text-secondary)" }}>
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Sign In
          </Link>
        </p>
      </div>
    </div>
  );
};
