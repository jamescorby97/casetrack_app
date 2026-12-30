import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { caseRow } from "@/test/cases";
import { client } from "@/test/clients";
import { renderApp, SAM } from "@/test/render-app";

const HOUSEHOLD = client({
  client_reference: "CLA000412",
  first_applicant: {
    first_name: "Hannah",
    last_name: "Whitlock",
    email: "hannah@example.com",
    phone: "07700 900123",
  },
  second_applicant: { first_name: "Tom", last_name: "Whitlock", email: null, phone: null },
});
const URL = `/api/clients/${HOUSEHOLD.id}`;

function api(cases: unknown[] = []) {
  return {
    "GET /api/auth/me": { body: SAM },
    [`GET ${URL}`]: { body: HOUSEHOLD },
    [`GET ${URL}/cases`]: { body: { cases } },
  };
}

test("shows the household, both applicants and their cases", async () => {
  const theCase = caseRow({
    mortgage_type: "remortgage",
    stage: "offered",
    lender: "Northgate BS",
  });
  renderApp(`/clients/${HOUSEHOLD.id}`, api([theCase]));

  expect(
    await screen.findByRole("heading", { name: "Hannah Whitlock & Tom Whitlock CLA000412" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "hannah@example.com" })).toHaveAttribute(
    "href",
    "mailto:hannah@example.com",
  );
  expect(screen.getByText("No phone")).toBeInTheDocument(); // Tom's
  const table = await screen.findByRole("table", { name: /cases/i });
  expect(within(table).getByRole("link", { name: "Remortgage" })).toHaveAttribute(
    "href",
    `/cases/${theCase.id}`,
  );
  expect(table).toHaveTextContent("Offered");
  expect(table).toHaveTextContent("Northgate BS");
});

test("details are edited in place", async () => {
  const { calls } = renderApp(`/clients/${HOUSEHOLD.id}`, {
    ...api(),
    [`PATCH ${URL}`]: { body: HOUSEHOLD },
  });
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Edit details" }));
  const first = screen.getByRole("group", { name: "First applicant" });
  await user.clear(within(first).getByLabelText("Phone"));
  await user.type(within(first).getByLabelText("Phone"), "07700 900999");
  await user.click(screen.getByRole("button", { name: "Remove second applicant" }));
  await user.click(screen.getByRole("button", { name: "Save changes" }));

  expect(await screen.findByRole("button", { name: "Edit details" })).toBeInTheDocument();
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
    client_reference: "CLA000412",
    first_applicant: {
      first_name: "Hannah",
      last_name: "Whitlock",
      email: "hannah@example.com",
      phone: "07700 900999",
    },
    second_applicant: null,
  });
});

test("cancel leaves the details untouched", async () => {
  const { calls } = renderApp(`/clients/${HOUSEHOLD.id}`, api());
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Edit details" }));
  await user.click(screen.getByRole("button", { name: "Cancel" }));

  expect(screen.getByRole("button", { name: "Edit details" })).toBeInTheDocument();
  expect(calls.some((c) => c.method === "PATCH")).toBe(false);
});

test("a later case is added from the client page", async () => {
  const { calls } = renderApp(`/clients/${HOUSEHOLD.id}`, {
    ...api(),
    [`POST ${URL}/cases`]: { status: 201, body: { id: "x" } },
  });
  const user = userEvent.setup();
  expect(await screen.findByText("No cases yet.")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Add case" }));
  const form = screen.getByRole("form", { name: "Add case" });
  await user.selectOptions(within(form).getByLabelText("Mortgage type"), "remortgage");
  await user.type(within(form).getByLabelText("Next contact"), "2027-02-01");
  await user.click(within(form).getByRole("button", { name: "Add case" }));

  await screen.findByRole("button", { name: "Add case" }); // form closed
  expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
    mortgage_type: "remortgage",
    next_contact_date: "2027-02-01",
  });
});

test("an unknown client says so", async () => {
  renderApp("/clients/nope", {
    "GET /api/auth/me": { body: SAM },
    "GET /api/clients/nope": { status: 404, body: { detail: "Client not found." } },
    "GET /api/clients/nope/cases": { status: 404, body: { detail: "Client not found." } },
  });

  expect(await screen.findByRole("heading", { name: "Client not found" })).toBeInTheDocument();
});
