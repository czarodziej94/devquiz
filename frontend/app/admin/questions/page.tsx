import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { QuestionStatusControl } from "@/components/admin/QuestionStatusControl";
import {
  PAGE_SIZE,
  STATUSES,
  STATUS_LABELS,
  parseQuestionFilters,
  questionsHref,
} from "@/lib/adminFilters";
import { serverApi } from "@/lib/api/server";
import { requireAdmin, sessionHeaders } from "@/lib/auth";
import styles from "../admin.module.css";

export const metadata = { title: "Pytania | Panel admina | DevQuiz" };

export default function AdminQuestionsPage({ searchParams }: PageProps<"/admin/questions">) {
  return (
    <main>
      <h1>Pytania</h1>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <QuestionList searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

// Server Component: the filters are plain URL parameters read here and sent to the API, so the
// list needs no client-side state and every view is a shareable link.
async function QuestionList({
  searchParams,
}: {
  searchParams: PageProps<"/admin/questions">["searchParams"];
}) {
  await requireAdmin();
  await connection();
  const filters = parseQuestionFilters(await searchParams);
  const headers = (await sessionHeaders()) ?? undefined;
  const api = serverApi();
  const [list, categories] = await Promise.all([
    api
      .GET("/api/admin/questions", {
        params: {
          query: {
            status: filters.status,
            category_id: filters.category,
            difficulty: filters.difficulty,
            q: filters.q,
            has_open_reports: filters.withReports ? true : undefined,
            limit: PAGE_SIZE,
            offset: filters.offset,
          },
        },
        headers,
      })
      .catch(() => null),
    api.GET("/api/admin/categories", { headers }).catch(() => null),
  ]);
  if (!list?.data) return <p>Nie udało się pobrać pytań.</p>;

  return (
    <>
      {/* A plain GET form: submitting it just navigates to /admin/questions?status=…&q=… */}
      <form method="get" action="/admin/questions" className={styles.filters}>
        <label>
          Status
          <select name="status" defaultValue={filters.status ?? ""}>
            <option value="">wszystkie</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABELS[s]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Kategoria
          <select name="category" defaultValue={filters.category ?? ""}>
            <option value="">wszystkie</option>
            {categories?.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Trudność
          <select name="difficulty" defaultValue={filters.difficulty ?? ""}>
            <option value="">dowolna</option>
            {[1, 2, 3, 4, 5].map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>
        <label>
          Szukaj
          <input name="q" defaultValue={filters.q ?? ""} maxLength={100} placeholder="id lub treść" />
        </label>
        <label className={styles.check}>
          <input type="checkbox" name="reports" value="1" defaultChecked={filters.withReports} />
          tylko ze zgłoszeniami
        </label>
        <button type="submit" className={styles.primary}>
          Filtruj
        </button>
        <Link href="/admin/questions">Wyczyść</Link>
      </form>

      {list.data.items.length === 0 ? (
        <p>Brak pytań dla tych filtrów.</p>
      ) : (
        <table className={styles.table}>
          <caption className="sr-only">Pytania</caption>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Kategoria</th>
              <th scope="col" className={styles.num}>
                Tr.
              </th>
              <th scope="col">Treść</th>
              <th scope="col" className={styles.num}>
                Zgł.
              </th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {list.data.items.map((item) => (
              <tr key={item.id}>
                <td>
                  <Link href={`/admin/questions/${item.id}`}>{item.external_id}</Link>
                </td>
                <td>{item.category.name}</td>
                <td className={styles.num}>{item.difficulty}</td>
                <td className={styles.preview}>{item.body_preview ?? "(brak tłumaczenia)"}</td>
                <td className={styles.num}>{item.open_reports || ""}</td>
                <td>
                  <QuestionStatusControl questionId={item.id} status={item.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <nav className={styles.paging} aria-label="Strony listy">
        {filters.offset > 0 && (
          <Link href={questionsHref({ ...filters, offset: Math.max(0, filters.offset - PAGE_SIZE) })}>
            Poprzednia strona
          </Link>
        )}
        {list.data.has_more && (
          <Link href={questionsHref({ ...filters, offset: filters.offset + PAGE_SIZE })}>
            Następna strona
          </Link>
        )}
      </nav>
    </>
  );
}
