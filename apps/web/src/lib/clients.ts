import type { components } from "@/api/schema";

type Client = components["schemas"]["ClientResponse"];
type Applicant = components["schemas"]["ApplicantResponse"];

function fullName(applicant: Applicant): string {
  return `${applicant.first_name} ${applicant.last_name}`;
}

/** "Pat Evans", or "Pat Evans & Sam Evans" for two applicants (as the API names them). */
export function householdName(client: Client): string {
  return client.second_applicant
    ? `${fullName(client.first_applicant)} & ${fullName(client.second_applicant)}`
    : fullName(client.first_applicant);
}
