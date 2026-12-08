// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ DELETE: vi.fn() }));
const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { DeleteAccountButton } from "./DeleteAccountButton";

beforeEach(() => {
  api.DELETE.mockReset();
  router.push.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

describe("DeleteAccountButton", () => {
  it("does not call the API until the user confirms", async () => {
    const user = userEvent.setup();
    render(<DeleteAccountButton />);

    await user.click(screen.getByRole("button", { name: "Usuń konto" }));

    expect(api.DELETE).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });

  it("can be cancelled", async () => {
    const user = userEvent.setup();
    render(<DeleteAccountButton />);

    await user.click(screen.getByRole("button", { name: "Usuń konto" }));
    await user.click(screen.getByRole("button", { name: "Anuluj" }));

    expect(api.DELETE).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Usuń konto" })).toBeInTheDocument();
  });

  it("deletes, goes home and refreshes server components", async () => {
    const user = userEvent.setup();
    api.DELETE.mockResolvedValueOnce({ response: { ok: true } });
    render(<DeleteAccountButton />);

    await user.click(screen.getByRole("button", { name: "Usuń konto" }));
    await user.click(screen.getByRole("button", { name: "Tak, usuń konto" }));

    expect(api.DELETE).toHaveBeenCalledWith("/api/me");
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/"));
    expect(router.refresh).toHaveBeenCalled();
  });

  it("shows an error and stays when the API refuses", async () => {
    const user = userEvent.setup();
    api.DELETE.mockResolvedValueOnce({ response: { ok: false } });
    render(<DeleteAccountButton />);

    await user.click(screen.getByRole("button", { name: "Usuń konto" }));
    await user.click(screen.getByRole("button", { name: "Tak, usuń konto" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Nie udało się usunąć konta");
    expect(router.push).not.toHaveBeenCalled();
  });
});
