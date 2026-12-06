// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Difficulty } from "./Difficulty";

afterEach(cleanup);

describe("Difficulty", () => {
  it("shows the level as text and as an accessible rating", () => {
    render(<Difficulty level={3} />);
    expect(screen.getByText("Trudność: średnia")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "3 z 5" })).toBeInTheDocument();
  });

  it.each([
    [1, "podstawowa"],
    [5, "ekspercka"],
  ])("labels level %i as %s", (level, label) => {
    render(<Difficulty level={level} />);
    expect(screen.getByText(`Trudność: ${label}`)).toBeInTheDocument();
  });

  it("clamps out-of-range values instead of breaking the layout", () => {
    render(<Difficulty level={9} />);
    expect(screen.getByRole("img", { name: "5 z 5" })).toBeInTheDocument();
  });
});
