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
      { path: "/clients", element: <ComingSoon title="Clients" /> },
      { path: "/cases/:caseId", element: <ComingSoon title="Case" /> },
      { path: "*", element: <ComingSoon title="Page not found" /> },
    ],
  },
];
