import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";

import { App } from "./app";

// The network is a true external boundary for the web app's unit tests, so
// fetch is replaced here; the real API is exercised by the Playwright tests.
function renderWithHealth(response: Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(response)),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("shows when the API is reachable", async () => {
  renderWithHealth(Response.json({ status: "ok" }));

  expect(await screen.findByText("connected")).toBeInTheDocument();
});

test("says so when the API is down", async () => {
  renderWithHealth(new Response("Bad gateway", { status: 502 }));

  expect(await screen.findByText(/not reachable/)).toBeInTheDocument();
});
