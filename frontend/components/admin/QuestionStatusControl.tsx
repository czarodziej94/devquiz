"use client";

import { useRouter } from "next/navigation";
import { useOptimistic, useState, useTransition } from "react";
import { STATUS_LABELS } from "@/lib/adminFilters";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { QuestionStatus } from "@/lib/api/types";
import styles from "@/app/admin/admin.module.css";

type Action = { to: QuestionStatus; label: string };

// Which moves make sense from each status. The API allows any of them; the UI offers these.
const ACTIONS: Record<QuestionStatus, Action[]> = {
  draft: [
    { to: "approved", label: "Zatwierdź" },
    { to: "retired", label: "Wycofaj" },
  ],
  approved: [{ to: "retired", label: "Wycofaj" }],
  retired: [{ to: "approved", label: "Przywróć" }],
};

/**
 * Shows a question's status with approve / retire buttons.
 *
 * Optimistic update: `useOptimistic` gives a copy of the status that we change at once, before
 * the server has answered, so the click feels instant. It is only a temporary overlay: when the
 * transition ends, React throws it away and shows the real `status` prop again. On success the
 * parent's data is refreshed (`router.refresh()`), so the real prop now equals what we showed;
 * on failure it is not, so the status visibly snaps back and we say why. Think of it as
 * "assume the write succeeds, roll back if it does not".
 */
export function QuestionStatusControl({
  questionId,
  status,
}: {
  questionId: string;
  status: QuestionStatus;
}) {
  const router = useRouter();
  const [shown, setShown] = useOptimistic(status);
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function change(to: QuestionStatus) {
    setError(null);
    startTransition(async () => {
      setShown(to);
      const { error: apiError } = await browserApi.POST(
        "/api/admin/questions/{question_id}/status",
        { params: { path: { question_id: questionId } }, body: { status: to } },
      );
      if (apiError) {
        setError(
          errorCode(apiError) === "MissingTranslation"
            ? "Brak tłumaczenia po polsku: nie można zatwierdzić."
            : "Nie udało się zmienić statusu.",
        );
        return;
      }
      router.refresh();
    });
  }

  return (
    <div className={`${styles.actions} ${pending ? styles.pending : ""}`}>
      <span className={`${styles.badge} ${styles[shown]}`}>{STATUS_LABELS[shown]}</span>
      {ACTIONS[shown].map((action) => (
        <button
          key={action.to}
          type="button"
          className={styles.secondary}
          disabled={pending}
          onClick={() => change(action.to)}
        >
          {action.label}
        </button>
      ))}
      {error && (
        <span role="alert" className={styles.error}>
          {error}
        </span>
      )}
    </div>
  );
}
