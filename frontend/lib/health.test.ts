import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchHealth } from "@/lib/health";

function stubFetch(impl: () => Promise<Response>) {
  const mock = vi.fn<typeof fetch>(impl);
  vi.stubGlobal("fetch", mock);
  return mock;
}

describe("fetchHealth", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("returns the parsed body on a 200 response", async () => {
    const body = { status: "ok", db: "ok" };
    stubFetch(async () => new Response(JSON.stringify(body), { status: 200 }));

    expect(await fetchHealth()).toEqual(body);
  });

  it("returns null and logs the status on a non-OK response", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    stubFetch(async () => new Response("secret internal details", { status: 500 }));

    expect(await fetchHealth()).toBeNull();
    expect(errorSpy).toHaveBeenCalledOnce();
    const message = String(errorSpy.mock.calls[0][0]);
    expect(message).toContain("500");
    expect(message).not.toContain("secret internal details");
  });

  it("returns null and logs the reason when fetch throws an Error", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    stubFetch(async () => {
      throw new Error("connection refused");
    });

    expect(await fetchHealth()).toBeNull();
    expect(String(errorSpy.mock.calls[0][0])).toContain("connection refused");
  });

  it("returns null when fetch rejects with a non-Error value", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    stubFetch(() => Promise.reject("boom"));

    expect(await fetchHealth()).toBeNull();
    expect(String(errorSpy.mock.calls[0][0])).toContain("boom");
  });

  it("uses API_INTERNAL_URL when set", async () => {
    vi.stubEnv("API_INTERNAL_URL", "http://api:8000");
    const fetchMock = stubFetch(
      async () => new Response(JSON.stringify({ status: "ok", db: "ok" })),
    );

    await fetchHealth();

    expect(fetchMock.mock.calls[0][0]).toBe("http://api:8000/api/health");
  });

  it("falls back to localhost when API_INTERNAL_URL is unset", async () => {
    vi.stubEnv("API_INTERNAL_URL", undefined);
    const fetchMock = stubFetch(
      async () => new Response(JSON.stringify({ status: "ok", db: "ok" })),
    );

    await fetchHealth();

    expect(fetchMock.mock.calls[0][0]).toBe("http://localhost:8000/api/health");
  });
});
