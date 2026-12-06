import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { serverApi } from "@/lib/api/server";
import { getCurrentUser } from "@/lib/auth";
import { fetchCatalog } from "@/lib/catalog";
import styles from "./ranking.module.css";

export const metadata = { title: "Ranking | DevQuiz" };

const PAGE_SIZE = 50;

type Scope = "season" | "all_time";
type Filters = { scope: Scope; track?: string; category?: string; offset: number };

export default function RankingPage({ searchParams }: PageProps<"/ranking">) {
  return (
    <main>
      <h1>Ranking</h1>
      <Suspense fallback={<p>Ładowanie rankingu…</p>}>
        <Board searchParams={searchParams} />
      </Suspense>
      <p>
        <Link href="/ladder">Zagraj w trybie rankingowym</Link> · <Link href="/">Strona główna</Link>
      </p>
    </main>
  );
}

function parseFilters(sp: Record<string, string | string[] | undefined>): Filters {
  const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const track = one(sp.track);
  const category = one(sp.category);
  const offset = Number.parseInt(one(sp.offset) ?? "0", 10);
  return {
    scope: one(sp.scope) === "all_time" ? "all_time" : "season",
    // The API wants both or neither, so a half-specified filter is dropped.
    ...(track && category ? { track, category } : {}),
    offset: Number.isFinite(offset) && offset > 0 ? offset : 0,
  };
}

function href(filters: Filters): string {
  const q = new URLSearchParams({ scope: filters.scope });
  if (filters.track && filters.category) {
    q.set("track", filters.track);
    q.set("category", filters.category);
  }
  if (filters.offset > 0) q.set("offset", String(filters.offset));
  return `/ranking?${q}`;
}

// Server Component: the board is public data, so no client JavaScript is needed at all. The
// filters live in the URL (search params), which makes every view linkable and back-button safe.
async function Board({ searchParams }: { searchParams: PageProps<"/ranking">["searchParams"] }) {
  await connection(); // fresh on every request: a finished game must show up immediately
  const filters = parseFilters(await searchParams);
  const [board, catalog, me] = await Promise.all([
    serverApi()
      .GET("/api/leaderboard", {
        params: {
          query: {
            scope: filters.scope,
            track_slug: filters.track,
            category_slug: filters.category,
            limit: PAGE_SIZE,
            offset: filters.offset,
          },
        },
      })
      .catch(() => null),
    fetchCatalog(),
    getCurrentUser(),
  ]);
  if (!board?.data) return <p>Nie udało się pobrać rankingu.</p>;
  const page = board.data;
  const base = { ...filters, offset: 0 };

  return (
    <>
      <ul className={styles.tabs} aria-label="Zakres rankingu">
        <li>
          <Link
            href={href({ ...base, scope: "season" })}
            className={`${styles.tab} ${filters.scope === "season" ? styles.active : ""}`}
          >
            Sezon{page.season ? ` ${page.season}` : ""}
          </Link>
        </li>
        <li>
          <Link
            href={href({ ...base, scope: "all_time" })}
            className={`${styles.tab} ${filters.scope === "all_time" ? styles.active : ""}`}
          >
            Wszech czasów
          </Link>
        </li>
      </ul>

      <ul className={styles.tabs} aria-label="Kategoria">
        <li>
          <Link
            href={href({ scope: filters.scope, offset: 0 })}
            className={`${styles.tab} ${!filters.category ? styles.active : ""}`}
          >
            Wszystkie
          </Link>
        </li>
        {catalog?.flatMap(({ track, categories }) =>
          categories.map((category) => (
            <li key={`${track.slug}/${category.slug}`}>
              <Link
                href={href({
                  scope: filters.scope,
                  track: track.slug,
                  category: category.slug,
                  offset: 0,
                })}
                className={`${styles.tab} ${filters.category === category.slug && filters.track === track.slug ? styles.active : ""}`}
              >
                {category.name}
              </Link>
            </li>
          )),
        )}
      </ul>

      {page.entries.length === 0 ? (
        <p>Nikt jeszcze nie zagrał w tym zestawieniu. Możesz być pierwszy!</p>
      ) : (
        <table className={styles.table}>
          <caption className="sr-only">Najlepsze wyniki drabinki</caption>
          <thead>
            <tr>
              <th scope="col" className={styles.num}>
                #
              </th>
              <th scope="col">Gracz</th>
              <th scope="col" className={styles.num}>
                Wynik
              </th>
              <th scope="col">Data</th>
            </tr>
          </thead>
          <tbody>
            {page.entries.map((entry) => (
              <tr key={entry.rank} className={entry.display_name === me?.display_name ? styles.me : ""}>
                <td className={styles.num}>{entry.rank}</td>
                <td>{entry.display_name}</td>
                <td className={styles.num}>{entry.score}</td>
                <td>
                  {new Date(entry.finished_at).toLocaleDateString("pl-PL", {
                    timeZone: "Europe/Warsaw",
                  })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <nav className={styles.paging} aria-label="Strony rankingu">
        {filters.offset > 0 && (
          <Link href={href({ ...filters, offset: Math.max(0, filters.offset - PAGE_SIZE) })}>
            Poprzednia strona
          </Link>
        )}
        {page.has_more && (
          <Link href={href({ ...filters, offset: filters.offset + PAGE_SIZE })}>Następna strona</Link>
        )}
      </nav>
    </>
  );
}
