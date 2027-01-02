import React, { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, Lock } from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";

export const ResetPasswordPage: React.FC = () => {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) {
      setError("Reset token is missing from the link.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await api.authResetPassword(token, newPassword, confirmPassword);
      setDone(true);
    } catch (err: unknown) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10" style={{ backgroundColor: "var(--bg-main)" }}>
      <div className="w-full max-w-[410px] space-y-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <BrandLogo size={32} />
          <h1 className="page-title mt-1">Choose a new password</h1>
        </div>

        <div className="card p-6 space-y-4">
          {done ? (
            <div className="text-center space-y-3 py-2">
              <CheckCircle2 className="w-8 h-8 mx-auto" style={{ color: "var(--status-verified-text)" }} />
              <p className="text-[13px] font-medium">Password updated. All previous sessions were revoked.</p>
              <Link to="/signin" className="btn-primary w-full">Sign In</Link>
            </div>
          ) : (
            <form onSubmit={onSubmit} className="space-y-4">
              {error && (
                <div className="rounded-[9px] px-3 py-2 text-[12.5px]" style={{ backgroundColor: "var(--status-risk-bg)", color: "var(--status-risk-text)" }}>
                  {error}
                </div>
              )}
              <div>
                <label className="label-text" htmlFor="rp-new">New password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
                  <input id="rp-new" type="password" required minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="input-field pl-9" />
                </div>
              </div>
              <div>
                <label className="label-text" htmlFor="rp-conf">Confirm password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 absolute left-3 top-[11px]" style={{ color: "var(--text-muted)" }} />
                  <input id="rp-conf" type="password" required minLength={8} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="input-field pl-9" />
                </div>
              </div>
              <button type="submit" disabled={submitting} className="btn-primary w-full">
                {submitting ? "Updating..." : "Update Password"}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
