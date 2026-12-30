import { render, screen } from "@testing-library/react";

import { StageBar } from "./stage-bar";

function reachedSegments(): boolean[] {
  return Array.from(screen.getByTestId("stage-segments").children).map(
    (segment) => segment.getAttribute("data-reached") === "true",
  );
}

test("shows the stage name", () => {
  render(<StageBar stage="docs_outstanding" />);

  expect(screen.getByText("Docs outstanding")).toBeInTheDocument();
});

test("fills one segment per stage reached", () => {
  render(<StageBar stage="docs_outstanding" />);

  expect(reachedSegments()).toEqual([true, true, true, false, false, false, false, false]);
});

test("a complete case fills every segment", () => {
  render(<StageBar stage="complete" />);

  expect(reachedSegments().every(Boolean)).toBe(true);
});
