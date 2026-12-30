/**
 * Money typed in pounds ("250,000", "£1,062.50") to whole pence for the API,
 * and back. Done with whole numbers only, never floating point: 0.1 + 0.2 is
 * not exactly 0.3 in JavaScript, and pence must be exact.
 */

/** The API's limit: £10 billion, far above any real mortgage. */
const MAX_PENCE = 1_000_000_000_000;

export type ParsedMoney = { ok: true; pence: number | null } | { ok: false; message: string };

/** "" → no amount; "250,000" → 25000000; "1062.5" → 106250; "abc" → a message. */
export function parsePounds(text: string, label: string): ParsedMoney {
  const cleaned = text.replace(/[£,\s]/g, "");
  if (cleaned === "") return { ok: true, pence: null };
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(cleaned);
  if (!match) {
    return { ok: false, message: `${label}: enter an amount in pounds, like 250,000 or 1,062.50.` };
  }
  const [, pounds = "0", pence = ""] = match;
  const total = Number(pounds) * 100 + Number(pence.padEnd(2, "0"));
  if (total > MAX_PENCE) return { ok: false, message: `${label} is too large.` };
  return { ok: true, pence: total };
}

/** For editing: 25000000 → "250000"; 106250 → "1062.50"; none → "". */
export function penceToInput(pence: number | null): string {
  if (pence === null) return "";
  const pounds = Math.floor(pence / 100);
  const rest = pence % 100;
  return rest === 0 ? String(pounds) : `${String(pounds)}.${String(rest).padStart(2, "0")}`;
}
