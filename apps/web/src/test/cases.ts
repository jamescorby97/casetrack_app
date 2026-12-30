/** Fake case rows for tests (made-up people, never real client data). */
import type { CaseRow, DueCase } from "@/api/types";

let next = 1;

export function caseRow(overrides: Partial<CaseRow> = {}): CaseRow {
  const id = String(next++).padStart(12, "0");
  return {
    id: `00000000-0000-0000-0000-${id}`,
    client_id: `00000000-0000-0000-0001-${id}`,
    client_name: "Pat Example",
    client_reference: null,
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

export function dueCase(daysOverdue: number, overrides: Partial<CaseRow> = {}): DueCase {
  return { ...caseRow(overrides), days_overdue: daysOverdue };
}
