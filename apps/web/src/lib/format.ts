/**
 * How numbers and dates look (CLAUDE.md, Design). Money arrives from the API
 * as whole pence; dates as "YYYY-MM-DD" (UK calendar dates, no time zone).
 */

const pounds = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "GBP",
  minimumFractionDigits: 0,
});
const poundsAndPence = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "GBP",
  minimumFractionDigits: 2,
});

/** 28500000 → "£285,000"; 106250 → "£1,062.50" (pence only when there are some). */
export function formatPence(pence: number): string {
  const format = pence % 100 === 0 ? pounds : poundsAndPence;
  return format.format(pence / 100);
}

// A calendar date is formatted at midday UTC, so no time zone can move it to
// the day before or after.
function calendarDate(isoDate: string): Date {
  return new Date(`${isoDate}T12:00:00Z`);
}

const short = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const long = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

/** "2026-12-28" → "28 Dec" (in lists). */
export function formatShortDate(isoDate: string): string {
  return short.format(calendarDate(isoDate));
}

/** "2027-01-14" → "14 Jan 2027". */
export function formatDate(isoDate: string): string {
  return long.format(calendarDate(isoDate));
}

const ukDate = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Europe/London",
});
const ukLongDate = new Intl.DateTimeFormat("en-GB", {
  weekday: "long",
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Europe/London",
});

/** A moment (e.g. created_at, stored in UTC) as its UK date: "12 Dec 2026". */
export function formatUkDate(isoDateTime: string): string {
  return ukDate.format(new Date(isoDateTime));
}

const ukDateTime = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/London",
});

/** A moment as UK date and time: "4 Jan 2027, 09:15". */
export function formatUkDateTime(isoDateTime: string): string {
  return ukDateTime.format(new Date(isoDateTime));
}

/** Today in the UK, for page headers: "Monday 4 Jan 2027". */
export function formatUkToday(now: Date): string {
  return ukLongDate.format(now).replace(",", "");
}

const isoUkDate = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London" });

/** Today's UK calendar date as the API writes dates: "2027-01-04". */
export function ukToday(now: Date): string {
  return isoUkDate.format(now);
}

/** Whole days from `dueDate` to `today` (both "YYYY-MM-DD"): 7 is a week late, -3 is in 3 days. */
export function daysOverdue(dueDate: string, today: string): number {
  const day = 24 * 60 * 60 * 1000;
  return Math.round((Date.parse(today) - Date.parse(dueDate)) / day);
}

/** 0 → "Due today"; 1 → "1 day overdue"; 7 → "7 days overdue". */
export function describeOverdue(daysOverdue: number): string {
  if (daysOverdue <= 0) return "Due today";
  return `${String(daysOverdue)} ${daysOverdue === 1 ? "day" : "days"} overdue`;
}
