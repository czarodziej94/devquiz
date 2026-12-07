// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminCategory } from "@/lib/api/types";

const api = vi.hoisted(() => ({ PATCH: vi.fn(), POST: vi.fn() }));
const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { CategoryCreateForm } from "./CategoryCreateForm";
import { CategoryRow } from "./CategoryRow";

const category: AdminCategory = {
  id: "c1",
  track_slug: "python-fullstack",
  slug: "python-expert",
  name: "Python expert",
  is_locked_by_default: true,
  unlock_points: 2500,
  questions: { draft: 2, approved: 30, retired: 1 },
};

beforeEach(() => {
  api.PATCH.mockReset();
  api.POST.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

function renderRow() {
  return render(
    <table>
      <tbody>
        <CategoryRow category={category} />
      </tbody>
    </table>,
  );
}

describe("CategoryRow", () => {
  it("shows the counts and keeps Save disabled until something changes", () => {
    renderRow();
    expect(screen.getByText("30 / 2 / 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zapisz" })).toBeDisabled();
  });

  it("changes the threshold", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: {}, error: undefined });
    renderRow();

    await user.clear(screen.getByLabelText("Próg punktów: python-expert"));
    await user.type(screen.getByLabelText("Próg punktów: python-expert"), "3000");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(api.PATCH).toHaveBeenCalledWith("/api/admin/categories/{category_id}", {
      params: { path: { category_id: "c1" } },
      body: { name: "Python expert", is_locked_by_default: true, unlock_points: 3000 },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Zapisano.");
    expect(router.refresh).toHaveBeenCalledTimes(1);
  });

  it("sends an explicit null to remove the threshold", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: {}, error: undefined });
    renderRow();

    await user.clear(screen.getByLabelText("Próg punktów: python-expert"));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(api.PATCH).toHaveBeenCalledWith(
      "/api/admin/categories/{category_id}",
      expect.objectContaining({ body: expect.objectContaining({ unlock_points: null }) }),
    );
  });

  it("refuses a bad threshold without calling the API", async () => {
    const user = userEvent.setup();
    renderRow();

    await user.clear(screen.getByLabelText("Próg punktów: python-expert"));
    await user.type(screen.getByLabelText("Próg punktów: python-expert"), "0");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Próg");
    expect(api.PATCH).not.toHaveBeenCalled();
  });

  it("disables the threshold field once the category is unlocked for everyone", async () => {
    const user = userEvent.setup();
    renderRow();

    await user.click(screen.getByLabelText("zablokowana"));

    expect(screen.getByLabelText("Próg punktów: python-expert")).toBeDisabled();
  });

  it("saves with the Enter key from a field", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: {}, error: undefined });
    renderRow();

    await user.type(screen.getByLabelText("Nazwa: python-expert"), "!{Enter}");

    expect(api.PATCH).toHaveBeenCalledTimes(1);
  });
});

describe("CategoryCreateForm", () => {
  const tracks = [{ slug: "python-fullstack", name: "Python Fullstack" }];

  it("creates a locked category with a threshold", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: {}, error: undefined });
    render(<CategoryCreateForm tracks={tracks} />);

    await user.type(screen.getByLabelText("Slug"), "python-expert");
    await user.type(screen.getByLabelText("Nazwa"), "Python expert");
    await user.type(screen.getByLabelText("Próg punktów trwałych"), "2500");
    await user.click(screen.getByRole("button", { name: "Utwórz kategorię" }));

    expect(api.POST).toHaveBeenCalledWith("/api/admin/categories", {
      body: {
        track_slug: "python-fullstack",
        slug: "python-expert",
        name: "Python expert",
        is_locked_by_default: true,
        unlock_points: 2500,
      },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Zapisano.");
    expect(screen.getByLabelText("Slug")).toHaveValue(""); // ready for the next one
  });

  it("rejects a malformed slug before calling the API", async () => {
    const user = userEvent.setup();
    render(<CategoryCreateForm tracks={tracks} />);

    await user.type(screen.getByLabelText("Slug"), "Python Expert");
    await user.type(screen.getByLabelText("Nazwa"), "Python expert");
    await user.click(screen.getByRole("button", { name: "Utwórz kategorię" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Slug");
    expect(api.POST).not.toHaveBeenCalled();
  });

  it("says when the slug is already taken and keeps the input", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "SlugTaken" } });
    render(<CategoryCreateForm tracks={tracks} />);

    await user.type(screen.getByLabelText("Slug"), "python");
    await user.type(screen.getByLabelText("Nazwa"), "Python");
    await user.click(screen.getByRole("button", { name: "Utwórz kategorię" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("już istnieje");
    expect(screen.getByLabelText("Slug")).toHaveValue("python");
  });
});
