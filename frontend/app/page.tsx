import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { fetchHealth } from "@/lib/health";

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
      <p>
        <Link href="/learn">Zacznij tryb nauki</Link> · <Link href="/review">Powtórki</Link>
      </p>
      <p>
        <Link href="/ladder">Zagraj o punkty (tryb rankingowy)</Link> · <Link href="/ranking">Ranking</Link>
      </p>
      <Suspense fallback={<p>Sprawdzanie API…</p>}>
        <HealthStatus />
      </Suspense>
    </main>
  );
}
