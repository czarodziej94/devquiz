// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ PATCH: vi.fn() }));
const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { NicknameForm } from "./NicknameForm";

beforeEach(() => {
  api.PATCH.mockReset();
  router.push.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

describe("NicknameForm", () => {
  it("saves the nick, redirects and refreshes server components", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: { display_name: "Ola" }, error: undefined });
    render(<NicknameForm redirectTo="/profile" />);

    await user.type(screen.getByLabelText(/Nick/), "Ola");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(api.PATCH).toHaveBeenCalledWith("/api/me", { body: { display_name: "Ola" } });
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/profile"));
    expect(router.refresh).toHaveBeenCalled();
  });

  it("shows a message when the nick is taken and does not navigate", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: undefined, error: { detail: "NicknameTaken" } });
    render(<NicknameForm redirectTo="/profile" />);

    await user.type(screen.getByLabelText(/Nick/), "Ola");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Ten nick jest już zajęty.");
    expect(router.push).not.toHaveBeenCalled();
  });

  it("shows the format hint for an invalid nick", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: undefined, error: { detail: "InvalidNickname" } });
    render(<NicknameForm />);

    await user.type(screen.getByLabelText(/Nick/), "a b");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("3–20 znaków");
  });
});
