// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));

import { ResetNicknameForm } from "./ResetNicknameForm";

beforeEach(() => api.POST.mockReset());
afterEach(cleanup);

async function submit(nick: string) {
  const user = userEvent.setup();
  render(<ResetNicknameForm />);
  if (nick) await user.type(screen.getByLabelText("Nick do wyczyszczenia"), nick);
  await user.click(screen.getByRole("button", { name: "Wyczyść nick" }));
}

describe("ResetNicknameForm", () => {
  it("does not call the API for an empty nick", async () => {
    await submit("");
    expect(api.POST).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent("Podaj nick.");
  });

  it("sends the nick and reports success", async () => {
    api.POST.mockResolvedValueOnce({ response: { ok: true, status: 204 } });
    await submit("Offender");
    expect(api.POST).toHaveBeenCalledWith("/api/admin/users/reset-nickname", {
      body: { display_name: "Offender" },
    });
    expect(await screen.findByRole("status")).toBeInTheDocument();
  });

  it("says so when nobody has that nick", async () => {
    api.POST.mockResolvedValueOnce({ response: { ok: false, status: 404 } });
    await submit("Ghost");
    expect(await screen.findByRole("alert")).toHaveTextContent("Nie ma gracza");
  });
});
