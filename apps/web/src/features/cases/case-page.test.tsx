import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { theCase as makeCase } from "@/test/cases";
import { client } from "@/test/clients";
import { renderApp, SAM, type FakeApi } from "@/test/render-app";

type CaseDetail = components["schemas"]["CaseDetailResponse"];

const HOUSEHOLD = client({
  client_reference: "CLA000398",
  first_applicant: { first_name: "Priya", last_name: "Nair", email: null, phone: null },
});

function detail(overrides: Partial<CaseDetail> = {}): CaseDetail {
  return {
    ...makeCase({ client_id: HOUSEHOLD.id }),
    mortgage_type: "ftb",
    stage: "application",
    lender: "Harbour Bank",
    loan_amount_pence: 21_250_000,
    property_value_pence: 25_000_000,
    expected_proc_fee_pence: 106_250,
    stage_history: [
      { from_stage: null, to_stage: "new_lead", changed_at: "2026-12-01T10:00:00Z" },
      { from_stage: "new_lead", to_stage: "application", changed_at: "2027-01-04T09:15:00Z" },
    ],
    notes: [],
    ...overrides,
  };
}

function api(theCase: CaseDetail, extra: FakeApi = {}): FakeApi {
  return {
    "GET /api/auth/me": { body: SAM },
    [`GET /api/cases/${theCase.id}`]: { body: theCase },
    [`GET /api/clients/${HOUSEHOLD.id}`]: { body: HOUSEHOLD },
    ...extra,
  };
}

test("shows who it's for, where it's got to, its figures and history", async () => {
  const theCase = detail();
  renderApp(`/cases/${theCase.id}`, api(theCase));

  expect(await screen.findByRole("heading", { name: "Priya Nair CLA000398" })).toBeInTheDocument();
  expect(screen.getByText("First-time buyer · Harbour Bank")).toBeInTheDocument();
  const stages = screen.getByRole("list", { name: "Stages" });
  expect(within(stages).getByText("Application")).toHaveAttribute("aria-current", "step");
  expect(screen.getByText("£212,500")).toBeInTheDocument();
  expect(screen.getByText("£1,062.50")).toBeInTheDocument();
  expect(screen.getByText("Once complete")).toBeInTheDocument(); // actual fee

  const history = within(screen.getByRole("list", { name: "Stage history" })).getAllByRole(
    "listitem",
  );
  expect(history[0]).toHaveTextContent("Moved to Application from new lead");
  expect(history[0]).toHaveTextContent("4 Jan 2027, 09:15");
  expect(history[1]).toHaveTextContent("Case created at new lead");
});

test("one click moves to the next stage", async () => {
  const theCase = detail();
  const { calls } = renderApp(
    `/cases/${theCase.id}`,
    api(theCase, { [`POST /api/cases/${theCase.id}/stage`]: { body: theCase } }),
  );

  await userEvent.setup().click(await screen.findByRole("button", { name: "Move to offered" }));

  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ stage: "offered" });
});

test("Move to… skips or goes back", async () => {
  const theCase = detail();
  const { calls } = renderApp(
    `/cases/${theCase.id}`,
    api(theCase, { [`POST /api/cases/${theCase.id}/stage`]: { body: theCase } }),
  );

  await userEvent
    .setup()
    .selectOptions(
      await screen.findByRole("combobox", { name: "Move to another stage" }),
      "fact_find",
    );

  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ stage: "fact_find" });
});

test("a refused move shows the reason", async () => {
  const theCase = detail({ stage: "complete", actual_proc_fee_pence: 99_000 });
  renderApp(
    `/cases/${theCase.id}`,
    api(theCase, {
      [`POST /api/cases/${theCase.id}/stage`]: {
        status: 409,
        body: { detail: "Remove the actual proc fee before moving this case out of complete." },
      },
    }),
  );
  expect(screen.queryByRole("button", { name: /^Move to / })).not.toBeInTheDocument();

  await userEvent
    .setup()
    .selectOptions(
      await screen.findByRole("combobox", { name: "Move to another stage" }),
      "offered",
    );

  expect(await screen.findByRole("alert")).toHaveTextContent("Remove the actual proc fee");
});

test("mark not proceeding with a reason", async () => {
  const theCase = detail();
  const { calls } = renderApp(
    `/cases/${theCase.id}`,
    api(theCase, { [`POST /api/cases/${theCase.id}/not-proceeding`]: { body: theCase } }),
  );
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Mark not proceeding" }));
  const form = screen.getByRole("form", { name: "Mark not proceeding" });
  await user.selectOptions(within(form).getByLabelText("Why isn't it proceeding?"), "declined");
  await user.click(within(form).getByRole("button", { name: "Mark not proceeding" }));

  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ reason: "declined" });
});

test("a not-proceeding case is read-only until reopened", async () => {
  const theCase = detail({
    not_proceeding_reason: "went_elsewhere",
    not_proceeding_at: "2026-12-20T10:00:00Z",
  });
  const { calls } = renderApp(
    `/cases/${theCase.id}`,
    api(theCase, { [`POST /api/cases/${theCase.id}/reopen`]: { body: theCase } }),
  );

  expect(await screen.findByRole("status")).toHaveTextContent(
    "Not proceeding · Went elsewhere since 20 Dec 2026",
  );
  expect(screen.queryByRole("button", { name: /^Move to/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("combobox", { name: "Move to another stage" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Edit details" })).not.toBeInTheDocument();

  await userEvent.setup().click(screen.getByRole("button", { name: "Reopen case" }));

  expect(calls.some((c) => c.path === `/api/cases/${theCase.id}/reopen`)).toBe(true);
});

test("the actual fee can't be entered before completion, and isn't sent", async () => {
  const theCase = detail();
  const { calls } = renderApp(
    `/cases/${theCase.id}`,
    api(theCase, { [`PATCH /api/cases/${theCase.id}`]: { body: theCase } }),
  );
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Edit details" }));
  expect(screen.getByLabelText("Actual proc fee (£)")).toBeDisabled();
  await user.clear(screen.getByLabelText("Loan (£)"));
  await user.type(screen.getByLabelText("Loan (£)"), "215,000");
  await user.click(screen.getByRole("button", { name: "Save changes" }));

  await screen.findByRole("button", { name: "Edit details" });
  const body = calls.find((c) => c.method === "PATCH")?.body as Record<string, unknown>;
  expect(body).toMatchObject({ loan_amount_pence: 21_500_000, lender: "Harbour Bank" });
  expect(body).not.toHaveProperty("actual_proc_fee_pence");
});

test("once complete, the actual fee is entered with the other details", async () => {
  const theCase = detail({ stage: "complete" });
  const { calls } = renderApp(
    `/cases/${theCase.id}`,
    api(theCase, { [`PATCH /api/cases/${theCase.id}`]: { body: theCase } }),
  );
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Edit details" }));
  await user.type(screen.getByLabelText("Actual proc fee (£)"), "1,100");
  await user.click(screen.getByRole("button", { name: "Save changes" }));

  await screen.findByRole("button", { name: "Edit details" });
  expect(calls.find((c) => c.method === "PATCH")?.body).toMatchObject({
    actual_proc_fee_pence: 110_000,
  });
});

test("an unknown case says so", async () => {
  renderApp("/cases/nope", {
    "GET /api/auth/me": { body: SAM },
    "GET /api/cases/nope": { status: 404, body: { detail: "Case not found." } },
  });

  expect(await screen.findByRole("heading", { name: "Case not found" })).toBeInTheDocument();
});
