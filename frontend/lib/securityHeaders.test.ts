import { describe, expect, it } from "vitest";
import { CONTENT_SECURITY_POLICY, securityHeaders } from "./securityHeaders";

const byKey = Object.fromEntries(securityHeaders.map((h) => [h.key, h.value]));

describe("securityHeaders", () => {
  it("forbids framing the site, in both the modern and the legacy header", () => {
    expect(CONTENT_SECURITY_POLICY).toContain("frame-ancestors 'none'");
    expect(byKey["X-Frame-Options"]).toBe("DENY");
  });

  it("sets the usual hardening headers", () => {
    expect(byKey["X-Content-Type-Options"]).toBe("nosniff");
    expect(byKey["Referrer-Policy"]).toBeDefined();
    expect(byKey["Strict-Transport-Security"]).toMatch(/max-age=\d+/);
  });

  it("does not restrict scripts: that would need a nonce and is a separate decision", () => {
    expect(CONTENT_SECURITY_POLICY).not.toContain("script-src");
  });
});
