import type { Stage } from "@/api/types";

import { nextStage, STAGES, stageLabel, stageNumber } from "./stages";

// Every value the API can send. If the backend adds a stage, `pnpm
// generate:api` changes the Stage type and this list stops compiling.
const ALL: Record<Stage, true> = {
  new_lead: true,
  meeting_completed: true,
  docs_outstanding: true,
  fact_find: true,
  recommendation: true,
  application: true,
  offered: true,
  complete: true,
};

test("every stage has a place and a label, in order", () => {
  expect(STAGES.map((s) => s.value)).toEqual(Object.keys(ALL));
});

test("stage numbers and labels", () => {
  expect(stageNumber("new_lead")).toBe(1);
  expect(stageNumber("application")).toBe(6);
  expect(stageNumber("complete")).toBe(8);
  expect(stageLabel("docs_outstanding")).toBe("Docs outstanding");
});

test("the next stage", () => {
  expect(nextStage("new_lead")).toBe("meeting_completed");
  expect(nextStage("offered")).toBe("complete");
  expect(nextStage("complete")).toBeNull();
});
