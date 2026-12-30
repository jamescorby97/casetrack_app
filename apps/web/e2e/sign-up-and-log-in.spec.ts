/**
 * The whole way in, for real: sign up, set up 2FA, save recovery codes, log
 * out, log back in with a code, and use a recovery code.
 */
import { expect, test } from "@playwright/test";

import { logIn, signUp } from "./helpers";
import { totpCode } from "./totp";

test("sign up, set up 2FA, log out and back in", async ({ page }) => {
  const { email, secret, recoveryCodes } = await signUp(page);
  expect(recoveryCodes).toHaveLength(10);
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
  await page.getByLabel("Recovery code").fill(recoveryCodes[0] ?? "");
  await page.getByRole("button", { name: "Use recovery code" }).click();
  await expect(page.getByText("You have 9 codes left.")).toBeVisible();
  await page.getByRole("button", { name: "Continue to Casetrack" }).click();
  await expect(page.getByRole("heading", { name: "Needs action" })).toBeVisible();
});

test("the app is closed to anyone not logged in", async ({ page }) => {
  await page.goto("/pipeline");

  await expect(page.getByRole("heading", { name: "Log in" })).toBeVisible();
});
