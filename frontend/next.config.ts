import type { NextConfig } from "next";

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
  cacheComponents: true,
  partialPrefetching: true,
};

export default nextConfig;
