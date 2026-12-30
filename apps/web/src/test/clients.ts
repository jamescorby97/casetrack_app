/** Fake clients for tests (made-up people, never real client data). */
import type { components } from "@/api/schema";

type Client = components["schemas"]["ClientResponse"];

let next = 1;

export function client(overrides: Partial<Client> = {}): Client {
  const id = String(next++).padStart(12, "0");
  return {
    id: `00000000-0000-0000-0002-${id}`,
    client_reference: null,
    first_applicant: { first_name: "Pat", last_name: "Example", email: null, phone: null },
    second_applicant: null,
    created_at: "2026-12-12T10:00:00Z",
    updated_at: "2026-12-12T10:00:00Z",
    ...overrides,
  };
}
