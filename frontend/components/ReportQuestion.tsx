"use client";

import { useId, useState, type FormEvent } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { ReportReason } from "@/lib/api/types";
import { MAX_COMMENT_LENGTH, REASONS, validateReport } from "@/lib/reportForm";
import styles from "./ReportQuestion.module.css";

type Status =
  | { kind: "closed" }
  | { kind: "editing"; error: string | null; submitting: boolean }
  | { kind: "done"; message: string };

/**
 * "Report a mistake in this question". A controlled form: React state is the single source of
 * truth for what is typed (like a Python object you fill in, then validate and send), and the
 * inputs just display it. Parents give it a `key` of the question id, so moving to the next
 * question throws the state away instead of carrying a half-written report over.
 */
export function ReportQuestion({ questionId }: { questionId: string }) {
  const id = useId();
  const [status, setStatus] = useState<Status>({ kind: "closed" });
  const [reason, setReason] = useState<ReportReason | "">("");
  const [comment, setComment] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (status.kind !== "editing" || status.submitting) return;
    const problem = validateReport(reason, comment);
    if (problem) {
      setStatus({ kind: "editing", error: problem, submitting: false });
      return;
    }
    if (reason === "") return; // unreachable after validation; narrows the type for the API call
    setStatus({ kind: "editing", error: null, submitting: true });
    const { data, error } = await browserApi.POST("/api/questions/{question_id}/report", {
      params: { path: { question_id: questionId } },
      body: { reason, comment: comment.trim() || null },
    });
    if (data) {
      setStatus({ kind: "done", message: "Dziękujemy, zgłoszenie zostało wysłane." });
      return;
    }
    const code = errorCode(error);
    if (code === "ReportAlreadyOpen") {
      setStatus({
        kind: "done",
        message: "Już zgłosiłeś to pytanie. Zajmiemy się nim, dziękujemy.",
      });
      return;
    }
    setStatus({
      kind: "editing",
      submitting: false,
      error:
        code === "NotAuthenticated"
          ? "Zaloguj się, żeby zgłosić błąd w pytaniu."
          : "Nie udało się wysłać zgłoszenia. Spróbuj ponownie.",
    });
  }

  if (status.kind === "done") {
    return (
      <p role="status" className={styles.root}>
        {status.message}
      </p>
    );
  }

  if (status.kind === "closed") {
    return (
      <div className={styles.root}>
        <button
          type="button"
          className={styles.toggle}
          onClick={() => setStatus({ kind: "editing", error: null, submitting: false })}
        >
          Zgłoś błąd w pytaniu
        </button>
      </div>
    );
  }

  const { submitting, error } = status;
  return (
    <div className={styles.root}>
      {/* noValidate: our own validation (and messages) replace the browser's bubbles. */}
      <form className={styles.form} onSubmit={(e) => void submit(e)} noValidate>
        <div className={styles.field}>
          <label htmlFor={`${id}-reason`}>Co jest nie tak?</label>
          <select
            id={`${id}-reason`}
            value={reason}
            disabled={submitting}
            onChange={(e) => {
              setReason(e.target.value as ReportReason | "");
              setStatus({ kind: "editing", error: null, submitting: false });
            }}
          >
            <option value="">Wybierz powód…</option>
            {REASONS.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
        </div>
        <div className={styles.field}>
          <label htmlFor={`${id}-comment`}>
            Komentarz{reason === "other" ? " (wymagany)" : " (opcjonalny)"}
          </label>
          <textarea
            id={`${id}-comment`}
            value={comment}
            maxLength={MAX_COMMENT_LENGTH}
            disabled={submitting}
            onChange={(e) => {
              setComment(e.target.value);
              setStatus({ kind: "editing", error: null, submitting: false });
            }}
          />
          <span className={styles.hint}>
            {comment.length} / {MAX_COMMENT_LENGTH}
          </span>
        </div>
        {error && (
          <p role="alert" className={styles.error}>
            {error}
          </p>
        )}
        <div className={styles.actions}>
          <button type="submit" className={styles.primary} disabled={submitting}>
            {submitting ? "Wysyłanie…" : "Wyślij zgłoszenie"}
          </button>
          <button
            type="button"
            className={styles.secondary}
            disabled={submitting}
            onClick={() => setStatus({ kind: "closed" })}
          >
            Anuluj
          </button>
        </div>
      </form>
    </div>
  );
}
