import type { Stage } from "@/api/types";

/** The eight stages, in order, with their labels. Fixed by the platform. */
export const STAGES = [
  { value: "new_lead", label: "New lead" },
  { value: "meeting_completed", label: "Meeting completed" },
  { value: "docs_outstanding", label: "Docs outstanding" },
  { value: "fact_find", label: "Fact find" },
  { value: "recommendation", label: "Recommendation" },
  { value: "application", label: "Application" },
  { value: "offered", label: "Offered" },
  { value: "complete", label: "Complete" },
] as const satisfies readonly { value: Stage; label: string }[];

/** 1 for new_lead … 8 for complete. */
export function stageNumber(stage: Stage): number {
  return STAGES.findIndex((s) => s.value === stage) + 1;
}

/** The stage after this one, or null once complete. */
export function nextStage(stage: Stage): Stage | null {
  return STAGES[stageNumber(stage)]?.value ?? null;
}

export function stageLabel(stage: Stage): string {
  return STAGES[stageNumber(stage) - 1]?.label ?? stage;
}
