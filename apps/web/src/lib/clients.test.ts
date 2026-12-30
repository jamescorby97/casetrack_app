import { householdName } from "./clients";

const pat = { first_name: "Pat", last_name: "Evans", email: null, phone: null };
const sam = { first_name: "Sam", last_name: "Evans", email: null, phone: null };
const base = { id: "x", client_reference: null, created_at: "", updated_at: "" };

test("household names", () => {
  expect(householdName({ ...base, first_applicant: pat, second_applicant: null })).toBe(
    "Pat Evans",
  );
  expect(householdName({ ...base, first_applicant: pat, second_applicant: sam })).toBe(
    "Pat Evans & Sam Evans",
  );
});
