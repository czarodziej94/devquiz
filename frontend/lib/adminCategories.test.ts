import { describe, expect, it } from "vitest";
import { validateCategory, validateNewCategory } from "./adminCategories";

const open = { name: "Python", locked: false, unlockPoints: "" };
const expert = { name: "Python expert", locked: true, unlockPoints: "2500" };

describe("validateCategory", () => {
  it("accepts an open category and a locked one with a threshold", () => {
    expect(validateCategory(open)).toBeNull();
    expect(validateCategory(expert)).toBeNull();
  });

  it("accepts a locked category that points cannot unlock (no threshold)", () => {
    expect(validateCategory({ ...expert, unlockPoints: "" })).toBeNull();
  });

  it("requires a name", () => {
    expect(validateCategory({ ...open, name: "  " })).toContain("Nazwa");
  });

  it.each(["0", "-5", "2.5", "abc"])("rejects threshold %j", (unlockPoints) => {
    expect(validateCategory({ ...expert, unlockPoints })).toContain("Próg");
  });

  it("rejects a threshold on an open category, like the API", () => {
    expect(validateCategory({ ...open, unlockPoints: "2500" })).toContain("zablokowanej");
  });
});

describe("validateNewCategory", () => {
  const fresh = { ...expert, slug: "python-expert", track: "python-fullstack" };

  it("accepts a valid new category", () => expect(validateNewCategory(fresh)).toBeNull());

  it("needs a track", () => expect(validateNewCategory({ ...fresh, track: "" })).toContain("ścieżkę"));

  it.each(["Python Expert", "UPPER", "-x", "x-", "x--y", "x_y", ""])("rejects slug %j", (slug) => {
    expect(validateNewCategory({ ...fresh, slug })).toContain("Slug");
  });

  it("limits the slug to 64 characters", () => {
    expect(validateNewCategory({ ...fresh, slug: "a".repeat(65) })).toContain("Slug");
    expect(validateNewCategory({ ...fresh, slug: "a".repeat(64) })).toBeNull();
  });
});
