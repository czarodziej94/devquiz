// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AnswerResult, GameState, Lifeline, Question } from "@/lib/api/types";

const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

import { LadderScreen } from "./LadderScreen";

const ok = <T,>(data: T) => ({ data, error: undefined, response: new Response(null, { status: 200 }) });
const fail = (status: number, detail: string) => ({
  data: undefined,
  error: { detail },
  response: new Response(null, { status }),
});

const question = (position: number, over: Partial<Question> = {}): Question => ({
  position,
  question_id: `q${position}`,
  total_questions: 12,
  difficulty: 2,
  body_md: `Treść pytania ${position}`,
  options: ["Opcja A", "Opcja B", "Opcja C", "Opcja D"],
  time_limit_s: 30,
  seconds_left: 30,
  hidden_options: [],
  ...over,
});

const state = (
  answered: number,
  status: GameState["status"] = "active",
  lifelines: Lifeline[] = ["fifty_fifty", "swap"],
  score = 0,
): GameState => ({
  id: "g1",
  mode: "ladder",
  status,
  total_questions: 12,
  answered_count: answered,
  correct_count: answered,
  score,
  lifelines_available: lifelines,
});

const answer = (position: number, isCorrect: boolean, s: GameState): AnswerResult => ({
  position,
  is_correct: isCorrect,
  chosen_index: 1,
  correct_index: isCorrect ? 1 : 2,
  explanation_md: `Wyjaśnienie ${position}`,
  state: s,
});

// Fake `performance.now()` along with the timers: the countdown is built on it. With
// `shouldAdvanceTime` the fake clock also follows real time, which testing-library's `findBy*`
// polling needs (it waits with setTimeout) without us advancing time by hand everywhere.
const FAKE = ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date", "performance"] as const;

beforeEach(() => {
  api.GET.mockReset();
  api.POST.mockReset();
  vi.useFakeTimers({ toFake: [...FAKE], shouldAdvanceTime: true });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const setup = () => userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });

/** Opens a ladder at question 1: state first, then the question. */
async function open(q: Question = question(1), s: GameState = state(0)) {
  api.GET.mockResolvedValueOnce(ok(s)).mockResolvedValueOnce(ok(q));
  render(<LadderScreen gameId="g1" />);
  await screen.findByText(q.body_md);
}

