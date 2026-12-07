import { describe, expect, it } from "vitest";
import { MAX_COMMENT_LENGTH, REASONS, validateReport } from "./reportForm";

describe("validateReport", () => {
  it("needs a reason", () => {
    expect(validateReport("", "")).toBe("Wybierz powód zgłoszenia.");
  });

  it("accepts a reason without a comment", () => {
    expect(validateReport("typo", "")).toBeNull();
  });

  it("requires an explanation for 'other', ignoring whitespace", () => {
    expect(validateReport("other", "   ")).toBe("Opisz, co jest nie tak.");
    expect(validateReport("other", "Opcja B też jest poprawna")).toBeNull();
  });

  it("limits the comment length after trimming, like the API", () => {
    expect(validateReport("typo", "x".repeat(MAX_COMMENT_LENGTH))).toBeNull();
    expect(validateReport("typo", `  ${"x".repeat(MAX_COMMENT_LENGTH)}  `)).toBeNull();
    expect(validateReport("typo", "x".repeat(MAX_COMMENT_LENGTH + 1))).toContain("za długi");
  });
});

describe("REASONS", () => {
  it("lists every reason exactly once", () => {
    expect(new Set(REASONS.map((r) => r.value)).size).toBe(REASONS.length);
    expect(REASONS.map((r) => r.value)).toContain("other");
  });
});
