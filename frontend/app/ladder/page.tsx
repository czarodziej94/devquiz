import Link from "next/link";
import { connection } from "next/server";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { requireUser } from "@/lib/auth";
import { fetchCatalog } from "@/lib/catalog";
import { lockMessage } from "@/lib/locks";
import { StartLadderButton } from "./StartLadderButton";
import styles from "./ladder.module.css";

export const metadata = { title: "Tryb rankingowy | DevQuiz" };

// Mirrors the server rule (a ladder needs 12 approved questions); the API still has the last word.
const MIN_QUESTIONS = 12;

export default function LadderPage() {
  return (
    <main>
      <h1>Tryb rankingowy</h1>
      <ul className={styles.rules}>
        <li>12 pytań o rosnącej trudności, za pytanie n dostajesz 100 × n punktów (razem 7800).</li>
        <li>Na każde pytanie masz od 30 do 60 sekund. Spóźniona odpowiedź liczy się jako błędna.</li>
        <li>Błąd kończy grę. Punkty zapisują się po 4. i 8. pytaniu, więc po błędzie je zachowasz.</li>
        <li>Masz dwa koła ratunkowe (50/50 i zamiana pytania) i możesz zrezygnować z wynikiem.</li>
      </ul>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <LadderCatalog />
      </Suspense>
      <p>
        <Link href="/ranking">Zobacz ranking</Link> · <Link href="/">Wróć na stronę główną</Link>
      </p>
    </main>
  );
}

async function LadderCatalog() {
  // A guard only for convenience; the API answers 401/403 to anyone who skips it.
  const user = await requireUser();
  if (!user.display_name) redirect("/welcome");

  await connection();
  const sections = await fetchCatalog();
  if (!sections) return <p>Nie udało się pobrać kategorii.</p>;
  const anyTrack = sections[0]?.track.slug;

  return (
    <>
      {anyTrack && (
        <section>
          <h2>Mieszane</h2>
          <p>Pytania ze wszystkich kategorii.</p>
          <StartLadderButton
            trackSlug={anyTrack}
            categorySlug={null}
            disabled={false}
            label="Zacznij mieszaną drabinkę"
          />
        </section>
      )}
      {sections.map(({ track, categories }) => (
        <section key={track.slug}>
          <h2>{track.name}</h2>
          <ul className={styles.list}>
            {categories.map((category) => (
              <li key={category.slug} className={styles.card}>
                <h3>{category.name}</h3>
                <p>Pytań: {category.question_count}</p>
                {category.locked && <p>{lockMessage(category, user.permanent_points)}</p>}
                <StartLadderButton
                  trackSlug={track.slug}
                  categorySlug={category.slug}
                  disabled={category.locked || category.question_count < MIN_QUESTIONS}
                  label="Zacznij drabinkę"
                />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
