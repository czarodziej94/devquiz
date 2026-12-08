// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DailyQuestion as DailyQuestionData } from "@/lib/api/types";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));

import { DailyQuestion } from "./DailyQuestion";

const question: DailyQuestionData = {
  date: "2026-12-10",
  question_id: "q-1",
  category_name: "Python",
  difficulty: 2,
  body_md: "Ile to 1+1?",
  options: ["1", "2", "3", "4"],
};

beforeEach(() => api.POST.mockReset());
afterEach(cleanup);

async function answerWith(optionLabel: string) {
  const user = userEvent.setup();
  render(<DailyQuestion question={question} />);
  await user.click(screen.getByLabelText(optionLabel));
  await user.click(screen.getByRole("button", { name: "Sprawdź" }));
}

describe("DailyQuestion", () => {
  it("cannot be submitted before an option is chosen", () => {
    render(<DailyQuestion question={question} />);
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeDisabled();
  });

  it("sends the displayed index and shows the verdict with the explanation", async () => {
    api.POST.mockResolvedValueOnce({
      data: { is_correct: true, correct_index: 1, explanation_md: "Bo dwa." },
    });
    await answerWith("2");

    expect(api.POST).toHaveBeenCalledWith("/api/daily-question/answer", {
      body: { question_id: "q-1", chosen_index: 1 },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Dobrze!");
    expect(screen.getByRole("status")).toHaveTextContent("Bo dwa.");
  });

  it("tells the player when the answer is wrong", async () => {
    api.POST.mockResolvedValueOnce({
      data: { is_correct: false, correct_index: 1, explanation_md: "Bo dwa." },
    });
    await answerWith("3");

    expect(await screen.findByRole("status")).toHaveTextContent("nie ta odpowiedź");
  });

  it("asks for a refresh when the day rolled over", async () => {
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "DailyQuestionExpired" } });
    await answerWith("2");

    expect(await screen.findByRole("alert")).toHaveTextContent("Odśwież stronę");
  });

  it("keeps the answer form usable after a network error", async () => {
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "x" } });
    await answerWith("2");

    expect(await screen.findByRole("alert")).toHaveTextContent("Spróbuj ponownie");
    expect(screen.getByRole("button", { name: "Sprawdź" })).toBeEnabled();
  });
});
