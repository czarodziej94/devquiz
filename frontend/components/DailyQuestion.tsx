"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { DailyAnswer, DailyQuestion as DailyQuestionData } from "@/lib/api/types";
import { Difficulty } from "./Difficulty";
import { Markdown } from "./Markdown";
import styles from "./GameScreen.module.css";

// Client Component: it keeps the selected option and the verdict (state) and calls the API on
// submit. The question arrives as props from a Server Component (like arguments from a view);
// the correct option is NOT in them: the server reveals it only in the answer response.
export function DailyQuestion({ question }: { question: DailyQuestionData }) {
  const [selected, setSelected] = useState<number | null>(null);
  const [result, setResult] = useState<DailyAnswer | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selected === null || submitting || result) return;
    setSubmitting(true);
    setError(null);
    const { data, error: apiError } = await browserApi.POST("/api/daily-question/answer", {
      body: { question_id: question.question_id, chosen_index: selected },
    });
    setSubmitting(false);
    if (data) {
      setResult(data);
    } else if (errorCode(apiError) === "DailyQuestionExpired") {
      setError("Minęła północ i pytanie dnia się zmieniło. Odśwież stronę.");
    } else {
      setError("Nie udało się sprawdzić odpowiedzi. Spróbuj ponownie.");
    }
  }

  return (
    <form onSubmit={(e) => void onSubmit(e)} className={styles.form}>
      <p className={styles.progress}>{question.category_name}</p>
      <Difficulty level={question.difficulty} />
      <fieldset className={styles.fieldset} disabled={result !== null || submitting}>
        <legend className={styles.body}>
          <Markdown>{question.body_md}</Markdown>
        </legend>
        <ul className={styles.options}>
          {question.options.map((option, index) => {
            const stateClass = result
              ? index === result.correct_index
                ? styles.correct
                : index === selected
                  ? styles.wrong
                  : ""
              : "";
            return (
              <li key={index}>
                <label className={`${styles.option} ${stateClass}`}>
                  <input
                    type="radio"
                    name="daily-option"
                    value={index}
                    checked={selected === index}
                    onChange={() => {
                      setSelected(index);
                      setError(null);
                    }}
                  />
                  <span>
                    <Markdown inline>{option}</Markdown>
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      </fieldset>

      {!result && (
        <>
          {error && <p role="alert">{error}</p>}
          <button
            type="submit"
            className={styles.button}
            disabled={selected === null || submitting}
          >
            {submitting ? "Sprawdzanie…" : "Sprawdź"}
          </button>
        </>
      )}

      {result && (
        <div role="status" className={styles.feedback}>
          <p className={result.is_correct ? styles.goodText : styles.badText}>
            {result.is_correct ? "Dobrze!" : "Niestety, to nie ta odpowiedź."}
          </p>
          <Markdown>{result.explanation_md}</Markdown>
          <p>
            Chcesz więcej? <Link href="/learn">Zacznij tryb nauki</Link> (bez logowania) albo{" "}
            <Link href="/ladder">zagraj o miejsce w rankingu</Link>.
          </p>
        </div>
      )}
    </form>
  );
}
