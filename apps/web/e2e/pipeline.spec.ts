/**
 * The pipeline in a real browser: the real AG Grid against the real API.
 * Cases are created through the API (the screens for that come later).
 */
import { expect, test, type Page } from "@playwright/test";

import { signUp, ukDate } from "./helpers";

async function addCase(page: Page, firstName: string, body: Record<string, unknown>) {
  const client = await page.request.post("/api/clients", {
    data: { first_applicant: { first_name: firstName, last_name: "Example" } },
  });
  const clientId = ((await client.json()) as { id: string }).id;
  const created = await page.request.post(`/api/clients/${clientId}/cases`, { data: body });
  expect(created.ok()).toBe(true);
  return ((await created.json()) as { id: string }).id;
}

test("pipeline: active by default, closed cases on request, search, open a case", async ({
  page,
}) => {
  // AG Grid reports misconfiguration (e.g. a missing module) in the console.
  const gridWarnings: string[] = [];
  page.on("console", (message) => {
    if (message.text().includes("AG Grid")) gridWarnings.push(message.text());
  });

  await signUp(page);
  await addCase(page, "Hannah", {
    mortgage_type: "ftb",
    lender: "Harbour Bank",
    loan_amount_pence: 21_250_000,
    next_contact_date: ukDate(-2),
  });
  await addCase(page, "Leon", { mortgage_type: "remortgage", lender: "Northgate BS" });
  const done = await addCase(page, "Grace", { mortgage_type: "home_mover" });
  await page.request.post(`/api/cases/${done}/stage`, { data: { stage: "complete" } });
  const dropped = await addCase(page, "Daniel", { mortgage_type: "btl_purchase" });
  await page.request.post(`/api/cases/${dropped}/not-proceeding`, {
    data: { reason: "declined" },
  });

  await page.getByRole("link", { name: "Pipeline" }).click();
  const grid = page.getByRole("grid");
  await expect(page.getByTestId("case-count")).toHaveText("2 cases");
  await expect(grid).toContainText("Hannah Example");
  await expect(grid).toContainText("£212,500");
  await expect(grid).toContainText("2 days overdue");
  await expect(grid).not.toContainText("Grace Example");

  await page.getByRole("checkbox", { name: "Show completed" }).check();
  await page.getByRole("checkbox", { name: "Show not proceeding" }).check();
  await expect(page.getByTestId("case-count")).toHaveText("4 cases");
  await expect(grid).toContainText("Not proceeding · Declined");
  await expect(page).toHaveURL(/include=complete&include=not_proceeding/);

  await page.getByRole("searchbox", { name: /search/i }).fill("northgate");
  await expect(page.getByTestId("case-count")).toHaveText("1 of 4 cases");
  await expect(grid).toContainText("Leon Example");
  await expect(grid).not.toContainText("Hannah Example");

  await page.getByRole("searchbox", { name: /search/i }).fill("");
  await page.getByRole("combobox", { name: "Type" }).selectOption("ftb");
  await expect(page.getByTestId("case-count")).toHaveText("1 of 4 cases");
  await expect(grid).toContainText("Hannah Example");
  await page.getByRole("combobox", { name: "Type" }).selectOption("");
  await page.getByRole("searchbox", { name: /search/i }).fill("northgate");
  await expect(page.getByTestId("case-count")).toHaveText("1 of 4 cases");
  await expect(grid.getByRole("row")).toHaveCount(2); // header + Leon, once redrawn

  // Clicking a row opens its case.
  await grid.getByText("Remortgage").click();
  await expect(page).toHaveURL(/\/cases\/[0-9a-f-]{36}$/);

  expect(gridWarnings).toEqual([]);
});
