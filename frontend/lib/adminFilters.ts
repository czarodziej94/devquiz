import type { QuestionStatus } from "@/lib/api/types";

export const PAGE_SIZE = 50;
export const STATUSES: QuestionStatus[] = ["draft", "approved", "retired"];
export const STATUS_LABELS: Record<QuestionStatus, string> = {
  draft: "szkic",
  approved: "zatwierdzone",
  retired: "wycofane",
};

export type QuestionFilters = {
  status?: QuestionStatus;
  category?: string;
  difficulty?: number;
  q?: string;
  withReports: boolean;
  offset: number;
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

type SearchParams = Record<string, string | string[] | undefined>;

/**
 * Search params come from the address bar, so they are untrusted: anything invalid is dropped
 * instead of being passed to the API (which would answer 422 and break the whole page).
 */
export function parseQuestionFilters(sp: SearchParams): QuestionFilters {
  const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const status = STATUSES.find((s) => s === one(sp.status));
  const category = one(sp.category);
  const difficulty = Number.parseInt(one(sp.difficulty) ?? "", 10);
  const q = one(sp.q)?.trim().slice(0, 100);
  const offset = Number.parseInt(one(sp.offset) ?? "0", 10);
  return {
    ...(status ? { status } : {}),
    ...(category && UUID.test(category) ? { category } : {}),
    ...(difficulty >= 1 && difficulty <= 5 ? { difficulty } : {}),
    ...(q ? { q } : {}),
    withReports: one(sp.reports) === "1",
    offset: Number.isFinite(offset) && offset > 0 ? offset : 0,
  };
}

export function questionsHref(filters: QuestionFilters): string {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.category) params.set("category", filters.category);
  if (filters.difficulty) params.set("difficulty", String(filters.difficulty));
  if (filters.q) params.set("q", filters.q);
  if (filters.withReports) params.set("reports", "1");
  if (filters.offset > 0) params.set("offset", String(filters.offset));
  const query = params.toString();
  return query ? `/admin/questions?${query}` : "/admin/questions";
}
