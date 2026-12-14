import type { NextConfig } from "next";

// Two ways to run the app:
// - `npm run dev` / `next start` (local and docker compose): the browser talks to one origin, and /api is proxied to
//   the harness (HARNESS_URL). The TrueForge session is embedded from NEXT_PUBLIC_TRUEFORGE_URL.
// - STATIC_EXPORT=1 `next build` (AWS): plain files in out/, served from S3 through CloudFront, which also routes /api
//   to the harness and TrueForge's pages to TrueForge on the same address (deploy/aws/README.md).
const HARNESS_URL = process.env.HARNESS_URL ?? "http://localhost:8765";
const STATIC = process.env.STATIC_EXPORT === "1";

const config: NextConfig = {
  agentRules: false,
  experimental: { agentUpgrade: false },
  ...(STATIC
    ? { output: "export", trailingSlash: true, images: { unoptimized: true } }
    : {
        output: "standalone",
        async rewrites() {
          return [{ source: "/api/:path*", destination: `${HARNESS_URL}/api/:path*` }];
        },
      }),
};

export default config;
