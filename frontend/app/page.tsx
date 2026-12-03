import { connection } from "next/server";
import { Suspense } from "react";

// Local type mirroring backend HealthResponse; replaced by the generated OpenAPI type in stage 2.
type Health = {
  status: "ok";
  db: "ok" | "error";
};

async function fetchHealth(): Promise<Health | null> {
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

async function HealthStatus() {
  // Defer to request time so the fetch never runs (or logs) during prerendering.
  await connection();
  const health = await fetchHealth();
  if (health === null) {
    return <p>Nie udało się połączyć z API.</p>;
  }
  return (
    <p>
      Status: {health.status}, baza danych: {health.db}
    </p>
  );
}

export default function Home() {
  return (
    <main>
      <h1>DevQuiz</h1>
      <Suspense fallback={<p>Sprawdzanie API…</p>}>
        <HealthStatus />
      </Suspense>
    </main>
  );
}
