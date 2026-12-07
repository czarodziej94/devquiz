// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AnswerResult, GameState, Question } from "@/lib/api/types";

const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

import { GameScreen } from "./GameScreen";

const ok = <T,>(data: T) => ({ data, error: undefined, response: new Response(null, { status: 200 }) });
const fail = (status: number, detail: string) => ({
  data: undefined,
  error: { detail },
  response: new Response(null, { status }),
});

const question = (position: number): Question => ({
  position,
  question_id: `q${position}`,
  total_questions: 10,
  difficulty: 2,
  body_md: `Treść pytania ${position}`,
  options: ["Opcja A", "Opcja B", "Opcja C", "Opcja D"],
  hidden_options: [],
});

const state = (answered: number, status: GameState["status"]): GameState => ({
  id: "g1",
  mode: "learning",
  status,
  total_questions: 10,
  answered_count: answered,
  correct_count: answered,
  score: null,
  lifelines_available: [],
});

const answer = (position: number, isCorrect: boolean, status: GameState["status"]): AnswerResult => ({
  position,
  is_correct: isCorrect,
  chosen_index: 1,
  correct_index: isCorrect ? 1 : 2,
  explanation_md: `Wyjaśnienie ${position}`,
  state: state(position, status),
});

beforeEach(() => {
  api.GET.mockReset();
  api.POST.mockReset();
});
afterEach(cleanup);

describe("GameScreen", () => {
  it("does not allow checking before an option is selected", async () => {
    api.GET.mockResolvedValueOnce(ok(question(1)));
    render(<GameScreen gameId="g1" />);

    expect(await screen.findByText("Treść pytania 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeDisabled();
  });

  it("shows the result and explanation after answering, then loads the next question", async () => {
    const user = userEvent.setup();
    api.GET.mockResolvedValueOnce(ok(question(1)));
    api.POST.mockResolvedValueOnce(ok(answer(1, true, "active")));
    render(<GameScreen gameId="g1" />);

    await user.click(await screen.findByLabelText("Opcja B"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games/{game_id}/answer", {
      params: { path: { game_id: "g1" } },
      body: { position: 1, chosen_index: 1 },
    });
    expect(await screen.findByText("Dobrze!")).toBeInTheDocument();
    expect(screen.getByText("Wyjaśnienie 1")).toBeInTheDocument();
    expect(screen.getByLabelText("Opcja A")).toBeDisabled(); // cannot change the answer

    api.GET.mockResolvedValueOnce(ok(question(2)));
    await user.click(screen.getByRole("button", { name: "Następne pytanie" }));
    expect(await screen.findByText("Treść pytania 2")).toBeInTheDocument();
  });

  it("offers reporting only after the answer, outside the question form", async () => {
    const user = userEvent.setup();
    api.GET.mockResolvedValueOnce(ok(question(1)));
    api.POST.mockResolvedValueOnce(ok(answer(1, true, "active")));
    render(<GameScreen gameId="g1" />);

    await user.click(await screen.findByLabelText("Opcja B"));
    expect(screen.queryByRole("button", { name: "Zgłoś błąd w pytaniu" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));

    const report = await screen.findByRole("button", { name: "Zgłoś błąd w pytaniu" });
    // HTML forbids nesting forms, so the report must not live inside the question's <form>.
    expect(report.closest("form")).toBeNull();

    // And it reports the question that was just answered.
    api.POST.mockResolvedValueOnce({ data: { id: "r", status: "open" }, error: undefined });
    await user.click(report);
    await user.selectOptions(screen.getByLabelText("Co jest nie tak?"), "typo");
    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));
    expect(api.POST).toHaveBeenLastCalledWith("/api/questions/{question_id}/report", {
      params: { path: { question_id: "q1" } },
      body: { reason: "typo", comment: null },
    });
  });

  it("tells the player when the answer was wrong", async () => {
    const user = userEvent.setup();
    api.GET.mockResolvedValueOnce(ok(question(1)));
    api.POST.mockResolvedValueOnce(ok(answer(1, false, "active")));
    render(<GameScreen gameId="g1" />);

    await user.click(await screen.findByLabelText("Opcja B"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));

    expect(await screen.findByText("Niestety, to nie ta odpowiedź.")).toBeInTheDocument();
  });

  it("shows the summary after the last answer", async () => {
    const user = userEvent.setup();
    api.GET.mockResolvedValueOnce(ok(question(10)));
    api.POST.mockResolvedValueOnce(ok(answer(10, true, "finished")));
    render(<GameScreen gameId="g1" />);

    await user.click(await screen.findByLabelText("Opcja B"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));
    await user.click(await screen.findByRole("button", { name: "Zobacz wynik" }));

    expect(screen.getByText("Poprawne odpowiedzi: 10 z 10")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Zagraj ponownie" })).toHaveAttribute("href", "/learn");
  });

  it("shows the summary when opening an already finished game", async () => {
    api.GET.mockResolvedValueOnce(fail(409, "GameFinished"));
    api.GET.mockResolvedValueOnce(ok(state(10, "finished")));
    render(<GameScreen gameId="g1" />);

    expect(await screen.findByText("Koniec sesji nauki")).toBeInTheDocument();
  });

  it("reports an unknown game without offering a retry", async () => {
    api.GET.mockResolvedValueOnce(fail(404, "GameNotFound"));
    render(<GameScreen gameId="nope" />);

    expect(await screen.findByText("Nie znaleziono tej gry.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Spróbuj ponownie" })).not.toBeInTheDocument();
  });

  it("keeps the selection and lets the player retry when sending the answer fails", async () => {
    const user = userEvent.setup();
    api.GET.mockResolvedValueOnce(ok(question(1)));
    api.POST.mockResolvedValueOnce(fail(500, "boom"));
    render(<GameScreen gameId="g1" />);

    await user.click(await screen.findByLabelText("Opcja C"));
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Nie udało się wysłać odpowiedzi");
    expect(screen.getByLabelText("Opcja C")).toBeChecked();
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeEnabled();
  });

  it("renders fenced code blocks from markdown", async () => {
    api.GET.mockResolvedValueOnce(
      ok({ ...question(1), body_md: "Co zwróci:\n\n```sql\nSELECT 1;\n```" }),
    );
    const { container } = render(<GameScreen gameId="g1" />);

    await screen.findByText("Co zwróci:");
    expect(container.querySelector("pre code.language-sql")).not.toBeNull();
  });
});
