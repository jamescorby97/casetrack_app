import { ApiError, errorMessage } from "./errors";

test("our endpoints' message", () => {
  expect(errorMessage({ detail: "Email or password is incorrect." })).toBe(
    "Email or password is incorrect.",
  );
});

test("FastAPI validation errors use the first message", () => {
  expect(
    errorMessage({ detail: [{ msg: "value is not a valid email address", loc: ["body"] }] }),
  ).toBe("value is not a valid email address");
  expect(errorMessage({ detail: [{ msg: "Value error, Send one, not both." }] })).toBe(
    "Send one, not both.",
  );
});

test("no error, or an unexpected one", () => {
  expect(errorMessage(null)).toBeNull();
  expect(errorMessage(undefined)).toBeNull();
  expect(errorMessage("boom")).toBe("Something went wrong. Please try again.");
  expect(errorMessage({ detail: 42 })).toBe("Something went wrong. Please try again.");
});

test("ApiError keeps the status and the message", () => {
  const error = new ApiError(401, { detail: "Too many incorrect codes. Please log in again." });

  expect(error.status).toBe(401);
  expect(errorMessage(error)).toBe("Too many incorrect codes. Please log in again.");
});
