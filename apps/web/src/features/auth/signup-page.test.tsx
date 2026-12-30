import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderApp } from "@/test/render-app";

async function fillIn(password = "blue kettle river") {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Full name"), "Sam Example");
  await user.type(screen.getByLabelText("Email"), "sam@example.com");
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Create account" }));
}

test("signs up as an adviser, logs in and goes to 2FA setup", async () => {
  const { calls } = renderApp("/signup", {
    "POST /api/auth/signup": { status: 201, body: {} },
    "POST /api/auth/login": { body: { two_factor: "setup_required", full_name: "Sam" } },
    "POST /api/auth/2fa/setup": { body: { setup_uri: "otpauth://totp/x", secret: "ABCD" } },
  });

  await fillIn();

  expect(
    await screen.findByRole("heading", { name: "Set up two-factor authentication" }),
  ).toBeInTheDocument();
  // No firm questions: the API gives each adviser their own firm.
  expect(calls[0]).toMatchObject({
    method: "POST",
    path: "/api/auth/signup",
    body: { full_name: "Sam Example", email: "sam@example.com", password: "blue kettle river" },
  });
  expect(calls[1]?.path).toBe("/api/auth/login");
});

test("shows why a password was refused", async () => {
  renderApp("/signup", {
    "POST /api/auth/signup": {
      status: 422,
      body: { detail: "This password is too common. Please choose another." },
    },
  });

  await fillIn("password1234");

  expect(await screen.findByRole("alert")).toHaveTextContent("This password is too common.");
});
