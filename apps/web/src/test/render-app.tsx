/**
 * Render the real app (real routes, real screens) at a URL, with the network
 * answered by `api`: a map from "METHOD /path" to a reply. The network is the
 * web app's external boundary; everything inside it is our real code.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { StrictMode } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";

import { routes } from "@/routes";

export type Reply = { status?: number; body?: unknown };
export type FakeApi = Record<string, Reply | ((body: unknown) => Reply)>;
export type Call = { method: string; path: string; query: string; body: unknown };

// Replies every logged-in page needs, unless a test gives its own.
const DEFAULTS: FakeApi = {
  "GET /api/cases/needs-action": { body: { due: [], no_next_contact: [] } },
  "GET /api/cases": { body: { cases: [] } },
};

export function renderApp(path: string, testApi: FakeApi, { strict = false } = {}) {
  const api = { ...DEFAULTS, ...testApi };
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const text = await request.text();
      const body: unknown = text ? JSON.parse(text) : undefined;
      calls.push({ method: request.method, path: url.pathname, query: url.search, body });
      const handler = api[`${request.method} ${url.pathname}`];
      if (!handler) throw new Error(`Unexpected request: ${request.method} ${url.pathname}`);
      const reply = typeof handler === "function" ? handler(body) : handler;
      const status = reply.status ?? 200;
      return status === 204
        ? new Response(null, { status })
        : Response.json(reply.body ?? {}, { status });
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const app = (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
  // StrictMode mounts every component twice, as `pnpm dev` does.
  render(strict ? <StrictMode>{app}</StrictMode> : app);
  return { calls, router };
}

export const SAM = {
  adviser_id: "00000000-0000-0000-0000-000000000001",
  email: "sam@example.com",
  full_name: "Sam Example",
  firm_id: "00000000-0000-0000-0000-000000000002",
  firm_name: "Sam Example",
};

afterEach(() => {
  vi.unstubAllGlobals();
});
