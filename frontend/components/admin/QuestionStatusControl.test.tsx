// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { QuestionStatusControl } from "./QuestionStatusControl";

beforeEach(() => {
  api.POST.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

/** A request we resolve by hand, to observe the UI while the server has not answered yet. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

describe("QuestionStatusControl", () => {
  it("offers the moves that make sense for each status", () => {
    const { rerender } = render(<QuestionStatusControl questionId="q1" status="draft" />);
    expect(screen.getByRole("button", { name: "Zatwierdź" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wycofaj" })).toBeInTheDocument();

    rerender(<QuestionStatusControl questionId="q1" status="approved" />);
    expect(screen.queryByRole("button", { name: "Zatwierdź" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wycofaj" })).toBeInTheDocument();

    rerender(<QuestionStatusControl questionId="q1" status="retired" />);
    expect(screen.getByRole("button", { name: "Przywróć" })).toBeInTheDocument();
  });

  it("shows the new status immediately, before the server has answered", async () => {
    const user = userEvent.setup();
    const request = deferred<{ error: undefined }>();
    api.POST.mockReturnValueOnce(request.promise);
    render(<QuestionStatusControl questionId="q1" status="draft" />);

    await user.click(screen.getByRole("button", { name: "Zatwierdź" }));

    // The request is still in flight, yet the badge already says "zatwierdzone".
    expect(await screen.findByText("zatwierdzone")).toBeInTheDocument();
    expect(api.POST).toHaveBeenCalledWith("/api/admin/questions/{question_id}/status", {
      params: { path: { question_id: "q1" } },
      body: { status: "approved" },
    });
    expect(router.refresh).not.toHaveBeenCalled();

    request.resolve({ error: undefined });
    await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
  });

  it("rolls back and explains when the server refuses", async () => {
    const user = userEvent.setup();
    const request = deferred<{ error: { detail: string } }>();
    api.POST.mockReturnValueOnce(request.promise);
    render(<QuestionStatusControl questionId="q1" status="draft" />);

    await user.click(screen.getByRole("button", { name: "Zatwierdź" }));
    expect(await screen.findByText("zatwierdzone")).toBeInTheDocument();

    request.resolve({ error: { detail: "MissingTranslation" } });

    expect(await screen.findByRole("alert")).toHaveTextContent("Brak tłumaczenia po polsku");
    // The optimistic value is discarded: the badge shows the real status again.
    expect(screen.getByText("szkic")).toBeInTheDocument();
    expect(screen.queryByText("zatwierdzone")).not.toBeInTheDocument();
    expect(router.refresh).not.toHaveBeenCalled();
  });

  it("blocks a second click while a change is in flight", async () => {
    const user = userEvent.setup();
    api.POST.mockReturnValueOnce(new Promise(() => {}));
    render(<QuestionStatusControl questionId="q1" status="approved" />);

    await user.click(screen.getByRole("button", { name: "Wycofaj" }));

    await waitFor(() => expect(screen.getByRole("button", { name: "Przywróć" })).toBeDisabled());
  });
});
