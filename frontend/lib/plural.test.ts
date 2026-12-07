import { describe, expect, it } from "vitest";
import { pluralForm } from "./plural";

describe("pluralForm", () => {
  it.each([
    [0, "pytań"],
    [1, "pytanie"],
    [2, "pytania"],
    [5, "pytań"],
    [12, "pytań"],
    [22, "pytania"],
    [112, "pytań"],
  ])("%i -> %s", (n, expected) => {
    expect(pluralForm(n, "pytanie", "pytania", "pytań")).toBe(expected);
  });
});
