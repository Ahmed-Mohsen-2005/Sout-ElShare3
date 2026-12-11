import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import os from "node:os";

// End-to-end tests against the API serving the built site (run `npm run build` first). Rules engine and throwaway
// databases in the temp folder, so test runs never touch a developer's data.
export default defineConfig({
  testDir: "e2e",
  retries: process.env.CI ? 1 : 0,
  use: { baseURL: "http://localhost:8010", trace: "retain-on-failure" },
  webServer: {
    command: "uvicorn services.api.app.main:app --port 8010",
    cwd: path.join(__dirname, "..", ".."),
    url: "http://localhost:8010/api/meta",
    reuseExistingServer: !process.env.CI,
    env: {
      SES_ENGINE: "rules",
      SES_DB: path.join(os.tmpdir(), "ses-e2e-runs.sqlite"),
      SES_DATABASE_URL: "sqlite:///" + path.join(os.tmpdir(), "ses-e2e.sqlite"),
    },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
