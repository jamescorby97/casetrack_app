import { parsePounds, penceToInput } from "./money";

test.each([
  ["250000", 25_000_000],
  ["250,000", 25_000_000],
  ["£250,000", 25_000_000],
  [" 1,062.50 ", 106_250],
  ["1062.5", 106_250],
  ["0.10", 10],
  ["0.29", 29], // 0.29 * 100 is 28.999… in floating point
  ["10000000000", 1_000_000_000_000],
])("parsePounds(%j) is %i pence", (text, pence) => {
  expect(parsePounds(text, "Loan")).toEqual({ ok: true, pence });
});

test("empty means no amount", () => {
  expect(parsePounds("", "Loan")).toEqual({ ok: true, pence: null });
  expect(parsePounds("  ", "Loan")).toEqual({ ok: true, pence: null });
});

test.each(["abc", "-5", "1.234", "1.2.3", "12k"])("parsePounds(%j) is refused", (text) => {
  const result = parsePounds(text, "Loan");
  expect(result.ok).toBe(false);
  expect(!result.ok && result.message).toMatch(/^Loan: enter an amount in pounds/);
});

test("too large", () => {
  expect(parsePounds("10000000000.01", "Loan")).toEqual({
    ok: false,
    message: "Loan is too large.",
  });
});

test.each([
  [null, ""],
  [25_000_000, "250000"],
  [106_250, "1062.50"],
  [5, "0.05"],
])("penceToInput(%j) is %j", (pence, text) => {
  expect(penceToInput(pence)).toBe(text);
});

test("round trip", () => {
  for (const pence of [0, 1, 99, 100, 106_250, 25_000_000]) {
    expect(parsePounds(penceToInput(pence), "x")).toEqual({ ok: true, pence });
  }
});
