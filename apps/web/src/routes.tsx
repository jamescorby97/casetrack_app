/**
 * Every page and its URL. Logged-out pages stand alone; everything else sits
 * inside AppShell, which checks the session first.
 */
import { Navigate, type RouteObject } from "react-router";

import { LoginPage } from "@/features/auth/login-page";
import { SignupPage } from "@/features/auth/signup-page";
import { TwoFactorCodePage } from "@/features/auth/two-factor-code-page";
import { TwoFactorSetupPage } from "@/features/auth/two-factor-setup-page";
import { NeedsActionPage } from "@/features/needs-action/needs-action-page";
import { CasePage } from "@/features/cases/case-page";
import { ClientPage } from "@/features/clients/client-page";
import { NewLeadPage } from "@/features/clients/new-lead-page";
import { ComingSoon } from "@/features/placeholder/coming-soon";
import { AppShell } from "@/features/shell/app-shell";

export const routes: RouteObject[] = [
  { path: "/signup", element: <SignupPage /> },
  { path: "/login", element: <LoginPage /> },
  { path: "/login/code", element: <TwoFactorCodePage /> },
  { path: "/setup-2fa", element: <TwoFactorSetupPage /> },
  {
    element: <AppShell />,
    children: [
      // Advisers land on the cases that need them.
      { index: true, element: <Navigate to="/needs-action" replace /> },
      { path: "/needs-action", element: <NeedsActionPage /> },
      {
        path: "/pipeline",
        // Loaded on first visit: it brings AG Grid, most of the app's size.
        lazy: async () => ({
          Component: (await import("@/features/pipeline/pipeline-page")).PipelinePage,
        }),
      },
      {
        path: "/clients",
        // Loaded on first visit, like the pipeline (AG Grid).
        lazy: async () => ({
          Component: (await import("@/features/clients/clients-page")).ClientsPage,
        }),
      },
      { path: "/clients/:clientId", element: <ClientPage /> },
      { path: "/leads/new", element: <NewLeadPage /> },
      { path: "/cases/:caseId", element: <CasePage /> },
      { path: "*", element: <ComingSoon title="Page not found" /> },
    ],
  },
];
