import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, setCsrfToken } from "../api/client";

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  display_name: string;
  is_email_verified: boolean;
  role: string;
  active_resume_id: number | null;
  onboarding_completed: boolean;
  onboarding_step: number;
  smtp_configured: boolean;
  google_login_configured: boolean;
  created_at: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  profile: Record<string, unknown>;
  activeResumeId: number | null;
  loading: boolean;
  refreshAuth: () => Promise<AuthUser | null>;
  login: (email: string, password: string, rememberMe: boolean) => Promise<AuthUser>;
  register: (fullName: string, email: string, password: string, confirmPassword: string) => Promise<{ user: AuthUser; emailDeliveryNote: string; emailSent: boolean }>;
  logout: () => Promise<void>;
  setActiveResumeId: (id: number | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [profile, setProfile] = useState<Record<string, unknown>>({});
  const [activeResumeId, setActiveResumeId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshAuth = useCallback(async (): Promise<AuthUser | null> => {
    try {
      const me = await api.authMe();
      if (me.csrf_token) setCsrfToken(me.csrf_token);
      setUser(me.user);
      setProfile(me.profile || {});
      setActiveResumeId(me.active_resume_id ?? me.user.active_resume_id ?? null);
      return me.user;
    } catch {
      setUser(null);
      setProfile({});
      setActiveResumeId(null);
      setCsrfToken(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  const login = useCallback(async (email: string, password: string, rememberMe: boolean) => {
    const res = await api.authLogin({ email, password, remember_me: rememberMe });
    if (res.csrf_token) setCsrfToken(res.csrf_token);
    setUser(res.user);
    setProfile(res.profile || {});
    setActiveResumeId(res.active_resume_id ?? res.user.active_resume_id ?? null);
    return res.user;
  }, []);

  const register = useCallback(async (fullName: string, email: string, password: string, confirmPassword: string) => {
    const res = await api.authRegister({
      full_name: fullName,
      email,
      password,
      confirm_password: confirmPassword,
    });
    if (res.csrf_token) setCsrfToken(res.csrf_token);
    setUser(res.user);
    setProfile(res.profile || {});
    setActiveResumeId(null);
    return {
      user: res.user,
      emailSent: Boolean(res.email_verification_sent),
      emailDeliveryNote: res.email_delivery_note || "",
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.authLogout();
    } finally {
      setUser(null);
      setProfile({});
      setActiveResumeId(null);
      setCsrfToken(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, profile, activeResumeId, loading, refreshAuth, login, register, logout, setActiveResumeId }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
