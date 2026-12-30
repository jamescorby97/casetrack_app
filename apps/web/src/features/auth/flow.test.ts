import { groupInFours, nextStepPath } from "./flow";

test("after the password: set up 2FA the first time, otherwise enter a code", () => {
  expect(nextStepPath("setup_required")).toBe("/setup-2fa");
  expect(nextStepPath("code_required")).toBe("/login/code");
});

test("the secret is grouped in fours for typing", () => {
  expect(groupInFours("JBSWY3DPEHPK3PXP")).toBe("JBSW Y3DP EHPK 3PXP");
  expect(groupInFours("ABCDE")).toBe("ABCD E");
});
