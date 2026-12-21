import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // In local development without NEXT_PUBLIC_API_URL, proxy /api/* to the local FastAPI server.
    // On Vercel standalone frontend deployments, browser requests go directly to NEXT_PUBLIC_API_URL (Render).
    if (!process.env.VERCEL && process.env.NODE_ENV === "development" && !process.env.NEXT_PUBLIC_API_URL) {
      return [
        {
          source: "/api/:path*",
          destination: "http://127.0.0.1:8000/api/:path*",
        },
      ];
    }
    return [];
  },
};

export default nextConfig;
