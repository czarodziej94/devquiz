import type { components } from "@/lib/api/schema";

export type Health = components["schemas"]["HealthResponse"];

export async function fetchHealth(): Promise<Health | null> {
  // Read at request time (server-only variable, no NEXT_PUBLIC_ prefix).
  const baseUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
  try {
    const res = await fetch(`${baseUrl}/api/health`, {
      signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) {
      console.error(`Health check failed: HTTP ${res.status}`);
      return null;
    }
    return (await res.json()) as Health;
  } catch (error) {
    const reason = error instanceof Error ? error.message : String(error);
    console.error(`Health check request failed: ${reason}`);
    return null;
  }
}
