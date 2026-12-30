import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

// AG Grid reports misconfiguration (e.g. a feature whose module isn't
// registered) with console.error and carries on without the feature. Make
// any such report fail the test, so it can't slip by.
let gridErrors: string[] = [];
beforeEach(() => {
  gridErrors = [];
  const original = console.error.bind(console);
  vi.spyOn(console, "error").mockImplementation((...args: unknown[]) => {
    const text = args.map(String).join(" ");
    if (text.includes("AG Grid")) gridErrors.push(text);
    original(...args);
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  if (gridErrors.length > 0) {
    throw new Error(`AG Grid reported a problem:\n${gridErrors.join("\n")}`);
  }
});
