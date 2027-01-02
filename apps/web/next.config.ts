import type { NextConfig } from "next";

const apiProxyTarget = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Keep the repo's single root AGENTS.md as the only agent instruction file.
  agentRules: false,
  experimental: {
    agentUpgrade: false,
  },
  async headers() {
    return [
      {
        source: "/staff/accept-invite",
        headers: [{ key: "Referrer-Policy", value: "origin" }],
      },
      {
        source: "/staff/reset-password",
        headers: [{ key: "Referrer-Policy", value: "origin" }],
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiProxyTarget}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
