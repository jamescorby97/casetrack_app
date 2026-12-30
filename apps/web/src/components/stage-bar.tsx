/**
 * Casetrack's signature element: an 8-segment bar showing how far a case has
 * got, with the stage's name beside it. Used in list rows.
 */
import type { Stage } from "@/api/types";
import { STAGES, stageLabel, stageNumber } from "@/lib/stages";
import { cn } from "@/lib/utils";

export function StageBar({ stage, className }: { stage: Stage; className?: string }) {
  const reached = stageNumber(stage);
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      {/* The text says the same, so screen readers skip the bar itself. */}
      <span aria-hidden="true" data-testid="stage-segments" className="flex gap-0.5">
        {STAGES.map((s, i) => (
          <span
            key={s.value}
            data-reached={i < reached}
            className={cn("h-1.5 w-1.5 rounded-[1px]", i < reached ? "bg-stage" : "bg-stage-track")}
          />
        ))}
      </span>
      <span>{stageLabel(stage)}</span>
    </span>
  );
}
