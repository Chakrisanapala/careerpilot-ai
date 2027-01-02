import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { LoadingBlock } from "./components/EmptyState";
import { Layout } from "./components/Layout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { LandingPage } from "./pages/LandingPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { SignInPage } from "./pages/SignInPage";
import { SignUpPage } from "./pages/SignUpPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";

// Lazy-loaded workspace pages for fast initial load & smaller JS chunks
const OverviewPage = lazy(() => import("./pages/OverviewPage").then((m) => ({ default: m.OverviewPage })));
const DiscoverJobsPage = lazy(() => import("./pages/DiscoverJobsPage").then((m) => ({ default: m.DiscoverJobsPage })));
const SavedOpportunitiesPage = lazy(() => import("./pages/SavedOpportunitiesPage").then((m) => ({ default: m.SavedOpportunitiesPage })));
const ApplicationsBoardPage = lazy(() => import("./pages/ApplicationsBoardPage").then((m) => ({ default: m.ApplicationsBoardPage })));
const ApplicationStudioPage = lazy(() => import("./pages/ApplicationStudioPage").then((m) => ({ default: m.ApplicationStudioPage })));
const ResumeManagerPage = lazy(() => import("./pages/ResumeManagerPage").then((m) => ({ default: m.ResumeManagerPage })));
const CareerAssistantPage = lazy(() => import("./pages/CareerAssistantPage").then((m) => ({ default: m.CareerAssistantPage })));
const OnboardingPage = lazy(() => import("./pages/OnboardingPage").then((m) => ({ default: m.OnboardingPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const HelpPage = lazy(() => import("./pages/HelpPage").then((m) => ({ default: m.HelpPage })));
const JobDetailsPage = lazy(() => import("./pages/JobDetailsPage").then((m) => ({ default: m.JobDetailsPage })));
const FilteredJobsPage = lazy(() => import("./pages/FilteredJobsPage").then((m) => ({ default: m.FilteredJobsPage })));
const CareerIntelligencePage = lazy(() => import("./pages/CareerIntelligencePage").then((m) => ({ default: m.CareerIntelligencePage })));
const CompareStudioPage = lazy(() => import("./pages/CompareStudioPage").then((m) => ({ default: m.CompareStudioPage })));
const WhatIfEnginePage = lazy(() => import("./pages/WhatIfEnginePage").then((m) => ({ default: m.WhatIfEnginePage })));
const InterviewPrepPage = lazy(() => import("./pages/InterviewPrepPage").then((m) => ({ default: m.InterviewPrepPage })));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })));
const GmailConnectionPage = lazy(() => import("./pages/GmailConnectionPage").then((m) => ({ default: m.GmailConnectionPage })));
const ProfilePage = lazy(() => import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));

const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center p-8" style={{ backgroundColor: "var(--bg-main)" }}>
        <div className="w-full max-w-md"><LoadingBlock rows={4} /></div>
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/signin" state={{ from: location.pathname + location.search }} replace />;
  }
  return <>{children}</>;
};

const PageFallback = () => (
  <div className="p-4"><LoadingBlock rows={5} /></div>
);

export const AppRoutes: React.FC = () => (
  <Suspense fallback={<PageFallback />}>
    <Routes>
      {/* Public pages */}
      <Route path="/" element={<LandingPage />} />
      <Route path="/signin" element={<SignInPage />} />
      <Route path="/login" element={<Navigate to="/signin" replace />} />
      <Route path="/signup" element={<SignUpPage />} />
      <Route path="/register" element={<Navigate to="/signup" replace />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />

      {/* Authenticated onboarding */}
      <Route
        path="/onboarding"
        element={
          <RequireAuth>
            <OnboardingPage />
          </RequireAuth>
        }
      />

      {/* Protected main SaaS workspace */}
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route path="/overview" element={<OverviewPage />} />
        <Route path="/dashboard" element={<OverviewPage />} />
        <Route path="/discover" element={<DiscoverJobsPage />} />
        <Route path="/saved" element={<SavedOpportunitiesPage />} />
        <Route path="/applications" element={<ApplicationsBoardPage />} />
        <Route path="/tracker" element={<ApplicationsBoardPage />} />
        <Route path="/resumes" element={<ResumeManagerPage />} />
        <Route path="/assistant" element={<CareerAssistantPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/help" element={<HelpPage />} />

        {/* Contextual & secondary routes kept accessible with zero broken links */}
        <Route path="/composer" element={<ApplicationStudioPage />} />
        <Route path="/queue" element={<ApplicationStudioPage />} />
        <Route path="/jobs/:id" element={<JobDetailsPage />} />
        <Route path="/verified" element={<FilteredJobsPage mode="verified" />} />
        <Route path="/suspicious" element={<FilteredJobsPage mode="suspicious" />} />
        <Route path="/scamshield" element={<FilteredJobsPage mode="suspicious" />} />
        <Route path="/companies" element={<CareerIntelligencePage defaultTab="dna" />} />
        <Route path="/skills" element={<CareerIntelligencePage defaultTab="skills" />} />
        <Route path="/inbox" element={<CareerIntelligencePage defaultTab="inbox" />} />
        <Route path="/intelligence" element={<CareerIntelligencePage defaultTab="care" />} />
        <Route path="/compare" element={<CompareStudioPage />} />
        <Route path="/what-if" element={<WhatIfEnginePage />} />
        <Route path="/interviews" element={<InterviewPrepPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/integrations" element={<GmailConnectionPage />} />
        <Route path="/gmail" element={<GmailConnectionPage />} />
      </Route>
    </Routes>
  </Suspense>
);

export const App: React.FC = () => (
  <ThemeProvider>
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  </ThemeProvider>
);

export default App;
