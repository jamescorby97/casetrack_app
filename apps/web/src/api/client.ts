/**
 * The typed API client. Every path, request body and response shape comes
 * from src/api/schema.d.ts, which `pnpm generate:api` writes from the
 * backend's OpenAPI schema (never edit that file by hand). Call an endpoint
 * that doesn't exist, or send the wrong fields, and TypeScript refuses.
 *
 *   const { data } = $api.useQuery("get", "/api/cases/needs-action");
 */
import createFetchClient from "openapi-fetch";
import createClient from "openapi-react-query";

import type { paths } from "./schema";

// Same-site requests (see vite.config.ts), so the browser sends the session
// cookie by itself; nothing about the session is handled in JavaScript.
export const fetchClient = createFetchClient<paths>({
  baseUrl: window.location.origin,
  credentials: "same-origin",
  // Look fetch up on each request (rather than once, when this file loads),
  // so tests can stand in for the network.
  fetch: (request) => globalThis.fetch(request),
});

/** TanStack Query hooks for every endpoint: $api.useQuery, $api.useMutation. */
export const $api = createClient(fetchClient);
