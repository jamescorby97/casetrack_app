/** Steps shared by end-to-end tests. Every adviser is new and made up. */
import { expect, type Page } from "@playwright/test";

import { totpCode } from "./totp";

export const PASSWORD = "blue kettle river lamp";

export type Adviser = { email: string; secret: string; recoveryCodes: string[] };

/** Sign up a brand-new adviser and set up 2FA, ending on Needs action. */
export async function signUp(page: Page, fullName = "Sam Example"): Promise<Adviser> {
  const email = `e2e-${String(Date.now())}-${String(Math.random()).slice(2, 8)}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Full name").fill(fullName);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();

  // Read the key as a person would type it into their app.
  await expect(page.getByRole("img", { name: "QR code for your authenticator app" })).toBeVisible();
  const secret = (await page.getByTestId("totp-key").innerText()).replace(/\s/g, "");
  await page.getByLabel("6-digit code").fill(totpCode(secret));
  await page.getByRole("button", { name: "Confirm code" }).click();

  const list = page.getByRole("list", { name: "Recovery codes" });
  const recoveryCodes = (await list.innerText()).split("\n");
  await page.getByLabel("I've saved these codes somewhere safe").check();
  await page.getByRole("button", { name: "Continue to Casetrack" }).click();
  await expect(page.getByRole("heading", { name: "Needs action" })).toBeVisible();
  return { email, secret, recoveryCodes };
}

export async function logIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
}

/** A UK calendar date, `daysFromToday` away, as the API expects: "2027-01-03". */
export function ukDate(daysFromToday: number): string {
  const moment = new Date(Date.now() + daysFromToday * 24 * 60 * 60 * 1000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London" }).format(moment);
}
