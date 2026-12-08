import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { DailyQuestion } from "@/components/DailyQuestion";
import { serverApi } from "@/lib/api/server";

export default function Home() {
  return (
    <main>
      <h1>DevQuiz</h1>
      <p>Quiz z wiedzy fullstack: Python, bazy danych, frontend, DevOps. Sprawdź się i naucz się czegoś nowego.</p>

      <h2>Pytanie dnia</h2>
      <Suspense fallback={<p>Ładowanie pytania dnia…</p>}>
        <Daily />
      </Suspense>

      <p className="link-row">
        <Link href="/learn">Tryb nauki</Link> · <Link href="/review">Powtórki</Link> ·{" "}
        <Link href="/ladder">Tryb rankingowy</Link> · <Link href="/ranking">Ranking</Link>
      </p>
    </main>
  );
}

// Server Component: fetches the question on the server, so the page needs no loading spinner
// and no extra round trip from the browser. `connection()` makes it per-request (the question
// changes at midnight), while the rest of the page is a static shell.
async function Daily() {
  await connection();
  const { data } = await serverApi()
    .GET("/api/daily-question")
    .catch(() => ({ data: undefined }));
  if (!data) return <p>Pytanie dnia jest chwilowo niedostępne. Wpadnij za chwilę.</p>;
  return <DailyQuestion question={data} />;
}
