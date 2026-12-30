/** A case form's typed values, and turning them into what the API takes. */
import type { MortgageType } from "@/api/types";
import { parsePounds } from "@/lib/money";

export type CaseValues = {
  mortgage_type: MortgageType | "";
  lender: string;
  loan: string;
  property_value: string;
  expected_fee: string;
  next_contact_date: string;
};

export const EMPTY_CASE: CaseValues = {
  mortgage_type: "",
  lender: "",
  loan: "",
  property_value: "",
  expected_fee: "",
  next_contact_date: "",
};

export type CaseBody = {
  mortgage_type: MortgageType;
  lender: string | null;
  loan_amount_pence: number | null;
  property_value_pence: number | null;
  expected_proc_fee_pence: number | null;
  next_contact_date: string | null;
};

/** The API body, or the first problem to show. */
export function caseBody(
  values: CaseValues,
): { ok: true; body: CaseBody } | { ok: false; message: string } {
  if (values.mortgage_type === "") return { ok: false, message: "Choose the mortgage type." };
  const loan = parsePounds(values.loan, "Loan");
  if (!loan.ok) return loan;
  const property = parsePounds(values.property_value, "Property value");
  if (!property.ok) return property;
  const fee = parsePounds(values.expected_fee, "Expected proc fee");
  if (!fee.ok) return fee;
  return {
    ok: true,
    body: {
      mortgage_type: values.mortgage_type,
      lender: values.lender.trim() || null,
      loan_amount_pence: loan.pence,
      property_value_pence: property.pence,
      expected_proc_fee_pence: fee.pence,
      next_contact_date: values.next_contact_date || null,
    },
  };
}
