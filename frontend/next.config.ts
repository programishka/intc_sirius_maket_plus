import type { NextConfig } from "next";

const config: NextConfig = {
  allowedDevOrigins: ["127.0.0.1", "[::1]"],
  devIndicators: false,
  turbopack: { root: process.cwd() },
  async rewrites() {
    const backend = process.env.DJANGO_INTERNAL_URL || "http://127.0.0.1:8000";
    const auth = ["me", "login", "logout"].map(action => ({
      source: `/api/auth/${action}`,
      destination: new URL(`/api/auth/${action}/`, backend).href,
    }));
    return [...auth, {
      source: "/api/events/:id/registrations",
      destination: new URL("/api/events/:id/registrations/", backend).href,
    }];
  },
};
export default config;
