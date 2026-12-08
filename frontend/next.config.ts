import type { NextConfig } from "next";
import { securityHeaders } from "./lib/securityHeaders";

const nextConfig: NextConfig = {
  // Minimal self-contained server for the Docker image (.next/standalone).
  output: "standalone",
  // Browser talks only to Next.js; /api/* is proxied to FastAPI (same-origin cookies, no CORS).
  // NOTE: evaluated at build time, so API_URL must be a build argument in the Docker image.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_URL ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
  // Do not advertise the framework in every response.
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  cacheComponents: true,
  partialPrefetching: true,
};

export default nextConfig;
