/**
 * End-to-end tests: a real browser, the real web app and the real API with
 * its real database. Run with `pnpm e2e` (starts both servers if they aren't
 * already running). Uses only fake data: every run signs up a new adviser.
 *
 * E2E_BASE_URL points the tests at a site that's already running instead,
 * e.g. the production-like stack (compose.local.yml):
 *   E2E_BASE_URL=https://localhost:8443 pnpm e2e
 * Its certificate is Caddy's own, so certificate errors are ignored then.
 */
import { defineConfig, devices } from "@playwright/test";

const stack = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: stack ?? "http://localhost:5173",
    ignoreHTTPSErrors: Boolean(stack),
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: stack
    ? []
    : [
        {
          command: "uv run uvicorn app.main:app --port 8000",
          cwd: "../api",
          url: "http://127.0.0.1:8000/api/health",
          reuseExistingServer: !process.env.CI,
        },
        {
          command: "pnpm dev",
          url: "http://localhost:5173",
          reuseExistingServer: !process.env.CI,
        },
      ],
});
