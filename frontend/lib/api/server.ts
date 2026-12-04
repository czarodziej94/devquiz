import createClient from "openapi-fetch";
import type { paths } from "./schema";

// Server-only client for Server Components. Runtime variable (no NEXT_PUBLIC_ prefix),
// so it is read per request and never reaches the browser bundle.
export function serverApi() {
  return createClient<paths>({
    baseUrl: process.env.API_INTERNAL_URL ?? "http://localhost:8000",
    signal: AbortSignal.timeout(10_000),
  });
}
