import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderApp, SAM } from "@/test/render-app";

const CODES = ["AAAA-1111", "BBBB-2222", "CCCC-3333"];

function api() {
  return {
    "POST /api/auth/2fa/setup": {
      body: { setup_uri: "otpauth://totp/Casetrack:sam", secret: "JBSWY3DPEHPK3PXP" },
    },
    "POST /api/auth/2fa/confirm": (body: unknown) =>
      (body as { code: string }).code === "123456"
        ? { body: { recovery_codes: CODES } }
        : { status: 400, body: { detail: "That code isn't right. Please try again." } },
    "GET /api/auth/me": { body: SAM },
  };
}

test("shows the QR code and the key to type", async () => {
  renderApp("/setup-2fa", api());

  expect(await screen.findByTitle("QR code for your authenticator app")).toBeInTheDocument();
  expect(screen.getByText("JBSW Y3DP EHPK 3PXP")).toBeInTheDocument();
});

test("asks the server for a secret exactly once, even when mounted twice", async () => {
  // A second request would replace the secret behind the QR code on screen.
  const { calls } = renderApp("/setup-2fa", api(), { strict: true });

  await screen.findByTitle("QR code for your authenticator app");

  expect(calls.filter((c) => c.path === "/api/auth/2fa/setup")).toHaveLength(1);
});

test("a wrong code is explained", async () => {
  renderApp("/setup-2fa", api());
  const user = userEvent.setup();
  await screen.findByTitle("QR code for your authenticator app");

  await user.type(screen.getByLabelText("6-digit code"), "000000");
  await user.click(screen.getByRole("button", { name: "Confirm code" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("That code isn't right.");
});

test("a right code shows the recovery codes, which must be saved before continuing", async () => {
  renderApp("/setup-2fa", api());
  const user = userEvent.setup();
  await screen.findByTitle("QR code for your authenticator app");

  await user.type(screen.getByLabelText("6-digit code"), "123456");
  await user.click(screen.getByRole("button", { name: "Confirm code" }));

  const list = await screen.findByRole("list", { name: "Recovery codes" });
  expect(list).toHaveTextContent(CODES.join(""));
  const proceed = screen.getByRole("button", { name: "Continue to Casetrack" });
  expect(proceed).toBeDisabled();

  await user.click(screen.getByLabelText("I've saved these codes somewhere safe"));
  await user.click(proceed);

  expect(await screen.findByRole("heading", { name: "Needs action" })).toBeInTheDocument();
});

test("without a password login, goes back to the login page", async () => {
  renderApp("/setup-2fa", {
    "POST /api/auth/2fa/setup": { status: 401, body: { detail: "Please log in." } },
  });

  expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
});
