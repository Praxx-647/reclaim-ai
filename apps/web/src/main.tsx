import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "@fontsource-variable/geist";
import "@fontsource-variable/space-grotesk";
import "@fontsource-variable/jetbrains-mono";
import "./style.css";
import { Landing, Auth } from "./pages/Public";
import {
  Hosted,
  HostedComparison,
  HostedInbox,
  HostedIntake,
  HostedIntakeChoice,
  HostedListing,
  HostedMatches,
  HostedRecovery,
  HostedReportDetail,
  HostedReviewer,
  HostedSettings,
  HostedShell,
  HostedVerification,
} from "./pages/Hosted";
import { Provider } from "./app/state";
import { Shell } from "./app/Shell";
import { Overview, Listing, Dossier } from "./features/Cases";
import { Comparison, Matches, Verification, Recovery } from "./features/Matches";
import { Intake, IntakeChoice } from "./features/Intake";
import { Inbox, Reviewer, Settings } from "./pages/Account";
import { ActionLink, Head } from "./components/ui";

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <a className="skip" href="#main">
      Skip to content
    </a>
    <Routes>
      <Route index element={<Landing />} />
      <Route path="login" element={<Auth key="login" />} />
      <Route path="register" element={<Auth key="register" />} />
      <Route path="app" element={<HostedShell />}>
        <Route index element={<Hosted />} />
        <Route path="intake" element={<HostedIntakeChoice />} />
        <Route path="reports/:kind/new" element={<HostedIntake />} />
        <Route path="reports" element={<HostedListing key="live-reports" />} />
        <Route path="investigations" element={<HostedListing key="live-cases" />} />
        <Route path="reports/:id" element={<HostedReportDetail />} />
        <Route path="investigations/:id" element={<HostedReportDetail />} />
        <Route path="matches" element={<HostedMatches />} />
        <Route path="matches/:id" element={<HostedComparison />} />
        <Route path="claims/:id" element={<HostedVerification />} />
        <Route path="recovery/:id" element={<HostedRecovery />} />
        <Route path="notifications" element={<HostedInbox />} />
        <Route path="settings" element={<HostedSettings />} />
        <Route path="reviewer" element={<HostedReviewer />} />
      </Route>
      <Route
        path="demo"
        element={
          (import.meta.env.VITE_APP_MODE || "demo") === "demo" ? (
            <Provider>
              <Shell />
            </Provider>
          ) : (
            <Head title="Unsupported workspace mode" />
          )
        }
      >
        <Route index element={<Overview />} />
        <Route path="intake" element={<IntakeChoice />} />
        <Route path="reports/:kind/new" element={<Intake />} />
        <Route path="reports" element={<Listing key="reports" />} />
        <Route path="investigations" element={<Listing key="cases" />} />
        <Route path="reports/:id" element={<Dossier />} />
        <Route path="investigations/:id" element={<Dossier />} />
        <Route path="matches" element={<Matches />} />
        <Route path="matches/:id" element={<Comparison />} />
        <Route path="claims/:id" element={<Verification />} />
        <Route path="recovery/:id" element={<Recovery />} />
        <Route path="notifications" element={<Inbox />} />
        <Route path="settings" element={<Settings />} />
        <Route path="reviewer" element={<Reviewer />} />
      </Route>
      <Route
        path="*"
        element={
          <main id="main">
            <Head title="Page unavailable" />
            <ActionLink to="/">Return home</ActionLink>
          </main>
        }
      />
    </Routes>
  </BrowserRouter>,
);
