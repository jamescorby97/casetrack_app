import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { theCase } from "@/test/cases";
import { client } from "@/test/clients";
import { renderApp, SAM, type FakeApi } from "@/test/render-app";

type CaseDetail = components["schemas"]["CaseDetailResponse"];

const HOUSEHOLD = client();

function detail(overrides: Partial<CaseDetail> = {}): CaseDetail {
  return {
    ...theCase({ client_id: HOUSEHOLD.id }),
    stage_history: [{ from_stage: null, to_stage: "new_lead", changed_at: "2026-12-01T10:00:00Z" }],
    notes: [],
    ...overrides,
  };
}

function api(c: CaseDetail, extra: FakeApi = {}): FakeApi {
  return {
    "GET /api/auth/me": { body: SAM },
    [`GET /api/cases/${c.id}`]: { body: c },
    [`GET /api/clients/${HOUSEHOLD.id}`]: { body: HOUSEHOLD },
    ...extra,
  };
}

test("notes are shown newest first, with their time and line breaks", async () => {
  const c = detail({
    notes: [
      { id: "n2", body: "Docs received.\nSending to lender.", created_at: "2027-01-08T14:30:00Z" },
      { id: "n1", body: "Called client, waiting on payslips.", created_at: "2027-01-03T09:00:00Z" },
    ],
  });
  renderApp(`/cases/${c.id}`, api(c));

  const list = await screen.findByRole("list", { name: "Notes, newest first" });
  const [newest, oldest] = within(list).getAllByRole("listitem");
  expect(newest).toHaveTextContent("8 Jan 2027, 14:30");
  expect(within(newest as HTMLElement).getByText(/Docs received/)).toHaveClass(
    "whitespace-pre-wrap",
  );
  expect(oldest).toHaveTextContent("Called client, waiting on payslips.");
  expect(screen.getByRole("heading", { name: "Notes · 2" })).toBeInTheDocument();
});

test("a note is added, and the box clears", async () => {
  const c = detail();
  const { calls } = renderApp(
    `/cases/${c.id}`,
    api(c, { [`POST /api/cases/${c.id}/notes`]: { status: 201, body: {} } }),
  );
  const user = userEvent.setup();
  const box = await screen.findByLabelText("New note");

  await user.type(box, "Called client.");
  await user.click(screen.getByRole("button", { name: "Add note" }));

  expect(calls.find((call) => call.method === "POST")?.body).toEqual({ body: "Called client." });
  expect(box).toHaveValue("");
});

test("an empty note can't be added", async () => {
  const c = detail();
  renderApp(`/cases/${c.id}`, api(c));
  const user = userEvent.setup();

  await user.type(await screen.findByLabelText("New note"), "   ");

  expect(screen.getByRole("button", { name: "Add note" })).toBeDisabled();
});

test("notes can be added to a not-proceeding case", async () => {
  const c = detail({
    not_proceeding_reason: "withdrawn",
    not_proceeding_at: "2026-12-20T10:00:00Z",
  });
  renderApp(`/cases/${c.id}`, api(c));

  expect(await screen.findByLabelText("New note")).toBeEnabled();
});

test("notes can't be edited or deleted", async () => {
  const c = detail({ notes: [{ id: "n1", body: "A note.", created_at: "2027-01-03T09:00:00Z" }] });
  renderApp(`/cases/${c.id}`, api(c));

  const list = await screen.findByRole("list", { name: "Notes, newest first" });
  expect(within(list).queryAllByRole("button")).toEqual([]);
});

test("a note is shown as text, never as HTML", async () => {
  const c = detail({
    notes: [
      { id: "n1", body: '<img src=x onerror="alert(1)">', created_at: "2027-01-03T09:00:00Z" },
    ],
  });
  renderApp(`/cases/${c.id}`, api(c));

  const list = await screen.findByRole("list", { name: "Notes, newest first" });
  expect(list).toHaveTextContent('<img src=x onerror="alert(1)">');
  expect(list.querySelector("img")).toBeNull();
});

test("the characters left show near the limit", async () => {
  const c = detail();
  renderApp(`/cases/${c.id}`, api(c));
  const box = await screen.findByLabelText("New note");

  await userEvent.setup().click(box);
  await userEvent.setup().paste("x".repeat(4900));

  expect(screen.getByText("100 characters left")).toBeInTheDocument();
});
