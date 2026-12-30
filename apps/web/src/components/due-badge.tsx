/**
 * "Due today" (green) or "7 days overdue" (amber). Amber is reserved for
 * overdue cases, so it always means "act on this".
 */
import { describeOverdue } from "@/lib/format";
import { cn } from "@/lib/utils";

export function DueBadge({ daysOverdue }: { daysOverdue: number }) {
  const overdue = daysOverdue > 0;
  return (
    <span
      className={cn(
        "inline-flex rounded-sm px-1.5 py-0.5 text-xs font-medium tabular-nums",
        overdue ? "bg-attention-container text-attention" : "bg-due-container text-due",
      )}
    >
      {describeOverdue(daysOverdue)}
    </span>
  );
}
