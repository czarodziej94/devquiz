import { describe, expect, it } from "vitest";
import { parseReportFilters, reportsHref } from "./adminReports";

const QUESTION = "3f2b8c1e-9d4a-4e6b-8a1c-0d5e7f9a2b3c";

describe("parseReportFilters", () => {
  it("shows open reports by default", () => {
    expect(parseReportFilters({})).toEqual({ status: "open", offset: 0 });
  });

  it("reads a valid status, question and offset", () => {
    expect(parseReportFilters({ status: "dismissed", question: QUESTION, offset: "50" })).toEqual({
      status: "dismissed",
      question: QUESTION,
      offset: 50,
    });
  });

  it("falls back for invalid input instead of passing it to the API", () => {
    expect(parseReportFilters({ status: "all", question: "x", offset: "-1" })).toEqual({
      status: "open",
      offset: 0,
    });
  });
});

describe("reportsHref", () => {
  it("round-trips", () => {
    const filters = { status: "resolved" as const, question: QUESTION, offset: 100 };
    const url = new URL(reportsHref(filters), "http://x");
    expect(parseReportFilters(Object.fromEntries(url.searchParams))).toEqual(filters);
  });
});
