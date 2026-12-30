/** Fake cases for tests (made-up people, never real client data). */
import type { components } from "@/api/schema";
import type { CaseRow, DueCase } from "@/api/types";

type Case = components["schemas"]["CaseResponse"];

let next = 1;

/** A case as the API describes it on its own. */
export function theCase(overrides: Partial<Case> = {}): Case {
  const id = String(next++).padStart(12, "0");
  return {
    id: `00000000-0000-0000-0000-${id}`,
    client_id: `00000000-0000-0000-0001-${id}`,
    mortgage_type: "remortgage",
    stage: "new_lead",
    lender: null,
    loan_amount_pence: null,
    property_value_pence: null,
    expected_proc_fee_pence: null,
    actual_proc_fee_pence: null,
    next_contact_date: null,
    not_proceeding_reason: null,
    not_proceeding_at: null,
    created_at: "2026-12-12T10:00:00Z",
    updated_at: "2026-12-12T10:00:00Z",
    ...overrides,
  };
}

/** A case as the lists show it, with its client's name. */
export function caseRow(overrides: Partial<CaseRow> = {}): CaseRow {
  return { ...theCase(), client_name: "Pat Example", client_reference: null, ...overrides };
}

export function dueCase(daysOverdue: number, overrides: Partial<CaseRow> = {}): DueCase {
  return { ...caseRow(overrides), days_overdue: daysOverdue };
}
