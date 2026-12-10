import path from "node:path";
import type { NextConfig } from "next";

// Static export: `npm run build` writes apps/web/out, which the FastAPI app can serve
// the same way it serves apps/web-vite/dist today. Data is fetched in the browser.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  turbopack: {
    // repo root, so the app can import packages/api-client (no npm workspaces yet)
    root: path.join(__dirname, "..", ".."),
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
};

export default nextConfig;
