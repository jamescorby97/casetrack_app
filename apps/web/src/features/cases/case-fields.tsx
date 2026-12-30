/**
 * A case's details as a form: mortgage type (required), lender, money in
 * pounds and the next contact date. Used when adding a case (and, later,
 * editing one). See case-form.ts for turning the values into an API body.
 */
import { Field } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select";
import { MORTGAGE_TYPE_LABELS } from "@/lib/mortgage-types";

import type { CaseValues } from "./case-form";

export function CaseFields({
  values,
  onChange,
}: {
  values: CaseValues;
  onChange: (values: CaseValues) => void;
}) {
  function set(field: keyof CaseValues) {
    return (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
      onChange({ ...values, [field]: e.target.value });
    };
  }
  return (
    <div className="grid grid-cols-2 gap-3">
      <SelectField
        label="Mortgage type"
        required
        value={values.mortgage_type}
        onChange={set("mortgage_type")}
      >
        <option value="" disabled>
          Choose…
        </option>
        {Object.entries(MORTGAGE_TYPE_LABELS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </SelectField>
      <Field label="Lender" maxLength={100} value={values.lender} onChange={set("lender")} />
      <Field label="Loan (£)" inputMode="decimal" value={values.loan} onChange={set("loan")} />
      <Field
        label="Property value (£)"
        inputMode="decimal"
        value={values.property_value}
        onChange={set("property_value")}
      />
      <Field
        label="Expected proc fee (£)"
        inputMode="decimal"
        value={values.expected_fee}
        onChange={set("expected_fee")}
      />
      <Field
        label="Next contact"
        type="date"
        value={values.next_contact_date}
        onChange={set("next_contact_date")}
      />
    </div>
  );
}
