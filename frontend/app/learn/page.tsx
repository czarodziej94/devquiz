import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { fetchCatalog } from "@/lib/catalog";
import { StartGameButton } from "./StartGameButton";
import styles from "./learn.module.css";

export const metadata = { title: "Tryb nauki | DevQuiz" };

export default function LearnPage() {
  return (
    <main>
      <h1>Tryb nauki</h1>
      <p>Wybierz kategorię. Dostaniesz 10 pytań, a po każdym poprawną odpowiedź i wyjaśnienie.</p>
      <Suspense fallback={<p>Ładowanie kategorii…</p>}>
        <Catalog />
      </Suspense>
      <p>
        <Link href="/">Wróć na stronę główną</Link>
      </p>
    </main>
  );
}

// Server Component: reads public data straight from the API, no client JavaScript needed.
async function Catalog() {
  // Always fresh: a question approved in the admin panel must show up immediately.
  await connection();
  const sections = await fetchCatalog();
  if (!sections) return <p>Nie udało się pobrać kategorii.</p>;

  return (
    <>
      {sections.map(({ track, categories }) => (
        <section key={track.slug}>
          <h2>{track.name}</h2>
          {categories.length === 0 ? (
            <p>Brak kategorii.</p>
          ) : (
            <ul className={styles.list}>
              {categories.map((category) => (
                <li key={category.slug} className={styles.card}>
                  <h3>{category.name}</h3>
                  <p>Pytań: {category.question_count}</p>
                  {!category.playable && <p>Wkrótce: za mało pytań w tej kategorii.</p>}
                  <StartGameButton
                    trackSlug={track.slug}
                    categorySlug={category.slug}
                    disabled={!category.playable}
                  />
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </>
  );
}
