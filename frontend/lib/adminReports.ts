export const REPORT_PAGE_SIZE = 50;
export const REPORT_STATUSES = ["open", "resolved", "dismissed"] as const;
export type ReportStatusFilter = (typeof REPORT_STATUSES)[number];

export const REPORT_STATUS_LABELS: Record<ReportStatusFilter, string> = {
  open: "otwarte",
  resolved: "rozpatrzone",
  dismissed: "odrzucone",
};

export type ReportFilters = { status: ReportStatusFilter; question?: string; offset: number };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Address-bar input is untrusted: invalid values fall back to defaults instead of failing. */
export function parseReportFilters(sp: Record<string, string | string[] | undefined>): ReportFilters {
  const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const status = REPORT_STATUSES.find((s) => s === one(sp.status)) ?? "open";
  const question = one(sp.question);
  const offset = Number.parseInt(one(sp.offset) ?? "0", 10);
  return {
    status,
    ...(question && UUID.test(question) ? { question } : {}),
    offset: Number.isFinite(offset) && offset > 0 ? offset : 0,
  };
}

export function reportsHref(filters: ReportFilters): string {
  const params = new URLSearchParams({ status: filters.status });
  if (filters.question) params.set("question", filters.question);
  if (filters.offset > 0) params.set("offset", String(filters.offset));
  return `/admin/reports?${params}`;
}
