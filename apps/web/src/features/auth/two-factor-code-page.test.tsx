import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderApp, SAM } from "@/test/render-app";

async function enter(label: string, code: string, button: string) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(label), code);
  await user.click(screen.getByRole("button", { name: button }));
}

test("a right code opens the app", async () => {
  renderApp("/login/code", {
    "POST /api/auth/2fa/verify": { status: 204 },
    "GET /api/auth/me": { body: SAM },
  });

  await enter("6-digit code", "123456", "Log in");

  expect(await screen.findByRole("heading", { name: "Needs action" })).toBeInTheDocument();
});

test("a wrong code is explained and they can try again", async () => {
  renderApp("/login/code", {
    "POST /api/auth/2fa/verify": {
      status: 400,
      body: { detail: "That code isn't right. Please try again." },
    },
  });

  await enter("6-digit code", "000000", "Log in");

  expect(await screen.findByRole("alert")).toHaveTextContent("That code isn't right.");
  expect(screen.getByLabelText("6-digit code")).toBeInTheDocument();
});

test("too many wrong codes end the session: back to login, with the reason", async () => {
  renderApp("/login/code", {
    "POST /api/auth/2fa/verify": {
      status: 401,
      body: { detail: "Too many incorrect codes. Please log in again." },
    },
  });

  await enter("6-digit code", "000000", "Log in");

  expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Too many incorrect codes.");
});

test("a recovery code logs in and says how many are left", async () => {
  const { calls } = renderApp("/login/code", {
    "POST /api/auth/2fa/recover": { body: { remaining_recovery_codes: 2 } },
    "GET /api/auth/me": { body: SAM },
  });
  const user = userEvent.setup();

  await user.click(screen.getByRole("button", { name: "Lost your phone? Use a recovery code" }));
  await enter("Recovery code", "AAAA-1111", "Use recovery code");

  expect(await screen.findByText("You have 2 codes left.")).toBeInTheDocument();
  expect(screen.getByText(/Running low/)).toBeInTheDocument();
  expect(calls.map((c) => c.path)).toEqual(["/api/auth/2fa/recover"]);

  await user.click(screen.getByRole("button", { name: "Continue to Casetrack" }));
  expect(await screen.findByRole("heading", { name: "Needs action" })).toBeInTheDocument();
});
