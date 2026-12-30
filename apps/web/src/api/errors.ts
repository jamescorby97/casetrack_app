/**
 * Turn an API error into a sentence for the screen. Our endpoints answer
 * {"detail": "message"}; FastAPI's own validation errors answer
 * {"detail": [{msg, ...}, ...]}.
 */
const FALLBACK = "Something went wrong. Please try again.";

/** An API refusal that keeps its HTTP status, for screens that act on it. */
export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, body: unknown) {
    super(errorMessage(body) ?? FALLBACK);
    this.name = "ApiError";
    this.status = status;
  }
}

export function errorMessage(error: unknown): string | null {
  if (error === null || error === undefined) return null;
  if (error instanceof ApiError) return error.message;
  if (typeof error !== "object" || !("detail" in error)) return FALLBACK;
  const detail = error.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const first: unknown = detail[0];
    if (first && typeof first === "object" && "msg" in first && typeof first.msg === "string") {
      // Pydantic prefixes custom messages with "Value error, ".
      return first.msg.replace(/^Value error, /, "");
    }
  }
  return FALLBACK;
}
