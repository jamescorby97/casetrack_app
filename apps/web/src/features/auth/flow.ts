/** Small helpers shared by the login screens. */

export const SESSION_ENDED_MESSAGE = "Your session has ended. Log in again.";

/** Where to go after a correct password: 2FA setup the first time, else a code. */
export function nextStepPath(twoFactor: "setup_required" | "code_required"): string {
  return twoFactor === "setup_required" ? "/setup-2fa" : "/login/code";
}

/** "JBSWY3DPEHPK3PXP" → "JBSW Y3DP EHPK 3PXP", easier to type into an app. */
export function groupInFours(secret: string): string {
  return secret.replace(/(.{4})(?=.)/g, "$1 ");
}
