/**
 * A case's next contact, as lists show it: the date, with "2 days overdue" or
 * "Due today" once it's arrived; "Not set"; or, for a case that fell through,
 * "Not proceeding · reason" instead.
 */
import type { components } from "@/api/schema";
import { daysOverdue, formatShortDate } from "@/lib/format";
import { NOT_PROCEEDING_LABELS } from "@/lib/not-proceeding";

import { DueBadge } from "./due-badge";

type CaseLike = Pick<
  components["schemas"]["CaseResponse"],
  "next_contact_date" | "not_proceeding_reason" | "stage"
>;

export function NextContact({ theCase, today }: { theCase: CaseLike; today: string }) {
  if (theCase.not_proceeding_reason) {
    return (
      <span className="rounded-sm bg-muted px-1.5 py-0.5 text-xs font-medium text-muted-foreground">
        Not proceeding · {NOT_PROCEEDING_LABELS[theCase.not_proceeding_reason]}
      </span>
    );
  }
  if (theCase.next_contact_date === null) return <span className="text-placeholder">Not set</span>;
  const late = daysOverdue(theCase.next_contact_date, today);
  return (
    <span className="flex items-center gap-2">
      <span className="tabular-nums">{formatShortDate(theCase.next_contact_date)}</span>
      {late >= 0 && theCase.stage !== "complete" && <DueBadge daysOverdue={late} />}
    </span>
  );
}
