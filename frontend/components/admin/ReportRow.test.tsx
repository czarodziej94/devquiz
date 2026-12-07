// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminReportItem } from "@/lib/api/types";

const api = vi.hoisted(() => ({ POST: vi.fn() }));
const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("@/lib/api/browser", () => ({ browserApi: api }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { ReportRow } from "./ReportRow";

const report: AdminReportItem = {
  id: "r1",
  question: {
    id: "q1",
    external_id: "py-0001",
    status: "approved",
    category_name: "Python",
    body_preview: "Co wypisze ten kod?",
  },
  reason: "wrong_answer",
  comment: "Opcja B też jest poprawna",
  status: "open",
  created_at: "2026-03-01T12:00:00Z",
  reporter: "ala",
};

function renderRow(item: AdminReportItem = report) {
  return render(
    <table>
      <tbody>
        <ReportRow report={item} />
      </tbody>
    </table>,
  );
}

beforeEach(() => {
  api.POST.mockReset();
  router.refresh.mockReset();
});
afterEach(cleanup);

describe("ReportRow", () => {
  it("shows the report with the reporter's nick and a link to the question", () => {
    renderRow();
    expect(screen.getByRole("link", { name: "py-0001" })).toHaveAttribute("href", "/admin/questions/q1");
    expect(screen.getByText("Poprawna odpowiedź jest błędna")).toBeInTheDocument();
    expect(screen.getByText("Opcja B też jest poprawna")).toBeInTheDocument();
    expect(screen.getByText("ala")).toBeInTheDocument();
  });

  it("marks the report handled immediately, then refreshes the list", async () => {
    const user = userEvent.setup();
    let resolve!: (value: unknown) => void;
    api.POST.mockReturnValueOnce(new Promise((r) => (resolve = r)));
    renderRow();

    await user.click(screen.getByRole("button", { name: "Rozpatrz" }));

    expect(await screen.findByText("rozpatrzone")).toBeInTheDocument(); // before the answer
    expect(screen.queryByRole("button", { name: "Odrzuć" })).not.toBeInTheDocument();
    expect(api.POST).toHaveBeenCalledWith("/api/admin/reports/{report_id}/status", {
      params: { path: { report_id: "r1" } },
      body: { status: "resolved" },
    });

    resolve({ error: undefined });
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  });

  it("rolls back when the server refuses", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "Boom" } });
    renderRow();

    await user.click(screen.getByRole("button", { name: "Odrzuć" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Nie udało się zapisać");
    expect(screen.getByRole("button", { name: "Rozpatrz" })).toBeEnabled();
  });

  it("says so when somebody else handled the report first, and re-reads the list", async () => {
    const user = userEvent.setup();
    api.POST.mockResolvedValueOnce({ data: undefined, error: { detail: "ReportNotOpen" } });
    renderRow();

    await user.click(screen.getByRole("button", { name: "Rozpatrz" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("już rozpatrzone");
    expect(router.refresh).toHaveBeenCalled();
  });

  it("offers no actions for a report that is already handled", () => {
    renderRow({ ...report, status: "dismissed" });
    expect(screen.getByText("odrzucone")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Rozpatrz" })).not.toBeInTheDocument();
  });

  it("copes with a deleted reporter account", () => {
    renderRow({ ...report, reporter: null });
    expect(screen.getByText("(usunięte konto)")).toBeInTheDocument();
  });
});