describe("LadderScreen: the countdown", () => {
  it("starts from the time the server reports and counts down", async () => {
    await open(question(1, { seconds_left: 22 }));
    expect(screen.getByRole("timer")).toHaveTextContent("22 s");

    await tick(10_000);
    expect(screen.getByRole("timer")).toHaveTextContent("12 s");
  });

  it("restarts from the server's value after a refresh, not from the full limit", async () => {
    await open(question(1, { time_limit_s: 30, seconds_left: 11 }));
    expect(screen.getByRole("timer")).toHaveTextContent("11 s");
  });

  it("stops after an answer and does not send any time to the server", async () => {
    const user = setup();
    await open();
    api.POST.mockResolvedValueOnce(ok(answer(1, true, state(1, "active", ["fifty_fifty", "swap"], 100))));

    await user.click(screen.getByLabelText("Opcja B"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games/{game_id}/answer", {
      params: { path: { game_id: "g1" } },
      body: { position: 1, chosen_index: 1 }, // only the choice: the server owns the clock
    });
    expect(await screen.findByText("Dobrze!")).toBeInTheDocument();
    expect(screen.queryByRole("timer")).not.toBeInTheDocument();
  });

  it("locks the answers at zero and shows the result the server settled", async () => {
    await open(question(1, { seconds_left: 3 }));

    await tick(3_100);
    expect(screen.getByText("Czas minął. Sprawdzamy wynik…")).toBeInTheDocument();
    expect(screen.getByLabelText("Opcja A")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeDisabled();

    api.GET.mockResolvedValueOnce(ok(state(4, "finished", [], 1000)));
    await tick(2_400); // the server tolerates 2 s of network slack; only then do we ask
    expect(await screen.findByText("Koniec gry")).toBeInTheDocument();
    expect(screen.getByText("Wynik: 1000 pkt")).toBeInTheDocument();
  });

  it("keeps asking while the server still counts the game as active", async () => {
    await open(question(1, { seconds_left: 1 }));
    await tick(1_100);

    api.GET.mockResolvedValueOnce(ok(state(0))).mockResolvedValueOnce(ok(state(0, "finished", [], 0)));
    await tick(2_400);
    expect(screen.queryByText("Koniec gry")).not.toBeInTheDocument();
    await tick(1_100);
    expect(await screen.findByText("Koniec gry")).toBeInTheDocument();
  });
});

describe("LadderScreen: lifelines", () => {
  it("50/50 removes two options, keeps the clock running and can be used only once", async () => {
    const user = setup();
    await open(question(1, { seconds_left: 25 }));
    await tick(5_000);
    api.POST.mockResolvedValueOnce(ok(question(1, { seconds_left: 20, hidden_options: [0, 3] })));

    await user.click(screen.getByRole("button", { name: "50/50" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games/{game_id}/lifeline", {
      params: { path: { game_id: "g1" } },
      body: { type: "fifty_fifty", position: 1 },
    });
    expect(await screen.findAllByLabelText("Odrzucona przez 50/50")).toHaveLength(2);
    expect(screen.getByLabelText("Opcja B")).toBeEnabled();
    expect(screen.queryByRole("button", { name: "50/50" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zamień pytanie" })).toBeEnabled();
    expect(screen.getByRole("timer")).toHaveTextContent("20 s"); // not reset by 50/50
  });

  it("swap shows a new question with a fresh clock and forgets the selection", async () => {
    const user = setup();
    await open(question(1, { seconds_left: 8 }));
    await user.click(screen.getByLabelText("Opcja C"));
    api.POST.mockResolvedValueOnce(ok(question(1, { body_md: "Nowe pytanie", seconds_left: 30 })));

    await user.click(screen.getByRole("button", { name: "Zamień pytanie" }));

    expect(await screen.findByText("Nowe pytanie")).toBeInTheDocument();
    expect(screen.getByRole("timer")).toHaveTextContent("30 s");
    expect(screen.getByLabelText("Opcja C")).not.toBeChecked();
    expect(screen.queryByRole("button", { name: "Zamień pytanie" })).not.toBeInTheDocument();
  });

  it("does not offer a lifeline that was already used in an earlier question", async () => {
    await open(question(5), state(4, "active", ["swap"], 1000));
    expect(screen.queryByRole("button", { name: "50/50" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zamień pytanie" })).toBeInTheDocument();
  });
});

describe("LadderScreen: playing and finishing", () => {
  it("offers reporting only after the answer, so a timed question is never interrupted", async () => {
    const user = setup();
    await open(question(1));
    api.POST.mockResolvedValueOnce(ok(answer(1, false, state(1, "active", ["swap"], 0))));
    expect(screen.queryByRole("button", { name: "Zgłoś błąd w pytaniu" })).not.toBeInTheDocument();

    await user.click(screen.getByLabelText("Opcja B"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));

    const report = await screen.findByRole("button", { name: "Zgłoś błąd w pytaniu" });
    expect(report.closest("form")).toBeNull();
  });

  it("shows the difficulty, the score and the explanation, then loads the next question", async () => {
    const user = setup();
    await open(question(1, { difficulty: 4 }));
    expect(screen.getByText("Trudność: trudna")).toBeInTheDocument();
    api.POST.mockResolvedValueOnce(ok(answer(1, true, state(1, "active", ["swap"], 100))));

    await user.click(screen.getByLabelText("Opcja B"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));
    expect(await screen.findByText("Wyjaśnienie 1")).toBeInTheDocument();
    expect(screen.getByText("Wynik: 100 pkt")).toBeInTheDocument();

    // The next question is fetched only on click (its clock starts when it is served), and the
    // state we already have is reused instead of asking for it again.
    api.GET.mockResolvedValueOnce(ok(question(2)));
    await user.click(screen.getByRole("button", { name: "Następne pytanie" }));
    expect(await screen.findByText("Treść pytania 2")).toBeInTheDocument();
    expect(api.GET).toHaveBeenCalledTimes(3); // state, question 1, question 2
  });

  it("ends the game after a mistake and links to the ranking", async () => {
    const user = setup();
    await open(question(6), state(5, "active", ["swap"], 1500));
    api.POST.mockResolvedValueOnce(ok(answer(6, false, state(5, "finished", [], 1000))));

    await user.click(screen.getByLabelText("Opcja A"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));
    await user.click(await screen.findByRole("button", { name: "Zobacz wynik" }));

    expect(screen.getByText("Wynik: 1000 pkt")).toBeInTheDocument();
    expect(screen.getByText("Poprawne odpowiedzi: 5 z 12")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Zobacz ranking" })).toHaveAttribute("href", "/ranking");
  });

  it("asks for confirmation before resigning, then keeps the score", async () => {
    const user = setup();
    await open(question(4), state(3, "active", ["swap"], 600));

    await user.click(screen.getByRole("button", { name: "Zrezygnuj i zachowaj wynik" }));
    expect(screen.getByText("Zakończyć grę i zachować 600 pkt?")).toBeInTheDocument();
    expect(api.POST).not.toHaveBeenCalled();

    api.POST.mockResolvedValueOnce(ok(state(3, "finished", [], 600)));
    await user.click(screen.getByRole("button", { name: "Tak, zrezygnuj" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games/{game_id}/resign", {
      params: { path: { game_id: "g1" } },
    });
    expect(await screen.findByText("Wynik: 600 pkt")).toBeInTheDocument();
  });

  it("can back out of resigning", async () => {
    const user = setup();
    await open(question(4), state(3, "active", ["swap"], 600));
    await user.click(screen.getByRole("button", { name: "Zrezygnuj i zachowaj wynik" }));
    await user.click(screen.getByRole("button", { name: "Wróć do gry" }));
    expect(screen.queryByText(/Zakończyć grę/)).not.toBeInTheDocument();
  });

  it("opens straight on the summary when the game is already finished", async () => {
    api.GET.mockResolvedValueOnce(ok(state(12, "finished", [], 7800)));
    render(<LadderScreen gameId="g1" />);

    expect(await screen.findByText("Wynik: 7800 pkt")).toBeInTheDocument();
    expect(screen.getByText(/Pełna drabinka!/)).toBeInTheDocument();
  });

  it("shows the result when the question expired while the page was closed", async () => {
    api.GET.mockResolvedValueOnce(ok(state(4)))
      .mockResolvedValueOnce(fail(409, "GameFinished"))
      .mockResolvedValueOnce(ok(state(4, "finished", [], 1000)));
    render(<LadderScreen gameId="g1" />);

    expect(await screen.findByText("Wynik: 1000 pkt")).toBeInTheDocument();
  });

  it("reports an unknown game without offering a retry", async () => {
    api.GET.mockResolvedValueOnce(fail(404, "GameNotFound"));
    render(<LadderScreen gameId="nope" />);

    expect(await screen.findByText("Nie znaleziono tej gry.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Spróbuj ponownie" })).not.toBeInTheDocument();
  });
});

describe("LadderScreen: submitting after 50/50", () => {
  it("can submit when an option was selected before using 50/50", async () => {
    const user = setup();
    await open(question(1, { seconds_left: 25 }));
    await user.click(screen.getByLabelText("Opcja B")); // selected first, survives the 50/50
    api.POST.mockResolvedValueOnce(ok(question(1, { seconds_left: 24, hidden_options: [0, 3] })));
    await user.click(screen.getByRole("button", { name: "50/50" }));
    await screen.findAllByLabelText("Odrzucona przez 50/50");

    expect(screen.getByLabelText("Opcja B")).toBeChecked();
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeEnabled();
  });

  it("can submit when an option is selected after using 50/50", async () => {
    const user = setup();
    await open(question(1, { seconds_left: 25 }));
    api.POST.mockResolvedValueOnce(ok(question(1, { seconds_left: 24, hidden_options: [0, 3] })));
    await user.click(screen.getByRole("button", { name: "50/50" }));
    await screen.findAllByLabelText("Odrzucona przez 50/50");

    await user.click(screen.getByLabelText("Opcja C"));
    api.POST.mockResolvedValueOnce(ok(answer(1, true, state(1, "active", ["swap"], 100))));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));
    expect(await screen.findByText("Dobrze!")).toBeInTheDocument();
  });

  it("does not keep an option selected that 50/50 just removed", async () => {
    const user = setup();
    await open(question(1, { seconds_left: 25 }));
    await user.click(screen.getByLabelText("Opcja A")); // the one the server then hides
    api.POST.mockResolvedValueOnce(ok(question(1, { seconds_left: 24, hidden_options: [0, 3] })));
    await user.click(screen.getByRole("button", { name: "50/50" }));
    await screen.findAllByLabelText("Odrzucona przez 50/50");

    // A hidden option can no longer be checked, so "Sprawdź" must not offer to send it...
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeDisabled();
    // ...and choosing one of the remaining options makes it available again.
    await user.click(screen.getByLabelText("Opcja B"));
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeEnabled();
  });
});

describe("LadderScreen: coming back to the page (phones)", () => {
  const comeBack = () => act(async () => void document.dispatchEvent(new Event("visibilitychange")));

  it("re-syncs the countdown with the server when the page becomes visible again", async () => {
    await open(question(1, { seconds_left: 20 }));
    expect(screen.getByRole("timer")).toHaveTextContent("20 s");

    // The phone slept: our timer froze, but the server kept counting.
    api.GET.mockResolvedValueOnce(ok(question(1, { seconds_left: 6 })));
    await comeBack();

    expect(await screen.findByText("6 s")).toBeInTheDocument();
  });

  it("shows the result when the question expired while the page was asleep", async () => {
    await open(question(1, { seconds_left: 20 }));

    api.GET.mockResolvedValueOnce(fail(409, "GameFinished")).mockResolvedValueOnce(
      ok(state(3, "finished", [], 0)),
    );
    await comeBack();

    expect(await screen.findByText("Koniec gry")).toBeInTheDocument();
  });

  it("keeps the selection while re-syncing", async () => {
    const user = setup();
    await open(question(1, { seconds_left: 20 }));
    await user.click(screen.getByLabelText("Opcja C"));

    api.GET.mockResolvedValueOnce(ok(question(1, { seconds_left: 15 })));
    await comeBack();

    expect(await screen.findByText("15 s")).toBeInTheDocument();
    expect(screen.getByLabelText("Opcja C")).toBeChecked();
  });
});
