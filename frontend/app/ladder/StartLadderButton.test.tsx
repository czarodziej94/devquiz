// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

import { StartLadderButton } from "./StartLadderButton";

const props = { trackSlug: "t", categorySlug: "python", disabled: false, label: "Zacznij drabinkę" };

beforeEach(() => {
  api.POST.mockReset();
  router.push.mockReset();
});
afterEach(cleanup);

describe("StartLadderButton", () => {
  it("starts a ladder and opens it", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "g7" }, error: undefined });
    render(<StartLadderButton {...props} />);

    await user.click(screen.getByRole("button", { name: "Zacznij drabinkę" }));

    expect(api.POST).toHaveBeenCalledWith("/api/games", {
      body: { mode: "ladder", track_slug: "t", category_slug: "python" },
    });
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/ladder/g7"));
  });

  it("omits the category for a mixed ladder", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: { id: "g8" }, error: undefined });
    render(<StartLadderButton {...props} categorySlug={null} />);

    await user.click(screen.getByRole("button"));

    expect(api.POST).toHaveBeenCalledWith("/api/games", { body: { mode: "ladder", track_slug: "t" } });
  });

  it("offers to continue the running game instead of starting a second one", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({
      data: undefined,
      error: { detail: "ActiveLadderExists", game_id: "g-running" },
    });
    render(<StartLadderButton {...props} />);

    await user.click(screen.getByRole("button"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Masz już rozpoczętą grę");
    expect(screen.getByRole("link", { name: "Kontynuuj grę" })).toHaveAttribute(
      "href",
      "/ladder/g-running",
    );
    expect(router.push).not.toHaveBeenCalled();
  });

  it("sends a player without a nickname to choose one", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "NicknameRequired" } });
    render(<StartLadderButton {...props} />);

    await user.click(screen.getByRole("button"));

    expect(await screen.findByRole("link", { name: "Wybierz nick" })).toHaveAttribute("href", "/welcome");
  });
});
