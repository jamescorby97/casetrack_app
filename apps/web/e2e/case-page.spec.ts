/**
 * The case page against the real API: stage moves, the actual-fee rule,
 * not proceeding and reopening.
 */
import { expect, test, type Page } from "@playwright/test";

import { signUp } from "./helpers";

async function newCase(page: Page): Promise<void> {
  const client = await page.request.post("/api/clients", {
    data: { first_applicant: { first_name: "Priya", last_name: "Example" } },
  });
  const clientId = ((await client.json()) as { id: string }).id;
  const created = await page.request.post(`/api/clients/${clientId}/cases`, {
    data: { mortgage_type: "ftb", lender: "Harbour Bank", loan_amount_pence: 21_250_000 },
  });
  const caseId = ((await created.json()) as { id: string }).id;
  await page.goto(`/cases/${caseId}`);
  await expect(page.getByRole("heading", { name: "Priya Example" })).toBeVisible();
}

const history = (page: Page) =>
  page.getByRole("list", { name: "Stage history" }).getByRole("listitem");

test("move through the stages, complete, and record the actual fee", async ({ page }) => {
  await signUp(page);
  await newCase(page);

  await page.getByRole("button", { name: "Move to meeting completed" }).click();
  await expect(history(page).first()).toContainText("Moved to Meeting completed from new lead");

  // Skip ahead, then go back: both allowed, both recorded.
  await page.getByRole("combobox", { name: "Move to another stage" }).selectOption("application");
  await expect(history(page).first()).toContainText("Moved to Application");
  await page.getByRole("combobox", { name: "Move to another stage" }).selectOption("fact_find");
  await expect(history(page).first()).toContainText("Moved to Fact find from application");
  await expect(history(page)).toHaveCount(4);

  // The actual fee waits for completion.
  await page.getByRole("button", { name: "Edit details" }).click();
  await expect(page.getByLabel("Actual proc fee (£)")).toBeDisabled();
  await page.getByLabel("Expected proc fee (£)").fill("1,062.50");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("£1,062.50")).toBeVisible();

  await page.getByRole("combobox", { name: "Move to another stage" }).selectOption("complete");
  await expect(
    page.getByRole("list", { name: "Stages" }).getByText("Complete", { exact: true }),
  ).toHaveAttribute("aria-current", "step");
  await page.getByRole("button", { name: "Edit details" }).click();
  await page.getByLabel("Actual proc fee (£)").fill("1,100");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("£1,100")).toBeVisible();

  // With an actual fee recorded, the API refuses to move out of complete.
  await page.getByRole("combobox", { name: "Move to another stage" }).selectOption("offered");
  await expect(page.getByRole("alert")).toHaveText(
    "Remove the actual proc fee before moving this case out of complete.",
  );
});

test("not proceeding makes the case read-only until reopened", async ({ page }) => {
  await signUp(page);
  await newCase(page);

  await page.getByRole("button", { name: "Mark not proceeding" }).click();
  await page.getByLabel("Why isn't it proceeding?").selectOption({ label: "Declined" });
  await page
    .getByRole("form", { name: "Mark not proceeding" })
    .getByRole("button", { name: "Mark not proceeding" })
    .click();

  await expect(page.getByRole("status")).toContainText("Not proceeding · Declined");
  await expect(page.getByRole("button", { name: "Edit details" })).toHaveCount(0);
  await expect(page.getByRole("combobox", { name: "Move to another stage" })).toHaveCount(0);

  await page.getByRole("button", { name: "Reopen case" }).click();
  await expect(page.getByRole("button", { name: "Edit details" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Move to meeting completed" })).toBeVisible();
});

test("notes: added, kept, newest first, also on a not-proceeding case", async ({ page }) => {
  await signUp(page);
  await newCase(page);
  const notes = page.getByRole("list", { name: "Notes, newest first" }).getByRole("listitem");

  await page.getByLabel("New note").fill("Called client, waiting on payslips.");
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(notes).toHaveCount(1);
  await page.getByLabel("New note").fill("Payslips in.\nSending to lender.");
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(notes).toHaveCount(2);

  await page.reload();
  await expect(notes.first()).toContainText("Payslips in.");
  await expect(notes.last()).toContainText("Called client");

  await page.getByRole("button", { name: "Mark not proceeding" }).click();
  await page.getByLabel("Why isn't it proceeding?").selectOption({ label: "Withdrawn" });
  await page
    .getByRole("form", { name: "Mark not proceeding" })
    .getByRole("button", { name: "Mark not proceeding" })
    .click();
  await page.getByLabel("New note").fill("Client may come back in March.");
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(notes.first()).toContainText("Client may come back in March.");
});
