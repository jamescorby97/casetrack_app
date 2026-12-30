import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderApp } from "@/test/render-app";

async function logIn() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Email"), "sam@example.com");
  await user.type(screen.getByLabelText("Password"), "blue kettle river");
  await user.click(screen.getByRole("button", { name: "Log in" }));
}

test("a correct password leads to the code screen", async () => {
  const { calls } = renderApp("/login", {
    "POST /api/auth/login": { body: { two_factor: "code_required", full_name: "Sam" } },
  });

  await logIn();

  expect(await screen.findByRole("heading", { name: "Enter your code" })).toBeInTheDocument();
  expect(calls[0]?.body).toEqual({ email: "sam@example.com", password: "blue kettle river" });
});

test("the first login leads to 2FA setup", async () => {
  renderApp("/login", {
    "POST /api/auth/login": { body: { two_factor: "setup_required", full_name: "Sam" } },
    "POST /api/auth/2fa/setup": { body: { setup_uri: "otpauth://totp/x", secret: "ABCD" } },
  });

  await logIn();

  expect(
    await screen.findByRole("heading", { name: "Set up two-factor authentication" }),
  ).toBeInTheDocument();
});

test("a refused login shows the server's message", async () => {
  renderApp("/login", {
    "POST /api/auth/login": { status: 401, body: { detail: "Email or password is incorrect." } },
  });

  await logIn();

  expect(await screen.findByRole("alert")).toHaveTextContent("Email or password is incorrect.");
});

test("explains when the session has ended", () => {
  renderApp("/login?ended=1", {});

  expect(screen.getByRole("status")).toHaveTextContent("Your session has ended. Log in again.");
});
