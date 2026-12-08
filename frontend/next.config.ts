import type { NextConfig } from "next";

// This private assistant branch is not intended for search-engine indexing.
// Use static response headers rather than an edge middleware invocation.
const nextConfig: NextConfig = {
  ...(process.env.VERCEL ? {} : { output: "standalone" as const }),
  async headers() {
    return [{ source: "/:path*", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow, noarchive, nosnippet" }] }];
  },
};
export default nextConfig;
