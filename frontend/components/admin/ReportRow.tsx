"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useOptimistic, useState, useTransition } from "react";
import { REPORT_STATUS_LABELS } from "@/lib/adminReports";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { AdminReportItem } from "@/lib/api/types";
import { REASONS } from "@/lib/reportForm";
import styles from "@/app/admin/admin.module.css";

const when = new Intl.DateTimeFormat("pl-PL", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "Europe/Warsaw",
});

/**
 * One report with "resolved" / "dismissed" buttons. Optimistic like the question status: the row
 * shows the outcome at once, and snaps back with a message if the server refuses. Resolving is
 * one-way on the server (an already handled report answers 409), so a second click from another
 * tab is reported instead of silently overwriting.
 */
export function ReportRow({ report }: { report: AdminReportItem }) {
  const router = useRouter();
  const [shown, setShown] = useOptimistic(report.status);
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function handle(status: "resolved" | "dismissed") {
    setError(null);
    startTransition(async () => {
      setShown(status);
      const { error: apiError } = await browserApi.POST("/api/admin/reports/{report_id}/status", {
        params: { path: { report_id: report.id } },
        body: { status },
      });
      if (apiError) {
        setError(
          errorCode(apiError) === "ReportNotOpen"
            ? "To zgłoszenie zostało już rozpatrzone."
            : "Nie udało się zapisać zmiany.",
        );
        // Another admin handled it first: re-read the list so the row shows the real state.
        if (errorCode(apiError) === "ReportNotOpen") router.refresh();
        return;
      }
      router.refresh();
    });
  }

  const reason = REASONS.find((r) => r.value === report.reason)?.label ?? report.reason;
  return (
    <tr className={pending ? styles.pending : undefined}>
      <td>
        <Link href={`/admin/questions/${report.question.id}`}>{report.question.external_id}</Link>
        <div className={styles.hint}>{report.question.category_name}</div>
      </td>
      <td className={styles.preview}>{report.question.body_preview ?? "(brak tłumaczenia)"}</td>
      <td>
        {reason}
        {report.comment && <div className={styles.hint}>{report.comment}</div>}
      </td>
      <td>
        {report.reporter ?? "(usunięte konto)"}
        <div className={styles.hint}>{when.format(new Date(report.created_at))}</div>
      </td>
      <td>
        {shown === "open" ? (
          <div className={styles.actions}>
            <button type="button" className={styles.secondary} disabled={pending} onClick={() => handle("resolved")}>
              Rozpatrz
            </button>
            <button type="button" className={styles.secondary} disabled={pending} onClick={() => handle("dismissed")}>
              Odrzuć
            </button>
          </div>
        ) : (
          <span className={styles.badge}>{REPORT_STATUS_LABELS[shown]}</span>
        )}
        {error && (
          <div role="alert" className={styles.error}>
            {error}
          </div>
        )}
      </td>
    </tr>
  );
}
