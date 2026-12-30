/** One applicant's details: names required, email and phone optional. */
import { Field } from "@/components/ui/field";

import type { ApplicantValues } from "./applicant-form";

export function ApplicantFields({
  legend,
  values,
  onChange,
}: {
  legend: string;
  values: ApplicantValues;
  onChange: (values: ApplicantValues) => void;
}) {
  function set(field: keyof ApplicantValues) {
    return (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange({ ...values, [field]: e.target.value });
    };
  }
  return (
    <fieldset className="grid grid-cols-2 gap-3">
      <legend className="col-span-2 mb-1 text-sm font-semibold">{legend}</legend>
      <Field
        label="First name"
        required
        maxLength={100}
        value={values.first_name}
        onChange={set("first_name")}
      />
      <Field
        label="Last name"
        required
        maxLength={100}
        value={values.last_name}
        onChange={set("last_name")}
      />
      <Field
        label="Email"
        type="email"
        maxLength={320}
        value={values.email}
        onChange={set("email")}
      />
      <Field label="Phone" type="tel" maxLength={32} value={values.phone} onChange={set("phone")} />
    </fieldset>
  );
}
