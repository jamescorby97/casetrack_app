/**
 * Adding and editing clients and cases through the screens, against the real
 * API: the way an adviser will actually use it.
 */
import { expect, test } from "@playwright/test";

import { signUp, ukDate } from "./helpers";

test("new lead, edit the client, add a later case, find them everywhere", async ({ page }) => {
  await signUp(page);

  // A new lead from Needs action.
  await page.getByRole("link", { name: "New lead" }).click();
  const first = page.getByRole("group", { name: "First applicant" });
  await first.getByLabel("First name").fill("Priya");
  await first.getByLabel("Last name").fill("Example");
  await first.getByLabel("Email").fill("priya@example.com");
  await page.getByRole("button", { name: "Add a second applicant" }).click();
  const second = page.getByRole("group", { name: "Second applicant" });
  await second.getByLabel("First name").fill("Sam");
  await second.getByLabel("Last name").fill("Example");
  await page.getByLabel("Client reference").fill("cla000777");
  await page.getByLabel("Mortgage type").selectOption({ label: "First-time buyer" });
  await page.getByLabel("Lender").fill("Harbour Bank");
  await page.getByLabel("Loan (£)").fill("212,500");
  await page.getByLabel("Expected proc fee (£)").fill("1,062.50");
  await page.getByLabel("Next contact").fill(ukDate(-1));
  await page.getByRole("button", { name: "Create lead" }).click();

  // The client page: stored in capitals, both applicants, the first case.
  await expect(
    page.getByRole("heading", { name: "Priya Example & Sam Example CLA000777" }),
  ).toBeVisible();
  const cases = page.getByRole("table", { name: /cases/i });
  await expect(cases).toContainText("First-time buyer");
  await expect(cases).toContainText("£212,500");
  await expect(cases).toContainText("1 day overdue");

  // Edit in place.
  await page.getByRole("button", { name: "Edit details" }).click();
  await page
    .getByRole("group", { name: "First applicant" })
    .getByLabel("Phone")
    .fill("07700 900123");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("link", { name: "07700 900123" })).toBeVisible();

  // A later case.
  await page.getByRole("button", { name: "Add case" }).click();
  const form = page.getByRole("form", { name: "Add case" });
  await form.getByLabel("Mortgage type").selectOption({ label: "Remortgage" });
  await form.getByRole("button", { name: "Add case" }).click();
  await expect(cases.getByRole("row")).toHaveCount(3); // header + 2 cases

  // Found on the other screens.
  await page.getByRole("link", { name: /needs action/i }).click();
  await expect(page.getByRole("table", { name: /due for contact/i })).toContainText(
    "Priya Example & Sam Example",
  );
  await page.getByRole("link", { name: "Clients" }).click();
  await page.getByRole("searchbox").fill("07700");
  await expect(page.getByTestId("client-count")).toHaveText("1 client");
  await page.getByRole("link", { name: "Priya Example & Sam Example" }).click();
  await expect(page.getByRole("heading", { name: /Priya Example/ })).toBeVisible();
});

test("a duplicate client reference is refused with a clear message", async ({ page }) => {
  await signUp(page);
  for (const name of ["First", "Second"]) {
    await page.goto("/leads/new");
    const first = page.getByRole("group", { name: "First applicant" });
    await first.getByLabel("First name").fill(name);
    await first.getByLabel("Last name").fill("Example");
    await page.getByLabel("Client reference").fill("CLA000888");
    await page.getByLabel("Mortgage type").selectOption({ label: "Remortgage" });
    await page.getByRole("button", { name: "Create lead" }).click();
  }

  await expect(page.getByRole("alert")).toHaveText(
    "You already have a client with this client reference.",
  );
});
