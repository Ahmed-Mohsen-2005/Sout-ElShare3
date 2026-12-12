import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// Lint for the web app (issue #111). Run: npm run lint
export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // Stale closures in effects are real bugs here (live run selection, studio engine fallback).
      "react-hooks/exhaustive-deps": "error",
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
    },
  },
  globalIgnores([
    ".next/**", "out/**", "build/**", "next-env.d.ts", "node_modules/**",
    "playwright-report/**", "test-results/**",
  ]),
]);
