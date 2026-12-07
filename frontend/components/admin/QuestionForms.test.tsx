// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminCategory, AdminQuestionDetail, AdminTranslation } from "@/lib/api/types";

const api = vi.hoisted(() => ({ PATCH: vi.fn(), PUT: vi.fn() }));
const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { QuestionMetaForm } from "./QuestionMetaForm";
import { TranslationForm } from "./TranslationForm";

const question: AdminQuestionDetail = {
  id: "q1",
  external_id: "py-0001",
  category: { id: "c1", slug: "python", name: "Python", track_slug: "python-fullstack" },
  difficulty: 2,
  correct_index: 1,
  time_limit_s: 30,
  status: "draft",
  source: "ai",
  source_url: "",
  open_reports: 0,
  translations: [],
};
const categories: AdminCategory[] = [
  { id: "c1", track_slug: "t", slug: "python", name: "Python", is_locked_by_default: false, unlock_points: null, questions: { draft: 0, approved: 0, retired: 0 } },
  { id: "c2", track_slug: "t", slug: "python-expert", name: "Python expert", is_locked_by_default: true, unlock_points: 2500, questions: { draft: 0, approved: 0, retired: 0 } },
];
const translation: AdminTranslation = {
  locale: "pl",
  body_md: "Treść",
  options: ["Alfa", "Beta", "Gamma", "Delta"],
  explanation_md: "Wyjaśnienie",
};

beforeEach(() => {
  api.PATCH.mockReset();
  api.PUT.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

describe("QuestionMetaForm", () => {
  const renderForm = () =>
    render(<QuestionMetaForm question={question} categories={categories} optionTexts={translation.options} />);

  it("sends every field, parsed to numbers, and refreshes the page", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: {}, error: undefined });
    renderForm();

    await user.selectOptions(screen.getByLabelText("Kategoria"), "c2");
    await user.clear(screen.getByLabelText(/Trudność/));
    await user.type(screen.getByLabelText(/Trudność/), "5");
    await user.selectOptions(screen.getByLabelText("Poprawna odpowiedź"), "3");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(api.PATCH).toHaveBeenCalledWith("/api/admin/questions/{question_id}", {
      params: { path: { question_id: "q1" } },
      body: { category_id: "c2", difficulty: 5, correct_index: 3, time_limit_s: 30, source_url: "" },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Zapisano.");
    expect(router.refresh).toHaveBeenCalledTimes(1);
  });

  it("shows what A-D mean in the correct-answer list", () => {
    renderForm();
    expect(screen.getByRole("option", { name: "B: Beta" })).toBeInTheDocument();
  });

  it("rejects an invalid value without calling the API", async () => {
    const user = userEvent.setup();
    renderForm();

    await user.clear(screen.getByLabelText(/Limit czasu/));
    await user.type(screen.getByLabelText(/Limit czasu/), "90");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Limit czasu");
    expect(api.PATCH).not.toHaveBeenCalled();
  });

  it("forgets 'Zapisano.' as soon as the form is edited again", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: {}, error: undefined });
    renderForm();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(await screen.findByRole("status")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Źródło (adres)"), "h");

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("reports a refusal from the server and stays usable", async () => {
    const user = userEvent.setup();
    api.PATCH.mockResolvedValueOnce({ data: undefined, error: { detail: "CategoryNotFound" } });
    renderForm();

    await user.click(screen.getByRole("button", { name: "Zapisz" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("kategoria już nie istnieje");
    expect(screen.getByRole("button", { name: "Zapisz" })).toBeEnabled();
    expect(router.refresh).not.toHaveBeenCalled();
  });
});

describe("TranslationForm", () => {
  const renderForm = (approved = false) =>
    render(<TranslationForm questionId="q1" translation={translation} approved={approved} />);

  it("saves the trimmed text of the right locale", async () => {
    const user = userEvent.setup();
    api.PUT.mockResolvedValueOnce({ data: {}, error: undefined });
    renderForm();

    await user.clear(screen.getByLabelText("Opcja A"));
    await user.type(screen.getByLabelText("Opcja A"), "  Nowa opcja  ");
    await user.click(screen.getByRole("button", { name: "Zapisz treść" }));

    expect(api.PUT).toHaveBeenCalledWith(
      "/api/admin/questions/{question_id}/translations/{locale}",
      {
        params: { path: { question_id: "q1", locale: "pl" } },
        body: {
          body_md: "Treść",
          options: ["Nowa opcja", "Beta", "Gamma", "Delta"],
          explanation_md: "Wyjaśnienie",
        },
      },
    );
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  });

  it("will not send two identical options", async () => {
    const user = userEvent.setup();
    renderForm();

    await user.clear(screen.getByLabelText("Opcja B"));
    await user.type(screen.getByLabelText("Opcja B"), "Alfa");
    await user.click(screen.getByRole("button", { name: "Zapisz treść" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Opcje muszą być różne");
    expect(api.PUT).not.toHaveBeenCalled();
  });

  it("names an emptied option", async () => {
    const user = userEvent.setup();
    renderForm();

    await user.clear(screen.getByLabelText("Opcja D"));
    await user.click(screen.getByRole("button", { name: "Zapisz treść" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Opcja D jest pusta.");
  });

  it("warns that edits to an approved question go live at once", () => {
    renderForm(true);
    expect(screen.getByText(/od razu widoczne dla graczy/)).toBeInTheDocument();
  });

  it("previews the markdown, including code, on demand", async () => {
    const user = userEvent.setup();
    renderForm();
    expect(screen.queryByLabelText("Podgląd")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Pokaż podgląd" }));

    expect(screen.getByLabelText("Podgląd")).toHaveTextContent("Treść");
    expect(screen.getByLabelText("Podgląd")).toHaveTextContent("Delta");
  });
});
