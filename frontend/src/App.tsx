import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ThemeProvider } from "./context/ThemeContext";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { ApplicationsBoardPage } from "./pages/ApplicationsBoardPage";
import { ApplicationStudioPage } from "./pages/ApplicationStudioPage";
import { CareerAssistantPage } from "./pages/CareerAssistantPage";
import { CareerIntelligencePage } from "./pages/CareerIntelligencePage";
import { CompareStudioPage } from "./pages/CompareStudioPage";
import { DiscoverJobsPage } from "./pages/DiscoverJobsPage";
import { FilteredJobsPage } from "./pages/FilteredJobsPage";
import { GmailConnectionPage } from "./pages/GmailConnectionPage";
import { HelpPage } from "./pages/HelpPage";
import { InterviewPrepPage } from "./pages/InterviewPrepPage";
import { JobDetailsPage } from "./pages/JobDetailsPage";
import { LandingPage } from "./pages/LandingPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ProfilePage } from "./pages/ProfilePage";
import { ResumeManagerPage } from "./pages/ResumeManagerPage";
import { SavedOpportunitiesPage } from "./pages/SavedOpportunitiesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { WhatIfEnginePage } from "./pages/WhatIfEnginePage";

export const AppRoutes: React.FC = () => (
  <Routes>
    {/* Public landing & standalone onboarding */}
    <Route path="/" element={<LandingPage />} />
    <Route path="/onboarding" element={<OnboardingPage />} />

    {/* Main SaaS Workspace */}
    <Route element={<Layout />}>
      <Route path="/overview" element={<OverviewPage />} />
      <Route path="/dashboard" element={<OverviewPage />} />
      <Route path="/discover" element={<DiscoverJobsPage />} />
      <Route path="/saved" element={<SavedOpportunitiesPage />} />
      <Route path="/verified" element={<FilteredJobsPage mode="verified" />} />
      <Route path="/suspicious" element={<FilteredJobsPage mode="suspicious" />} />
      <Route path="/scamshield" element={<FilteredJobsPage mode="suspicious" />} />
      <Route path="/jobs/:id" element={<JobDetailsPage />} />

      <Route path="/assistant" element={<CareerAssistantPage />} />
      <Route path="/companies" element={<CareerIntelligencePage defaultTab="dna" />} />
      <Route path="/skills" element={<CareerIntelligencePage defaultTab="skills" />} />
      <Route path="/inbox" element={<CareerIntelligencePage defaultTab="inbox" />} />
      <Route path="/intelligence" element={<CareerIntelligencePage defaultTab="care" />} />
      <Route path="/compare" element={<CompareStudioPage />} />
      <Route path="/what-if" element={<WhatIfEnginePage />} />

      <Route path="/queue" element={<ApplicationStudioPage />} />
      <Route path="/composer" element={<ApplicationStudioPage />} />
      <Route path="/applications" element={<ApplicationsBoardPage />} />
      <Route path="/tracker" element={<ApplicationsBoardPage />} />
      <Route path="/interviews" element={<InterviewPrepPage />} />
      <Route path="/analytics" element={<AnalyticsPage />} />

      <Route path="/resumes" element={<ResumeManagerPage />} />
      <Route path="/profile" element={<ProfilePage />} />
      <Route path="/integrations" element={<GmailConnectionPage />} />
      <Route path="/gmail" element={<GmailConnectionPage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="/help" element={<HelpPage />} />
    </Route>
  </Routes>
);

export const App: React.FC = () => (
  <ThemeProvider>
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  </ThemeProvider>
);

export default App;
