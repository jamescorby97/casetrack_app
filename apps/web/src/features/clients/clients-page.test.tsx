import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { client } from "@/test/clients";
import { renderApp, SAM } from "@/test/render-app";

const CLIENTS = [
  client({
    client_reference: "CLA000412",
    first_applicant: {
      first_name: "Hannah",
      last_name: "Whitlock",
      email: "hannah@example.com",
      phone: null,
    },
    second_applicant: {
      first_name: "Tom",
      last_name: "Whitlock",
      email: "tom@example.com",
      phone: null,
    },
  }),
  client({
    first_applicant: {
      first_name: "Leon",
      last_name: "Brennan",
      email: null,
      phone: "07700 900123",
    },
  }),
];

test("lists clients with their contact details, and search narrows them", async () => {
  renderApp("/clients", {
    "GET /api/auth/me": { body: SAM },
    "GET /api/clients": { body: { clients: CLIENTS } },
  });

  expect(
    await screen.findByRole("link", { name: "Hannah Whitlock & Tom Whitlock" }),
  ).toHaveAttribute("href", `/clients/${CLIENTS[0]?.id ?? ""}`);
  expect(screen.getByText("hannah@example.com, tom@example.com")).toBeInTheDocument();
  expect(screen.getByTestId("client-count")).toHaveTextContent("2 clients");

  await userEvent.setup().type(screen.getByRole("searchbox"), "07700");
  await waitFor(() => {
    expect(screen.getByTestId("client-count")).toHaveTextContent("1 of 2 clients");
  });
});

test("New lead is offered on the list screens", async () => {
  renderApp("/needs-action", { "GET /api/auth/me": { body: SAM } });

  expect(await screen.findByRole("link", { name: "New lead" })).toHaveAttribute(
    "href",
    "/leads/new",
  );
});
