import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ukToday } from "@/lib/format";
import { caseRow } from "@/test/cases";
import { renderApp, SAM } from "@/test/render-app";

/** A UK date `days` from today, as the API writes it. */
function fromToday(days: number): string {
  return ukToday(new Date(Date.now() + days * 24 * 60 * 60 * 1000));
}

const ACTIVE = [
  caseRow({
    client_name: "Hannah Whitlock",
    client_reference: "CLA000412",
    stage: "application",
    mortgage_type: "ftb",
    lender: "Harbour Bank",
    loan_amount_pence: 21_250_000,
    next_contact_date: fromToday(-2),
  }),
  caseRow({
    client_name: "Leon Brennan",
    stage: "new_lead",
    mortgage_type: "remortgage",
    lender: "Northgate BS",
    next_contact_date: fromToday(5),
  }),
  caseRow({ client_name: "Sofia Marsh", stage: "offered", mortgage_type: "ftb" }),
];
const COMPLETE = caseRow({ client_name: "Grace Mills", stage: "complete" });
const DROPPED = caseRow({
  client_name: "Daniel Okafor",
  stage: "fact_find",
  not_proceeding_reason: "went_elsewhere",
  not_proceeding_at: "2026-12-20T10:00:00Z",
});

/** Active cases only, as the API answers by default. */
function api() {
  return {
    "GET /api/auth/me": { body: SAM },
    "GET /api/cases": { body: { cases: ACTIVE } },
  };
}

/** As the API answers with both toggles on. */
function apiWithClosedCases() {
  return {
    "GET /api/auth/me": { body: SAM },
    "GET /api/cases": { body: { cases: [...ACTIVE, COMPLETE, DROPPED] } },
  };
}

/** Client names in the order the grid presents them (its aria-rowindex). */
function clientNames(): string[] {
  const rows = [...document.querySelectorAll<HTMLElement>('[role="row"][row-index]')];
  return rows
    .sort(
      (a, b) => Number(a.getAttribute("aria-rowindex")) - Number(b.getAttribute("aria-rowindex")),
    )
    .map((row) => row.querySelector("a")?.textContent ?? "");
}

/** Waits for the grid's rows, then returns the grid to look inside. */
async function grid(): Promise<HTMLElement> {
  await screen.findByText("Hannah Whitlock");
  const element = document.querySelector<HTMLElement>('[role="treegrid"], [role="grid"]');
  if (!element) throw new Error("No grid on the page");
  return element;
}

test("shows each case with its client, stage and figures", async () => {
  renderApp("/pipeline", api());
  const table = await grid();

  expect(within(table).getByText("CLA000412")).toBeInTheDocument();
  expect(within(table).getByText("Application")).toBeInTheDocument();
  expect(within(table).getByText("£212,500")).toBeInTheDocument();
  expect(within(table).getByText("Harbour Bank")).toBeInTheDocument();
  expect(screen.getByTestId("case-count")).toHaveTextContent("3 cases");
  expect(screen.getByRole("link", { name: "Hannah Whitlock" })).toHaveAttribute(
    "href",
    `/cases/${ACTIVE[0]?.id ?? ""}`,
  );
});

test("overdue cases get the amber label; future dates don't", async () => {
  renderApp("/pipeline", api());
  await grid();

  expect(screen.getByText("2 days overdue")).toHaveClass("text-attention");
  expect(screen.queryAllByText(/overdue|Due today/)).toHaveLength(1);
  expect(screen.getByText("Not set")).toBeInTheDocument();
});

test("search matches client name, reference or lender", async () => {
  renderApp("/pipeline", api());
  await grid();
  const user = userEvent.setup();
  const search = screen.getByRole("searchbox", { name: /search/i });

  await user.type(search, "northgate");
  await waitFor(() => {
    expect(clientNames()).toEqual(["Leon Brennan"]);
  });
  expect(screen.getByTestId("case-count")).toHaveTextContent("1 of 3 cases");

  await user.clear(search);
  await user.type(search, "cla000412");
  await waitFor(() => {
    expect(clientNames()).toEqual(["Hannah Whitlock"]);
  });
});

test("the Stage and Type dropdowns filter", async () => {
  renderApp("/pipeline", api());
  await grid();
  const user = userEvent.setup();

  await user.selectOptions(screen.getByRole("combobox", { name: "Type" }), "ftb");
  await waitFor(() => {
    expect(clientNames().sort()).toEqual(["Hannah Whitlock", "Sofia Marsh"]);
  });

  await user.selectOptions(screen.getByRole("combobox", { name: "Stage" }), "offered");
  await waitFor(() => {
    expect(clientNames()).toEqual(["Sofia Marsh"]);
  });
});

test("sorting by stage follows the stage order, not the alphabet", async () => {
  renderApp("/pipeline", api());
  await grid();
  const user = userEvent.setup();

  await user.click(screen.getByText("Stage", { selector: ".ag-header-cell-text" }));

  // new lead → application → offered (alphabetically it would be
  // application, new lead, offered).
  await waitFor(() => {
    expect(clientNames()).toEqual(["Leon Brennan", "Hannah Whitlock", "Sofia Marsh"]);
  });
});

test("the toggles ask the API for closed cases and are kept in the address", async () => {
  const { calls, router } = renderApp("/pipeline", apiWithClosedCases());
  await grid();
  const user = userEvent.setup();
  const pipelineQueries = () => calls.filter((c) => c.path === "/api/cases").map((c) => c.query);

  expect(pipelineQueries()).toEqual([""]);

  await user.click(screen.getByRole("checkbox", { name: "Show completed" }));
  await user.click(screen.getByRole("checkbox", { name: "Show not proceeding" }));

  await waitFor(() => {
    expect(pipelineQueries().at(-1)).toBe("?include=complete&include=not_proceeding");
  });
  expect(router.state.location.search).toBe("?include=complete&include=not_proceeding");
});

test("a not-proceeding case says so, with its reason", async () => {
  renderApp("/pipeline?include=not_proceeding", apiWithClosedCases());

  expect(await screen.findByText("Not proceeding · Went elsewhere")).toBeInTheDocument();
  expect(screen.getByRole("checkbox", { name: "Show not proceeding" })).toBeChecked();
  const row = screen.getByText("Daniel Okafor").closest('[role="row"]');
  expect(row).toHaveClass("text-muted-foreground");
  expect(within(row as HTMLElement).queryByText(/overdue/)).not.toBeInTheDocument();
});
