import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { fetchClient, setSessionEndedHandler } from "@/api/client";
import { renderApp, SAM } from "@/test/render-app";

test("not logged in: the app sends you to the login page", async () => {
  renderApp("/pipeline", {
    "GET /api/auth/me": { status: 401, body: { detail: "Please log in." } },
  });

  expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
});

test("logged in: the side bar, your name, and needs action first", async () => {
  renderApp("/", { "GET /api/auth/me": { body: SAM } });

  expect(await screen.findByRole("heading", { name: "Needs action" })).toBeInTheDocument();
  const nav = screen.getByRole("navigation", { name: "Main" });
  expect(nav).toHaveTextContent("Sam Example");
  expect(screen.getByRole("link", { name: "Needs action" })).toHaveAttribute(
    "aria-current",
    "page",
  );
});

test("log out ends the session and returns to the login page", async () => {
  const { calls } = renderApp("/needs-action", {
    "GET /api/auth/me": { body: SAM },
    "POST /api/auth/logout": { status: 204 },
  });
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Log out" }));

  expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  expect(calls.some((c) => c.path === "/api/auth/logout")).toBe(true);
});

test("a 401 from the API (outside login) means the session has ended", async () => {
  const ended = vi.fn();
  setSessionEndedHandler(ended);
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(Response.json({ detail: "Please log in." }, { status: 401 }))),
  );

  await fetchClient.GET("/api/cases/needs-action");
  expect(ended).toHaveBeenCalledTimes(1);

  // The login flow's own 401s are handled by its screens, not here.
  await fetchClient.GET("/api/auth/me");
  expect(ended).toHaveBeenCalledTimes(1);
});
