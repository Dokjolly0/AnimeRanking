import type { NextConfig } from "next";

const rawBasePath = (process.env.NEXT_PUBLIC_BASE_PATH ?? "").trim().replace(/\/+$/, "");
const basePath = rawBasePath && !rawBasePath.startsWith("/") ? `/${rawBasePath}` : rawBasePath;
const internalApiUrl = process.env.INTERNAL_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  ...(basePath ? { basePath } : {}),
  env: {
    NEXT_PUBLIC_BASE_PATH: basePath,
  },
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    // In sviluppo il browser chiama <basePath>/api/* su Next e viene inoltrato a Django.
    // In produzione Caddy instrada <basePath>/api/* direttamente a Django prima di Next.
    // basePath: false evita il doppio prefisso automatico di Next sul source.
    return [
      {
        source: `${basePath}/api/:path*`,
        destination: `${internalApiUrl}/api/:path*`,
        basePath: false,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
