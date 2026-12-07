import { describe, expect, it } from "vitest";
import { lockMessage, pointsLabel } from "./locks";

describe("pointsLabel", () => {
  it.each([
    [1, "1 punkt"],
    [2, "2 punkty"],
    [4, "4 punkty"],
    [5, "5 punktów"],
    [12, "12 punktów"],
    [22, "22 punkty"],
    [112, "112 punktów"],
    [0, "0 punktów"],
  ])("%i -> %s", (n, expected) => {
    expect(pointsLabel(n)).toBe(expected);
  });

  it("follows Polish digit grouping: four digits stay together, five get a space", () => {
    expect(pointsLabel(2500)).toBe("2500 punktów");
    expect(pointsLabel(12500).replace(/\s/g, " ")).toBe("12 500 punktów");
  });
});

describe("lockMessage", () => {
  it("says nothing about an open category", () => {
    expect(lockMessage({ locked: false, unlock_points: null }, 10)).toBeNull();
  });

  it("explains a category that points cannot unlock", () => {
    expect(lockMessage({ locked: true, unlock_points: null }, 10)).toBe(
      "Ta kategoria jest zablokowana.",
    );
  });

  it("shows how many points are missing", () => {
    const message = lockMessage({ locked: true, unlock_points: 2500 }, 1000);
    expect(message).toContain("brakuje 1");
    expect(message).toContain("1500 punktów");
  });

  it("asks a logged-out visitor to log in", () => {
    expect(lockMessage({ locked: true, unlock_points: 2500 }, null)).toContain("Zaloguj się");
  });
});
