import { render, screen } from "@testing-library/react";

import { DueBadge } from "./due-badge";

test("overdue cases are amber", () => {
  render(<DueBadge daysOverdue={7} />);

  expect(screen.getByText("7 days overdue")).toHaveClass("text-attention");
});

test("due today is not amber", () => {
  render(<DueBadge daysOverdue={0} />);

  const badge = screen.getByText("Due today");
  expect(badge).toHaveClass("text-due");
  expect(badge).not.toHaveClass("text-attention");
});
