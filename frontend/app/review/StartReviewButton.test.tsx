// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { StartReviewButton } from "./StartReviewButton";

beforeEach(() => {
  api.POST.mockReset();
  router.push.mockReset();
});
afterEach(cleanup);

describe("StartReviewButton", () => {
  it("starts a review without a track or category and opens the game", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "r1" }, error: undefined });
    render(<StartReviewButton disabled={false} />);

    await user.click(screen.getByRole("button", { name: "Zacznij powtórkę" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games", { body: { mode: "review" } });
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/play/r1"));
  });

  it("explains it when nothing is due any more", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "NothingToReview" } });
    render(<StartReviewButton disabled={false} />);

    await user.click(screen.getByRole("button", { name: "Zacznij powtórkę" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Nie masz teraz pytań");
    expect(screen.getByRole("button", { name: "Zacznij powtórkę" })).toBeEnabled();
  });

  it("is disabled when nothing is due", () => {
    render(<StartReviewButton disabled />);
    expect(screen.getByRole("button", { name: "Zacznij powtórkę" })).toBeDisabled();
  });
});
