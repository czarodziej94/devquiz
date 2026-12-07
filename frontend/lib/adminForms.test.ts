import { describe, expect, it } from "vitest";
import { parseInteger, validateMeta, validateTranslation } from "./adminForms";

const meta = { difficulty: "3", correctIndex: "1", timeLimit: "45", sourceUrl: "" };
const translation = {
  body: "Co to robi?",
  options: ["a", "b", "c", "d"],
  explanation: "Bo tak.",
};

describe("parseInteger", () => {
  it.each([
    ["5", 5],
    [" 12 ", 12],
    ["-3", -3],
  ])("parses %j", (input, expected) => expect(parseInteger(input)).toBe(expected));

  it.each(["", "  ", "3.5", "3abc", "abc", "1e3"])("rejects %j", (input) =>
    expect(parseInteger(input)).toBeNull(),
  );
});

describe("validateMeta", () => {
  it("accepts a valid form", () => expect(validateMeta(meta)).toBeNull());

  it.each(["0", "6", "", "2.5", "x"])("rejects difficulty %j", (difficulty) =>
    expect(validateMeta({ ...meta, difficulty })).toContain("Trudność"),
  );

  it.each(["", "4", "-1"])("rejects correct answer %j", (correctIndex) =>
    expect(validateMeta({ ...meta, correctIndex })).toContain("poprawną odpowiedź"),
  );

  it.each(["29", "61", "", "abc"])("rejects time limit %j", (timeLimit) =>
    expect(validateMeta({ ...meta, timeLimit })).toContain("Limit czasu"),
  );

  it("accepts the boundaries of every range", () => {
    expect(validateMeta({ ...meta, difficulty: "1", correctIndex: "0", timeLimit: "30" })).toBeNull();
    expect(validateMeta({ ...meta, difficulty: "5", correctIndex: "3", timeLimit: "60" })).toBeNull();
  });

  it("limits the source address", () => {
    expect(validateMeta({ ...meta, sourceUrl: "x".repeat(2001) })).toContain("za długi");
  });
});

describe("validateTranslation", () => {
  it("accepts a valid translation", () => expect(validateTranslation(translation)).toBeNull());

  it("requires a body and an explanation", () => {
    expect(validateTranslation({ ...translation, body: "  " })).toContain("Treść");
    expect(validateTranslation({ ...translation, explanation: "" })).toContain("Wyjaśnienie");
  });

  it("names the empty option", () => {
    expect(validateTranslation({ ...translation, options: ["a", "b", "  ", "d"] })).toBe(
      "Opcja C jest pusta.",
    );
  });

  it("rejects duplicate options, ignoring surrounding spaces like the API", () => {
    expect(validateTranslation({ ...translation, options: ["a", "b", "c", " a "] })).toBe(
      "Opcje muszą być różne.",
    );
  });

  it("rejects the wrong number of options", () => {
    expect(validateTranslation({ ...translation, options: ["a", "b", "c"] })).toContain("4 opcje");
  });
});
