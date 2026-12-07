import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";
import { ReportRow } from "@/components/admin/ReportRow";
import {
  REPORT_PAGE_SIZE,
  REPORT_STATUSES,
  REPORT_STATUS_LABELS,
  parseReportFilters,
  reportsHref,
} from "@/lib/adminReports";
import { serverApi } from "@/lib/api/server";
import { requireAdmin, sessionHeaders } from "@/lib/auth";
import styles from "../admin.module.css";

export const metadata = { title: "Zgłoszenia | Panel admina | DevQuiz" };

export default function AdminReportsPage({ searchParams }: PageProps<"/admin/reports">) {
  return (
    <main>
      <h1>Zgłoszenia</h1>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <Reports searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function Reports({ searchParams }: { searchParams: PageProps<"/admin/reports">["searchParams"] }) {
  await requireAdmin();
  await connection();
  const filters = parseReportFilters(await searchParams);
  const headers = (await sessionHeaders()) ?? undefined;
  const result = await serverApi()
    .GET("/api/admin/reports", {
      params: {
        query: {
          status: filters.status,
          question_id: filters.question,
          limit: REPORT_PAGE_SIZE,
          offset: filters.offset,
        },
      },
      headers,
    })
    .catch(() => null);
  if (!result?.data) return <p>Nie udało się pobrać zgłoszeń.</p>;
  const { items, has_more } = result.data;

  return (
    <>
      <ul className={styles.actions} aria-label="Status zgłoszeń">
        {REPORT_STATUSES.map((status) => (
          <li key={status} style={{ listStyle: "none" }}>
            <Link
              href={reportsHref({ ...filters, status, offset: 0 })}
              aria-current={status === filters.status ? "page" : undefined}
              style={status === filters.status ? { fontWeight: 700 } : undefined}
            >
              {REPORT_STATUS_LABELS[status]}
            </Link>
          </li>
        ))}
      </ul>
      {filters.question && (
        <p>
          Tylko jedno pytanie. <Link href={reportsHref({ status: filters.status, offset: 0 })}>Pokaż wszystkie</Link>
        </p>
      )}

      {items.length === 0 ? (
        <p>Brak zgłoszeń o statusie „{REPORT_STATUS_LABELS[filters.status]}”.</p>
      ) : (
        <table className={styles.table}>
          <caption className="sr-only">Zgłoszenia błędów w pytaniach</caption>
          <thead>
            <tr>
              <th scope="col">Pytanie</th>
              <th scope="col">Treść</th>
              <th scope="col">Powód</th>
              <th scope="col">Zgłaszający</th>
              <th scope="col">Akcja</th>
            </tr>
          </thead>
          <tbody>
            {items.map((report) => (
              <ReportRow key={report.id} report={report} />
            ))}
          </tbody>
        </table>
      )}

      <nav className={styles.paging} aria-label="Strony zgłoszeń">
        {filters.offset > 0 && (
          <Link href={reportsHref({ ...filters, offset: Math.max(0, filters.offset - REPORT_PAGE_SIZE) })}>
            Poprzednia strona
          </Link>
        )}
        {has_more && (
          <Link href={reportsHref({ ...filters, offset: filters.offset + REPORT_PAGE_SIZE })}>Następna strona</Link>
        )}
      </nav>
    </>
  );
}
