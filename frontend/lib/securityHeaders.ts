// Headers added to every response of the web service.
//
// The CSP is deliberately partial. A full `script-src` needs a per-request nonce that Next.js
// injects into its inline bootstrap scripts, which interacts with `cacheComponents` (static
// shells cannot carry a per-request nonce). What is enforced here does not touch scripts:
// no framing (clickjacking on /admin), no <base> hijacking, forms post only to ourselves.
// React escapes output and Markdown is rendered without raw HTML, so script injection is
// already closed at the source; a strict script-src is defence in depth for later.
export const CONTENT_SECURITY_POLICY = [
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

export const securityHeaders = [
  { key: "Content-Security-Policy", value: CONTENT_SECURITY_POLICY },
  // HTTPS only (Cloud Run terminates TLS). No includeSubDomains/preload: the domain is not ours yet.
  { key: "Strict-Transport-Security", value: "max-age=63072000" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Older browsers ignore frame-ancestors; this is the same rule for them.
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];
