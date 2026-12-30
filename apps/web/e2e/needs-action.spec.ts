/**
 * Needs action with real data. Clients and cases are created through the
 * real API (the screens for that come later), as the logged-in adviser:
 * page.request shares the browser's session cookie.
 */
import { expect, test } from "@playwright/test";

import { signUp, ukDate } from "./helpers";

test("an overdue case and a case with no next contact date", async ({ page }) => {
  await signUp(page);
  await expect(page.getByText("Nothing needs you today.")).toBeVisible();

  const client = await page.request.post("/api/clients", {
    data: { first_applicant: { first_name: "Priya", last_name: "Example" } },
  });
  expect(client.ok()).toBe(true);
  const clientId = ((await client.json()) as { id: string }).id;
  for (const body of [
    {
      mortgage_type: "ftb",
      lender: "Harbour Bank",
      loan_amount_pence: 21_250_000,
      next_contact_date: ukDate(-1),
    },
    { mortgage_type: "remortgage" },
    { mortgage_type: "home_mover", next_contact_date: ukDate(3) }, // not due yet
  ]) {
    expect((await page.request.post(`/api/clients/${clientId}/cases`, { data: body })).ok()).toBe(
      true,
    );
  }

  await page.reload();

  const due = page.getByRole("table", { name: /due for contact/i });
  await expect(due.getByRole("row")).toHaveCount(2); // header + one case
  await expect(due).toContainText("Priya Example");
  await expect(due).toContainText("First-time buyer");
  await expect(due).toContainText("£212,500");
  await expect(due).toContainText("1 day overdue");
  const noDate = page.getByRole("table", { name: /no next contact date/i });
  await expect(noDate).toContainText("Remortgage");
  await expect(page.getByRole("link", { name: /needs action/i })).toContainText("2");
});

test("another adviser's cases never appear", async ({ page, browser }) => {
  // Alice has an overdue case...
  await signUp(page, "Alice Example");
  const client = await page.request.post("/api/clients", {
    data: { first_applicant: { first_name: "Alices", last_name: "Client" } },
  });
  const clientId = ((await client.json()) as { id: string }).id;
  await page.request.post(`/api/clients/${clientId}/cases`, {
    data: { mortgage_type: "ftb", next_contact_date: ukDate(-1) },
  });

  // ...which Bella, in her own browser session, never sees.
  const bella = await browser.newPage();
  await signUp(bella, "Bella Example");
  await expect(bella.getByText("Nothing needs you today.")).toBeVisible();
  await expect(bella.getByText("Alices Client")).toHaveCount(0);
  await bella.close();
});
