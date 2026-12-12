import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { RUNS_DB, V1_DB } from "./e2e/paths";

// End-to-end tests against the API serving the built site (run `npm run build` first). Rules engine, seed 7 and
// throwaway databases in the temp folder (deleted by e2e/global-setup.ts), so runs never touch a developer's data.
// The "seed" project stores one demo run; the crawl and flow tests read it.
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
  globalSetup: "./e2e/global-setup.ts",
  use: { baseURL: "http://localhost:8010", trace: "retain-on-failure", screenshot: "only-on-failure" },
  webServer: {
    command: "uvicorn services.api.app.main:app --port 8010",
    cwd: path.join(__dirname, "..", ".."),
    url: "http://localhost:8010/api/meta",
    reuseExistingServer: !process.env.CI,
    env: { SES_ENGINE: "rules", SES_DB: RUNS_DB, SES_DATABASE_URL: "sqlite:///" + V1_DB, SES_RATE_LIMIT_PER_MIN: "0" },
  },
  projects: [
    { name: "seed", testMatch: /seed\.setup\.ts/ },
    { name: "chromium", use: { ...devices["Desktop Chrome"] }, dependencies: ["seed"], testIgnore: /seed\.setup\.ts/ },
  ],
});
