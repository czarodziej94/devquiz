import { describe, expect, it } from "vitest";
import { parseQuestionFilters, questionsHref } from "./adminFilters";

const CATEGORY = "3f2b8c1e-9d4a-4e6b-8a1c-0d5e7f9a2b3c";

describe("parseQuestionFilters", () => {
  it("reads valid filters", () => {
    expect(
      parseQuestionFilters({
        status: "draft",
        category: CATEGORY,
        difficulty: "3",
        q: "  async  ",
        reports: "1",
        offset: "100",
      }),
    ).toEqual({
      status: "draft",
      category: CATEGORY,
      difficulty: 3,
      q: "async",
      withReports: true,
      offset: 100,
    });
  });

  it("treats the empty fields of an unfiltered GET form as no filter", () => {
    expect(parseQuestionFilters({ status: "", category: "", difficulty: "", q: "" })).toEqual({
      withReports: false,
      offset: 0,
    });
  });

  it.each([
    [{ status: "approved'; drop table" }, "status"],
    [{ category: "not-a-uuid" }, "category"],
    [{ difficulty: "9" }, "difficulty"],
    [{ difficulty: "abc" }, "difficulty"],
  ])("drops invalid input %j", (sp, key) => {
    expect(parseQuestionFilters(sp)).not.toHaveProperty(key);
  });

  it("clamps a negative or broken offset to the first page", () => {
    expect(parseQuestionFilters({ offset: "-50" }).offset).toBe(0);
    expect(parseQuestionFilters({ offset: "x" }).offset).toBe(0);
  });

  it("ignores repeated parameters instead of guessing which one wins", () => {
    expect(parseQuestionFilters({ status: ["draft", "retired"] })).not.toHaveProperty("status");
  });

  it("cuts a very long search to the API's limit", () => {
    expect(parseQuestionFilters({ q: "x".repeat(500) }).q).toHaveLength(100);
  });
});

describe("questionsHref", () => {
  it("round-trips through the parser", () => {
    const filters = parseQuestionFilters({ status: "retired", q: "a b&c", reports: "1", offset: "50" });
    const url = new URL(questionsHref(filters), "http://x");
    expect(parseQuestionFilters(Object.fromEntries(url.searchParams))).toEqual(filters);
  });

  it("is the bare path without filters", () => {
    expect(questionsHref({ withReports: false, offset: 0 })).toBe("/admin/questions");
  });
});
