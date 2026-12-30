import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { client } from "@/test/clients";
import { renderApp, SAM, type Reply } from "@/test/render-app";

const CREATED = client({ id: "00000000-0000-0000-0002-000000000099" });

function api(caseReply: Reply = { status: 201, body: { id: "case-1" } }) {
  return {
    "GET /api/auth/me": { body: SAM },
    "POST /api/clients": { status: 201, body: CREATED },
    "POST /api/clients/00000000-0000-0000-0002-000000000099/cases": caseReply,
    "GET /api/clients/00000000-0000-0000-0002-000000000099": { body: CREATED },
    "GET /api/clients/00000000-0000-0000-0002-000000000099/cases": { body: { cases: [] } },
  };
}

async function fillIn(user: ReturnType<typeof userEvent.setup>) {
  const first = await screen.findByRole("group", { name: "First applicant" });
  await user.type(within(first).getByLabelText("First name"), "Priya");
  await user.type(within(first).getByLabelText("Last name"), "Example");
  await user.type(within(first).getByLabelText("Email"), "priya@example.com");
  await user.type(screen.getByLabelText("Client reference"), "cla000123");
  await user.selectOptions(screen.getByLabelText("Mortgage type"), "ftb");
  await user.type(screen.getByLabelText("Lender"), "Harbour Bank");
  await user.type(screen.getByLabelText("Loan (£)"), "212,500");
  await user.type(screen.getByLabelText("Expected proc fee (£)"), "1,062.50");
}

test("creates the client, then their first case, then shows the client", async () => {
  const { calls } = renderApp("/leads/new", api());
  const user = userEvent.setup();
  await fillIn(user);

  await user.click(screen.getByRole("button", { name: "Create lead" }));

  expect(await screen.findByRole("heading", { name: /Pat Example/ })).toBeInTheDocument();
  const posts = calls.filter((c) => c.method === "POST");
  expect(posts[0]?.body).toEqual({
    client_reference: "cla000123",
    first_applicant: {
      first_name: "Priya",
      last_name: "Example",
      email: "priya@example.com",
      phone: null,
    },
    second_applicant: null,
  });
  expect(posts[1]?.body).toEqual({
    mortgage_type: "ftb",
    lender: "Harbour Bank",
    loan_amount_pence: 21_250_000,
    property_value_pence: null,
    expected_proc_fee_pence: 106_250,
    next_contact_date: null,
  });
});

test("a second applicant can be added", async () => {
  const { calls } = renderApp("/leads/new", api());
  const user = userEvent.setup();
  await fillIn(user);

  await user.click(screen.getByRole("button", { name: "Add a second applicant" }));
  const second = screen.getByRole("group", { name: "Second applicant" });
  await user.type(within(second).getByLabelText("First name"), "Sam");
  await user.type(within(second).getByLabelText("Last name"), "Example");
  await user.click(screen.getByRole("button", { name: "Create lead" }));

  await screen.findByRole("heading", { name: /Pat Example/ });
  expect(calls.find((c) => c.path === "/api/clients")?.body).toMatchObject({
    second_applicant: { first_name: "Sam", last_name: "Example", email: null, phone: null },
  });
});

test("a money mistake is explained before anything is saved", async () => {
  const { calls } = renderApp("/leads/new", api());
  const user = userEvent.setup();
  await fillIn(user);
  await user.type(screen.getByLabelText("Property value (£)"), "lots");

  await user.click(screen.getByRole("button", { name: "Create lead" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(/Property value: enter an amount/);
  expect(calls.filter((c) => c.method === "POST")).toEqual([]);
});

test("a refused client shows the server's reason", async () => {
  renderApp("/leads/new", {
    ...api(),
    "POST /api/clients": {
      status: 409,
      body: { detail: "You already have a client with this client reference." },
    },
  });
  const user = userEvent.setup();
  await fillIn(user);

  await user.click(screen.getByRole("button", { name: "Create lead" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("You already have a client");
});

test("if only the case is refused, the client page explains and offers to add it", async () => {
  renderApp("/leads/new", api({ status: 422, body: { detail: "Something about the case." } }));
  const user = userEvent.setup();
  await fillIn(user);

  await user.click(screen.getByRole("button", { name: "Create lead" }));

  expect(await screen.findByRole("status")).toHaveTextContent(
    "The client was saved, but not the case: Something about the case.",
  );
});
