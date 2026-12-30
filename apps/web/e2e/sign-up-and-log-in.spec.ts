/**
 * The whole way in, for real: sign up, set up 2FA, save recovery codes, log
 * out, log back in with a code, and use a recovery code.
 */
import { expect, test, type Page } from "@playwright/test";

import { totpCode } from "./totp";

const PASSWORD = "blue kettle river lamp";

async function logIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
}

test("sign up, set up 2FA, log out and back in", async ({ page }) => {
  const email = `e2e-${String(Date.now())}-${String(Math.random()).slice(2, 8)}@example.com`;

  // Sign up: no firm questions.
  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Sam Example");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();

  // 2FA setup: read the key as a person would type it into their app.
  await expect(
    page.getByRole("heading", { name: "Set up two-factor authentication" }),
  ).toBeVisible();
  await expect(page.getByRole("img", { name: "QR code for your authenticator app" })).toBeVisible();
  const secret = (await page.getByTestId("totp-key").innerText()).replace(/\s/g, "");
  await page.getByLabel("6-digit code").fill(totpCode(secret));
  await page.getByRole("button", { name: "Confirm code" }).click();

  // Recovery codes: can't continue until ticked.
  const codes = (await page.getByRole("list", { name: "Recovery codes" }).innerText()).split("\n");
  expect(codes).toHaveLength(10);
  const proceed = page.getByRole("button", { name: "Continue to Casetrack" });
  await expect(proceed).toBeDisabled();
  await page.getByLabel("I've saved these codes somewhere safe").check();
  await proceed.click();

  await expect(page.getByRole("heading", { name: "Needs action" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Main" })).toContainText("Sam Example");

  // Log out, then back in with the next code (each code works only once).
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
  await logIn(page, email);
  await page.getByLabel("6-digit code").fill(totpCode(secret, 1));
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Needs action" })).toBeVisible();

  // Lost phone: a recovery code works once.
  await page.getByRole("button", { name: "Log out" }).click();
  await logIn(page, email);
  await page.getByRole("button", { name: "Lost your phone? Use a recovery code" }).click();
  await page.getByLabel("Recovery code").fill(codes[0] ?? "");
  await page.getByRole("button", { name: "Use recovery code" }).click();
  await expect(page.getByText("You have 9 codes left.")).toBeVisible();
  await page.getByRole("button", { name: "Continue to Casetrack" }).click();
  await expect(page.getByRole("heading", { name: "Needs action" })).toBeVisible();
});

test("the app is closed to anyone not logged in", async ({ page }) => {
  await page.goto("/pipeline");

  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
});
