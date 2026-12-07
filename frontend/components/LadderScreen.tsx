"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { AnswerResult, GameState, Lifeline, Question } from "@/lib/api/types";
import { useServerCountdown } from "@/lib/useServerCountdown";
import { Difficulty } from "./Difficulty";
import { Markdown } from "./Markdown";
import { ReportQuestion } from "./ReportQuestion";
import styles from "./GameScreen.module.css";

// The server accepts an answer for 2 s after the nominal limit (network slack). The page locks
// at 0, then waits a little longer than the slack before asking the server how the game ended.
const SETTLE_FIRST_WAIT_MS = 2300;
const SETTLE_RETRY_WAIT_MS = 1000;
const SETTLE_MAX_ATTEMPTS = 6;

type Phase =
  | { kind: "loading" }
  | {
      kind: "question";
      question: Question;
      state: GameState;
      selected: number | null;
      submitting: boolean;
      busy: boolean; // a lifeline or resign request is in flight
      confirmResign: boolean;
      error: string | null;
    }
  | { kind: "answered"; question: Question; result: AnswerResult }
  | { kind: "finished"; state: GameState }
  | { kind: "error"; message: string; retryable: boolean };

const LIFELINE_LABEL: Record<Lifeline, string> = {
  fifty_fifty: "50/50",
  swap: "Zamień pytanie",
};

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function LadderScreen({ gameId }: { gameId: string }) {
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });
  const countdown = useServerCountdown();
  const { start: startCountdown } = countdown;

  const fetchState = useCallback(
    () => browserApi.GET("/api/games/{game_id}", { params: { path: { game_id: gameId } } }),
    [gameId],
  );

  /** Load the next question. `known` skips the state request when we already have it. */
  const load = useCallback(
    async (known?: GameState) => {
      setPhase({ kind: "loading" });
      const stateResponse = known ? { data: known, response: null } : await fetchState();
      const state = stateResponse.data;
      if (!state) {
        const notFound = stateResponse.response?.status === 404;
        setPhase({
          kind: "error",
          message: notFound ? "Nie znaleziono tej gry." : "Nie udało się pobrać stanu gry.",
          retryable: !notFound,
        });
        return;
      }
      if (state.status === "finished") {
        setPhase({ kind: "finished", state });
        return;
      }
      const { data, error } = await browserApi.GET("/api/games/{game_id}/question", {
        params: { path: { game_id: gameId } },
      });
      if (data) {
        startCountdown(data.seconds_left);
        setPhase({
          kind: "question",
          question: data,
          state,
          selected: null,
          submitting: false,
          busy: false,
          confirmResign: false,
          error: null,
        });
      } else if (errorCode(error) === "GameFinished") {
        // The question ran out of time while the page was away: the server settled the game.
        const settled = await fetchState();
        setPhase(
          settled.data
            ? { kind: "finished", state: settled.data }
            : { kind: "error", message: "Nie udało się pobrać wyniku.", retryable: true },
        );
      } else {
        setPhase({ kind: "error", message: "Nie udało się pobrać pytania.", retryable: true });
      }
    },
    [gameId, fetchState, startCountdown],
  );

  useEffect(() => {
    // Fetching on mount: the game is private to this player's session.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  // A phone may suspend the page (screen lock, another app) and freeze our timers, so the bar
  // could show time the server has already stopped counting. When the page comes back, ask the
  // server again: `seconds_left` is its answer, and a game that expired meanwhile ends here.
  const onQuestion = phase.kind === "question";
  useEffect(() => {
    if (!onQuestion) return;
    async function resync() {
      const { data, error } = await browserApi.GET("/api/games/{game_id}/question", {
        params: { path: { game_id: gameId } },
      });
      if (data) {
        startCountdown(data.seconds_left);
        setPhase((prev) =>
          prev.kind === "question" && prev.question.position === data.position
            ? { ...prev, question: data }
            : prev,
        );
      } else if (errorCode(error) === "GameFinished") {
        const settled = await fetchState();
        if (settled.data) setPhase({ kind: "finished", state: settled.data });
      }
    }
    function onVisibilityChange() {
      if (document.visibilityState === "visible") void resync();
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [onQuestion, gameId, fetchState, startCountdown]);

  // Time is up (the bar hit 0): lock the screen and let the server say how it ended.
  const waitingForServer =
    phase.kind === "question" && countdown.remaining !== null && countdown.remaining <= 0;
  useEffect(() => {
    if (!waitingForServer) return;
    let cancelled = false;
    void (async () => {
      for (let attempt = 0; attempt < SETTLE_MAX_ATTEMPTS && !cancelled; attempt++) {
        await sleep(attempt === 0 ? SETTLE_FIRST_WAIT_MS : SETTLE_RETRY_WAIT_MS);
        if (cancelled) return;
        const { data } = await fetchState();
        if (cancelled) return;
        if (data?.status === "finished") {
          setPhase({ kind: "finished", state: data });
          return;
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [waitingForServer, fetchState]);

  async function submitAnswer(current: Extract<Phase, { kind: "question" }>) {
    if (current.selected === null) return;
    setPhase({ ...current, submitting: true, error: null });
    const { data } = await browserApi.POST("/api/games/{game_id}/answer", {
      params: { path: { game_id: gameId } },
      body: { position: current.question.position, chosen_index: current.selected },
    });
    if (data) {
      startCountdown(null);
      setPhase({ kind: "answered", question: current.question, result: data });
    } else {
      setPhase({
        ...current,
        submitting: false,
        error: "Nie udało się wysłać odpowiedzi. Spróbuj ponownie.",
      });
    }
  }

  async function activateLifeline(current: Extract<Phase, { kind: "question" }>, type: Lifeline) {
    setPhase({ ...current, busy: true, error: null });
    const { data, error } = await browserApi.POST("/api/games/{game_id}/lifeline", {
      params: { path: { game_id: gameId } },
      body: { type, position: current.question.position },
    });
    const remainingLifelines = current.state.lifelines_available.filter((l) => l !== type);
    if (data) {
      // A swap brings a new question with a fresh clock; a 50/50 keeps the running clock.
      if (type === "swap") startCountdown(data.seconds_left);
      setPhase({
        ...current,
        question: data,
        state: { ...current.state, lifelines_available: remainingLifelines },
        // A swap is a new question; after a 50/50 an option that was just removed cannot stay
        // selected, or "Sprawdź" would offer to send a choice that is no longer on screen.
        selected:
          type === "swap" || (current.selected !== null && data.hidden_options.includes(current.selected))
            ? null
            : current.selected,
        busy: false,
      });
    } else {
      setPhase({
        ...current,
        busy: false,
        state:
          errorCode(error) === "LifelineAlreadyUsed"
            ? { ...current.state, lifelines_available: remainingLifelines }
            : current.state,
        error: "Nie udało się użyć koła ratunkowego.",
      });
    }
  }

  async function resign(current: Extract<Phase, { kind: "question" }>) {
    setPhase({ ...current, busy: true, confirmResign: false, error: null });
    const { data } = await browserApi.POST("/api/games/{game_id}/resign", {
      params: { path: { game_id: gameId } },
    });
    if (data) {
      startCountdown(null);
      setPhase({ kind: "finished", state: data });
    } else {
      setPhase({ ...current, busy: false, error: "Nie udało się zrezygnować. Spróbuj ponownie." });
    }
  }

  if (phase.kind === "loading") return <p role="status">Ładowanie pytania…</p>;

  if (phase.kind === "error") {
    return (
      <div>
        <p role="alert">{phase.message}</p>
        {phase.retryable && (
          <button type="button" className={styles.button} onClick={() => void load()}>
            Spróbuj ponownie
          </button>
        )}
        <p>
          <Link href="/ladder">Wróć do trybu rankingowego</Link>
        </p>
      </div>
    );
  }

  if (phase.kind === "finished") return <Summary state={phase.state} />;

  const { question } = phase;
  const answered = phase.kind === "answered" ? phase.result : null;
  const asking = phase.kind === "question" ? phase : null;
  const locked = answered !== null || asking === null || asking.submitting || waitingForServer;
  const score = answered ? answered.state.score : asking?.state.score;
  const lifelines = asking?.state.lifelines_available ?? [];
  const limit = question.time_limit_s ?? 0;
  const remaining = countdown.remaining;

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (asking && asking.selected !== null && !locked) void submitAnswer(asking);
  }

  return (
    <>
      <form onSubmit={onSubmit} className={styles.form}>
        <div className={styles.status}>
          <p className={styles.progress}>
            Pytanie {question.position} z {question.total_questions}
          </p>
          <Difficulty level={question.difficulty} />
          <p className={styles.progress}>Wynik: {score ?? 0} pkt</p>
        </div>

        {asking && remaining !== null && limit > 0 && (
          <div>
            <p className={styles.timer} role="timer" aria-label="Pozostały czas">
              {Math.ceil(remaining)} s
            </p>
            <div className={`${styles.timerBar} ${remaining <= 10 ? styles.timerLow : ""}`}>
              <div className={styles.timerFill} style={{ width: `${(remaining / limit) * 100}%` }} />
            </div>
          </div>
        )}
        {waitingForServer && <p role="status">Czas minął. Sprawdzamy wynik…</p>}

        <fieldset className={styles.fieldset} disabled={locked}>
          <legend className={styles.body}>
            <Markdown>{question.body_md}</Markdown>
          </legend>
          <ul className={styles.options}>
            {question.options.map((option, index) => {
              const removed = question.hidden_options.includes(index);
              const stateClass = answered
                ? index === answered.correct_index
                  ? styles.correct
                  : index === answered.chosen_index
                    ? styles.wrong
                    : ""
                : "";
              return (
                <li key={index}>
                  <label className={`${styles.option} ${stateClass} ${removed ? styles.hidden : ""}`}>
                    <input
                      type="radio"
                      name="option"
                      value={index}
                      disabled={removed}
                      checked={answered ? answered.chosen_index === index : asking?.selected === index}
                      onChange={() => asking && setPhase({ ...asking, selected: index, error: null })}
                    />
                    <span>
                      {removed ? (
                        <span aria-label="Odrzucona przez 50/50">—</span>
                      ) : (
                        <Markdown inline>{option}</Markdown>
                      )}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </fieldset>

        {asking && (
          <>
            {asking.error && <p role="alert">{asking.error}</p>}
            <button
              type="submit"
              className={styles.button}
              disabled={asking.selected === null || locked}
            >
              {asking.submitting ? "Sprawdzanie…" : "Sprawdź"}
            </button>

            <div className={styles.lifelines}>
              {lifelines.map((type) => (
                <button
                  key={type}
                  type="button"
                  className={styles.secondary}
                  disabled={locked || asking.busy}
                  onClick={() => void activateLifeline(asking, type)}
                >
                  {LIFELINE_LABEL[type]}
                </button>
              ))}
            </div>

            {asking.confirmResign ? (
              <div className={styles.confirm}>
                <span>Zakończyć grę i zachować {score ?? 0} pkt?</span>
                <button type="button" className={styles.button} onClick={() => void resign(asking)}>
                  Tak, zrezygnuj
                </button>
                <button
                  type="button"
                  className={styles.secondary}
                  onClick={() => setPhase({ ...asking, confirmResign: false })}
                >
                  Wróć do gry
                </button>
              </div>
            ) : (
              <button
                type="button"
                className={styles.secondary}
                disabled={locked || asking.busy}
                onClick={() => setPhase({ ...asking, confirmResign: true })}
              >
                Zrezygnuj i zachowaj wynik
              </button>
            )}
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
              // The next question is requested only now: its clock starts when it is served, so
              // prefetching it behind the explanation would burn the player's time.
              <button type="button" className={styles.button} onClick={() => void load(answered.state)}>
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
  const perfect = state.correct_count === state.total_questions;
  return (
    <div>
      <h2>Koniec gry</h2>
      <p className={styles.score}>Wynik: {state.score ?? 0} pkt</p>
      <p>
        Poprawne odpowiedzi: {state.correct_count} z {state.total_questions}
        {perfect && ". Pełna drabinka!"}
      </p>
      <p>Najlepszy wynik w miesiącu trafia do rankingu, a każdy wynik zwiększa Twoje punkty trwałe.</p>
      <p>
        <Link href="/ranking" className={styles.button}>
          Zobacz ranking
        </Link>
      </p>
      <p>
        <Link href="/ladder">Zagraj ponownie</Link>
      </p>
    </div>
  );
}
