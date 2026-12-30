import { screen, within } from "@testing-library/react";

import { caseRow, dueCase } from "@/test/cases";
import { renderApp, SAM } from "@/test/render-app";

function withCases(due: unknown[], noNextContact: unknown[] = []) {
  return {
    "GET /api/auth/me": { body: SAM },
    "GET /api/cases/needs-action": { body: { due, no_next_contact: noNextContact } },
  };
}

test("lists due cases with their details, overdue in amber", async () => {
  renderApp(
    "/needs-action",
    withCases([
      dueCase(7, {
        client_name: "Hannah & Tom Whitlock",
        client_reference: "CLA000412",
        mortgage_type: "remortgage",
        stage: "docs_outstanding",
        lender: "Northgate BS",
        loan_amount_pence: 28_500_000,
        next_contact_date: "2026-12-28",
      }),
      dueCase(0, { client_name: "Grace Mills", next_contact_date: "2027-01-04" }),
    ]),
  );

  const table = await screen.findByRole("table", { name: /due for contact/i });
  const [first, second] = within(table).getAllByRole("row").slice(1);
  expect(first).toHaveTextContent("Hannah & Tom Whitlock");
  expect(first).toHaveTextContent("CLA000412");
  expect(first).toHaveTextContent("Remortgage");
  expect(first).toHaveTextContent("Docs outstanding");
  expect(first).toHaveTextContent("Northgate BS");
  expect(first).toHaveTextContent("£285,000");
  expect(first).toHaveTextContent("28 Dec");
  expect(within(first as HTMLElement).getByText("7 days overdue")).toHaveClass("text-attention");
  expect(within(second as HTMLElement).getByText("Due today")).not.toHaveClass("text-attention");
});

test("each client links to its case", async () => {
  const row = dueCase(1, { client_name: "Priya Nair" });
  renderApp("/needs-action", withCases([row]));

  expect(await screen.findByRole("link", { name: "Priya Nair" })).toHaveAttribute(
    "href",
    `/cases/${row.id}`,
  );
});

test("cases with no next contact date are listed separately, with when they were added", async () => {
  renderApp(
    "/needs-action",
    withCases([], [caseRow({ client_name: "Sofia Marsh", created_at: "2026-12-12T10:00:00Z" })]),
  );

  const table = await screen.findByRole("table", { name: /no next contact date/i });
  expect(table).toHaveTextContent("Sofia Marsh");
  expect(table).toHaveTextContent("12 Dec 2026");
  expect(table).toHaveTextContent("No ref");
  expect(screen.queryByRole("table", { name: /due for contact/i })).not.toBeInTheDocument();
});

test("missing details read as none, not blank", async () => {
  renderApp("/needs-action", withCases([dueCase(1, { lender: null, loan_amount_pence: null })]));

  const table = await screen.findByRole("table", { name: /due for contact/i });
  expect(within(table).getAllByText("None")).toHaveLength(2);
});

test("says so when nothing needs action", async () => {
  renderApp("/needs-action", withCases([]));

  expect(await screen.findByText("Nothing needs you today.")).toBeInTheDocument();
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("the side bar shows how many cases need action", async () => {
  renderApp("/pipeline", withCases([dueCase(1), dueCase(0)], [caseRow()]));

  const link = await screen.findByRole("link", { name: /needs action/i });
  expect(await within(link).findByText("3")).toBeInTheDocument();
});

test("a failed load says so", async () => {
  renderApp("/needs-action", {
    "GET /api/auth/me": { body: SAM },
    "GET /api/cases/needs-action": { status: 500, body: { detail: "Internal Server Error" } },
  });

  expect(await screen.findByRole("alert")).toHaveTextContent("Cases couldn't be loaded.");
});
