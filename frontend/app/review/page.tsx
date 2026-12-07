import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { sessionHeaders, requireUser } from "@/lib/auth";
import { serverApi } from "@/lib/api/server";
import { pluralForm } from "@/lib/plural";
import { StartReviewButton } from "./StartReviewButton";
import styles from "./review.module.css";

export const metadata = { title: "Powtórki | DevQuiz" };

const when = new Intl.DateTimeFormat("pl-PL", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Warsaw",
});

export default function ReviewPage() {
  return (
    <main>
      <h1>Powtórki</h1>
      <p>
        Pytania, na które odpowiedziałeś błędnie, wracają po 1, 3, 7, 14 i 30 dniach, jeśli kolejny
        raz odpowiesz dobrze. Powtórki nie dają punktów.
      </p>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <Reviews />
      </Suspense>
      <p>
        <Link href="/learn">Tryb nauki</Link> · <Link href="/">Wróć na stronę główną</Link>
      </p>
    </main>
  );
}

async function Reviews() {
  // Convenience guard; the API answers 401 to anyone who skips it.
  await requireUser();
  await connection();
  const headers = await sessionHeaders();
  const { data } = await serverApi()
    .GET("/api/me/reviews", { headers: headers ?? undefined })
    .catch(() => ({ data: undefined }));
  if (!data) return <p>Nie udało się pobrać powtórek.</p>;

  return (
    <>
      <div className={styles.summary}>
        <span className={styles.count}>{data.due_count}</span>
        <span>
          {data.due_count === 0
            ? "pytań do powtórki teraz"
            : `${pluralForm(data.due_count, "pytanie czeka", "pytania czekają", "pytań czeka")} na powtórkę`}
          {data.scheduled_count > 0 && `. Zaplanowane na później: ${data.scheduled_count}`}
        </span>
        {data.due_count === 0 && data.next_due_at && (
          <span>Najbliższa powtórka: {when.format(new Date(data.next_due_at))}.</span>
        )}
      </div>
      {data.categories.length > 0 && (
        <ul className={styles.list}>
          {data.categories.map((c) => (
            <li key={c.category_slug}>
              {c.category_name}: {c.due_count}
            </li>
          ))}
        </ul>
      )}
      <StartReviewButton disabled={data.due_count === 0} />
    </>
  );
}
