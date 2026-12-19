import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // Under Vercel (including `vercel dev`), top-level vercel.json routes /api/* to the backend service.
    // For standalone `npm run dev` + `uvicorn`, proxy /api/* locally so browser requests stay same-origin.
    if (!process.env.VERCEL && process.env.NODE_ENV === "development") {
      const target = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
      return [
        {
          source: "/api/:path*",
          destination: `${target}/api/:path*`,
        },
      ];
    }
    return [];
  },
};

export default nextConfig;
