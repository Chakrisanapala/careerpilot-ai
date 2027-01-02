import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { api } from "../api/client";
import { BrandLogo } from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";

export const VerifyEmailPage: React.FC = () => {
  const [params] = useSearchParams();
  const { refreshAuth } = useAuth();
  const token = params.get("token") || "";
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [msg, setMsg] = useState("Verifying email address...");

  useEffect(() => {
    if (!token) {
      setState("error");
      setMsg("Verification token is missing from the URL.");
      return;
    }
    api
      .authVerifyEmail(token)
      .then(async () => {
        setState("ok");
        setMsg("Your email address has been verified.");
        await refreshAuth();
      })
      .catch((err: unknown) => {
        setState("error");
        setMsg((err as Error).message || "Verification link is invalid or expired.");
      });
  }, [token, refreshAuth]);

  return (
    <div className="min-h-screen flex items-center justify-center px-4" style={{ backgroundColor: "var(--bg-main)" }}>
      <div className="card p-7 w-full max-w-[400px] text-center space-y-4">
        <div className="flex justify-center"><BrandLogo size={30} /></div>
        {state === "ok" && <CheckCircle2 className="w-8 h-8 mx-auto" style={{ color: "var(--status-verified-text)" }} />}
        {state === "error" && <AlertCircle className="w-8 h-8 mx-auto" style={{ color: "var(--status-risk-text)" }} />}
        <h1 className="section-title">Email verification</h1>
        <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>{msg}</p>
        <Link to="/overview" className="btn-primary w-full">Continue to CareerPilot</Link>
      </div>
    </div>
  );
};
