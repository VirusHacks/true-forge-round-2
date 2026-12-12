import type { NextConfig } from "next";

// The browser talks to one origin for our data: the harness API, proxied under /api.
// The TrueForge session is embedded from NEXT_PUBLIC_TRUEFORGE_URL (default http://localhost:8790).
const HARNESS_URL = process.env.HARNESS_URL ?? "http://localhost:8765";

const config: NextConfig = {
  agentRules: false,
  experimental: { agentUpgrade: false },
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${HARNESS_URL}/api/:path*` }];
  },
};

export default config;
