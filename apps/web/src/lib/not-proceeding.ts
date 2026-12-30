import type { components } from "@/api/schema";

type Reason = components["schemas"]["NotProceedingReason"];

export const NOT_PROCEEDING_LABELS: Record<Reason, string> = {
  withdrawn: "Withdrawn",
  declined: "Declined",
  went_elsewhere: "Went elsewhere",
  other: "Other",
};
