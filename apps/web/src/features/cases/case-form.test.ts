import { caseBody, EMPTY_CASE } from "./case-form";

test("turns typed values into the API's shape, money in pence", () => {
  expect(
    caseBody({
      mortgage_type: "ftb",
      lender: "  Harbour Bank ",
      loan: "212,500",
      property_value: "£250,000",
      expected_fee: "1,062.50",
      next_contact_date: "2027-01-11",
    }),
  ).toEqual({
    ok: true,
    body: {
      mortgage_type: "ftb",
      lender: "Harbour Bank",
      loan_amount_pence: 21_250_000,
      property_value_pence: 25_000_000,
      expected_proc_fee_pence: 106_250,
      next_contact_date: "2027-01-11",
    },
  });
});

test("blanks are sent as none", () => {
  expect(caseBody({ ...EMPTY_CASE, mortgage_type: "remortgage" })).toEqual({
    ok: true,
    body: {
      mortgage_type: "remortgage",
      lender: null,
      loan_amount_pence: null,
      property_value_pence: null,
      expected_proc_fee_pence: null,
      next_contact_date: null,
    },
  });
});

test("the type is required and money must be an amount", () => {
  expect(caseBody(EMPTY_CASE)).toEqual({ ok: false, message: "Choose the mortgage type." });
  expect(caseBody({ ...EMPTY_CASE, mortgage_type: "ftb", property_value: "lots" })).toMatchObject({
    ok: false,
    message: expect.stringMatching(/^Property value: enter an amount/) as unknown,
  });
});
