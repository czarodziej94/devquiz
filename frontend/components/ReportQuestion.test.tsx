// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));

import { ReportQuestion } from "./ReportQuestion";

beforeEach(() => api.POST.mockReset());
afterEach(cleanup);

async function open(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Zgłoś błąd w pytaniu" }));
}

describe("ReportQuestion", () => {
  it("stays closed until asked", () => {
    render(<ReportQuestion questionId="q1" />);
    expect(screen.queryByLabelText("Co jest nie tak?")).not.toBeInTheDocument();
  });

  it("sends the reason and a trimmed comment, then thanks the player", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "r1", status: "open" }, error: undefined });
    render(<ReportQuestion questionId="q1" />);
    await open(user);

    await user.selectOptions(screen.getByLabelText("Co jest nie tak?"), "typo");
    await user.type(screen.getByLabelText(/Komentarz/), "  Brakuje przecinka  ");
    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));

    expect(api.POST).toHaveBeenCalledWith("/api/questions/{question_id}/report", {
      params: { path: { question_id: "q1" } },
      body: { reason: "typo", comment: "Brakuje przecinka" },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("zgłoszenie zostało wysłane");
  });

  it("sends no comment at all when the field is left blank", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "r1", status: "open" }, error: undefined });
    render(<ReportQuestion questionId="q1" />);
    await open(user);

    await user.selectOptions(screen.getByLabelText("Co jest nie tak?"), "outdated");
    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));

    expect(api.POST).toHaveBeenCalledWith(
      "/api/questions/{question_id}/report",
      expect.objectContaining({ body: { reason: "outdated", comment: null } }),
    );
  });

  it("validates before calling the API: no reason, and 'other' without a comment", async () => {
    const user = userEvent.setup();
    render(<ReportQuestion questionId="q1" />);
    await open(user);

    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wybierz powód");

    await user.selectOptions(screen.getByLabelText("Co jest nie tak?"), "other");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument(); // editing clears the message
    expect(screen.getByLabelText(/Komentarz \(wymagany\)/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Opisz, co jest nie tak");

    expect(api.POST).not.toHaveBeenCalled();
  });

  it("treats an already open report as a friendly outcome, not an error", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "ReportAlreadyOpen" } });
    render(<ReportQuestion questionId="q1" />);
    await open(user);

    await user.selectOptions(screen.getByLabelText("Co jest nie tak?"), "typo");
    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Już zgłosiłeś");
  });

  it("asks anonymous players to log in and keeps what they typed", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "NotAuthenticated" } });
    render(<ReportQuestion questionId="q1" />);
    await open(user);

    await user.selectOptions(screen.getByLabelText("Co jest nie tak?"), "typo");
    await user.type(screen.getByLabelText(/Komentarz/), "Literówka");
    await user.click(screen.getByRole("button", { name: "Wyślij zgłoszenie" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Zaloguj się");
    expect(screen.getByLabelText(/Komentarz/)).toHaveValue("Literówka");
    expect(screen.getByRole("button", { name: "Wyślij zgłoszenie" })).toBeEnabled();
  });

  it("can be cancelled", async () => {
    const user = userEvent.setup();
    render(<ReportQuestion questionId="q1" />);
    await open(user);

    await user.click(screen.getByRole("button", { name: "Anuluj" }));

    expect(screen.getByRole("button", { name: "Zgłoś błąd w pytaniu" })).toBeInTheDocument();
  });
});
