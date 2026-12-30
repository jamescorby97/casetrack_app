import { describeOverdue, formatDate, formatPence, formatShortDate } from "./format";

test.each([
  [28_500_000, "£285,000"],
  [106_250, "£1,062.50"],
  [5, "£0.05"],
  [0, "£0"],
])("formatPence(%i) is %s", (pence, expected) => {
  expect(formatPence(pence)).toBe(expected);
});

test("dates", () => {
  expect(formatShortDate("2026-12-28")).toBe("28 Dec");
  expect(formatDate("2027-01-14")).toBe("14 Jan 2027");
});

test("a date is never shifted by the time zone", () => {
  // 1 June is in British Summer Time; the date must still read 1 Jun.
  expect(formatDate("2027-06-01")).toBe("1 Jun 2027");
  expect(formatDate("2027-01-01")).toBe("1 Jan 2027");
});

test.each([
  [0, "Due today"],
  [1, "1 day overdue"],
  [7, "7 days overdue"],
])("describeOverdue(%i) is %s", (days, expected) => {
  expect(describeOverdue(days)).toBe(expected);
});
