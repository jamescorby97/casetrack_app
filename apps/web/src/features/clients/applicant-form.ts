/** An applicant form's typed values, and turning them into what the API takes. */

export type ApplicantValues = {
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
};

export const EMPTY_APPLICANT: ApplicantValues = {
  first_name: "",
  last_name: "",
  email: "",
  phone: "",
};

/** For the API: blank email/phone are sent as "none". */
export function applicantBody(values: ApplicantValues) {
  return {
    first_name: values.first_name,
    last_name: values.last_name,
    email: values.email.trim() || null,
    phone: values.phone.trim() || null,
  };
}
