import { describe, expect, it } from "vitest";
import manifest from "./manifest";

describe("web app manifest", () => {
  const m = manifest();

  it("opens full screen from the home page", () => {
    expect(m.display).toBe("standalone");
    expect(m.start_url).toBe("/");
  });

  it("has the icon sizes Android and Chrome require, including a maskable one", () => {
    const icons = m.icons ?? [];
    expect(icons.some((i) => i.sizes === "192x192")).toBe(true);
    expect(icons.some((i) => i.sizes === "512x512" && i.purpose === "maskable")).toBe(true);
  });
});
