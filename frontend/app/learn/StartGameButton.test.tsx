// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { StartGameButton } from "./StartGameButton";

const props = { trackSlug: "python-fullstack", categorySlug: "python", disabled: false };

beforeEach(() => {
  api.POST.mockReset();
  router.push.mockReset();
});
afterEach(cleanup);

describe("StartGameButton", () => {
  it("starts a game and navigates to it", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "g1" }, error: undefined });
    render(<StartGameButton {...props} />);

    await user.click(screen.getByRole("button", { name: "Zacznij naukę" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games", {
      body: { mode: "learning", track_slug: "python-fullstack", category_slug: "python" },
    });
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/play/g1"));
  });

  it("is usable again once navigation is done (Next.js keeps hidden pages mounted)", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "g1" }, error: undefined });
    render(<StartGameButton {...props} />);

    await user.click(screen.getByRole("button", { name: "Zacznij naukę" }));

    // Regression: the button used to stay disabled forever, so "play again" did nothing.
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Zacznij naukę" })).toBeEnabled(),
    );
  });

  it("shows an error and stays usable when the API refuses", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "NotEnoughQuestions" } });
    render(<StartGameButton {...props} />);

    await user.click(screen.getByRole("button", { name: "Zacznij naukę" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("nie ma jeszcze dość pytań");
    expect(screen.getByRole("button", { name: "Zacznij naukę" })).toBeEnabled();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("says so when the category turns out to be locked", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "CategoryLocked" } });
    render(<StartGameButton {...props} />);

    await user.click(screen.getByRole("button", { name: "Zacznij naukę" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("zablokowana");
  });

  it("stays disabled for a category that cannot be played", () => {
    render(<StartGameButton {...props} disabled />);
    expect(screen.getByRole("button", { name: "Zacznij naukę" })).toBeDisabled();
  });
});
