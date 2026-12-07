"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { AnswerResult, GameState, Question } from "@/lib/api/types";
import { Difficulty } from "./Difficulty";
import { Markdown } from "./Markdown";
import { ReportQuestion } from "./ReportQuestion";
import styles from "./GameScreen.module.css";

// One screen = one of these phases. A discriminated union makes impossible states
// (e.g. "a result but no question") impossible to represent.
type Phase =
  | { kind: "loading" }
  | { kind: "question"; question: Question; selected: number | null; submitting: boolean; error: string | null }
  | { kind: "answered"; question: Question; result: AnswerResult }
  | { kind: "finished"; state: GameState }
  | { kind: "error"; message: string; retryable: boolean };

export function GameScreen({ gameId }: { gameId: string }) {
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });

  const loadQuestion = useCallback(async () => {
    setPhase({ kind: "loading" });
    const { data, error, response } = await browserApi.GET("/api/games/{game_id}/question", {
      params: { path: { game_id: gameId } },
    });
    if (data) {
      setPhase({ kind: "question", question: data, selected: null, submitting: false, error: null });
      return;
    }
    if (response.status === 404) {
      setPhase({ kind: "error", message: "Nie znaleziono tej gry.", retryable: false });
    } else if (errorCode(error) === "GameFinished") {
      const state = await browserApi.GET("/api/games/{game_id}", {
        params: { path: { game_id: gameId } },
      });
      setPhase(
        state.data
          ? { kind: "finished", state: state.data }
          : { kind: "error", message: "Nie udało się pobrać wyniku.", retryable: true },
      );
    } else {
      setPhase({ kind: "error", message: "Nie udało się pobrać pytania.", retryable: true });
    }
  }, [gameId]);

  useEffect(() => {
    // Fetching on mount: the question is private to this player's session cookie.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadQuestion();
  }, [loadQuestion]);

  async function submitAnswer(question: Question, selected: number) {
    setPhase({ kind: "question", question, selected, submitting: true, error: null });
    const { data } = await browserApi.POST("/api/games/{game_id}/answer", {
      params: { path: { game_id: gameId } },
      body: { position: question.position, chosen_index: selected },
    });
    if (data) {
      setPhase({ kind: "answered", question, result: data });
    } else {
      setPhase({
        kind: "question",
        question,
        selected,
        submitting: false,
        error: "Nie udało się wysłać odpowiedzi. Spróbuj ponownie.",
      });
    }
  }

  if (phase.kind === "loading") return <p role="status">Ładowanie pytania…</p>;

  if (phase.kind === "error") {
    return (
      <div>
        <p role="alert">{phase.message}</p>
        {phase.retryable && (
          <button type="button" className={styles.button} onClick={() => void loadQuestion()}>
            Spróbuj ponownie
          </button>
        )}
        <p>
          <Link href="/learn">Wróć do wyboru kategorii</Link>
        </p>
      </div>
    );
  }

  if (phase.kind === "finished") {
    return <Summary state={phase.state} />;
  }

  const { question } = phase;
  const answered = phase.kind === "answered" ? phase.result : null;

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (phase.kind === "question" && phase.selected !== null && !phase.submitting) {
      void submitAnswer(phase.question, phase.selected);
    }
  }

  return (
    <>
      <form onSubmit={onSubmit} className={styles.form}>
        <p className={styles.progress}>
          Pytanie {question.position} z {question.total_questions}
        </p>
        <Difficulty level={question.difficulty} />
        <fieldset className={styles.fieldset} disabled={answered !== null || phase.kind === "question" && phase.submitting}>
          <legend className={styles.body}>
            <Markdown>{question.body_md}</Markdown>
          </legend>
          <ul className={styles.options}>
            {question.options.map((option, index) => {
              const stateClass = answered
                ? index === answered.correct_index
                  ? styles.correct
                  : index === answered.chosen_index
                    ? styles.wrong
                    : ""
                : "";
              return (
                <li key={index}>
                  <label className={`${styles.option} ${stateClass}`}>
                    <input
                      type="radio"
                      name="option"
                      value={index}
                      checked={
                        answered ? answered.chosen_index === index : phase.kind === "question" && phase.selected === index
                      }
                      onChange={() =>
                        phase.kind === "question" &&
                        setPhase({ ...phase, selected: index, error: null })
                      }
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

        {phase.kind === "question" && (
          <>
            {phase.error && <p role="alert">{phase.error}</p>}
            <button
              type="submit"
              className={styles.button}
              disabled={phase.selected === null || phase.submitting}
            >
              {phase.submitting ? "Sprawdzanie…" : "Sprawdź"}
            </button>
          </>
        )}

        {answered && (
          <div role="status" className={styles.feedback}>
            <p className={answered.is_correct ? styles.goodText : styles.badText}>
              {answered.is_correct ? "Dobrze!" : "Niestety, to nie ta odpowiedź."}
            </p>
            <Markdown>{answered.explanation_md}</Markdown>
            {answered.state.status === "finished" ? (
              <button
                type="button"
                className={styles.button}
                onClick={() => setPhase({ kind: "finished", state: answered.state })}
              >
                Zobacz wynik
              </button>
            ) : (
              <button type="button" className={styles.button} onClick={() => void loadQuestion()}>
                Następne pytanie
              </button>
            )}
          </div>
        )}
      </form>
      {/* Outside the form: HTML does not allow a <form> inside a <form>. */}
      {answered && <ReportQuestion key={question.question_id} questionId={question.question_id} />}
    </>
  );
}

function Summary({ state }: { state: GameState }) {
  return (
    <div>
      <h2>Koniec sesji nauki</h2>
      <p className={styles.score}>
        Poprawne odpowiedzi: {state.correct_count} z {state.total_questions}
      </p>
      <p>Tryb nauki nie daje punktów, więc możesz ćwiczyć bez presji.</p>
      <p>
        <Link href="/learn" className={styles.button}>
          Zagraj ponownie
        </Link>
      </p>
    </div>
  );
}
