import { test as baseTest } from "@playwright/test";
import { expect, seededRunId, setLang, test, SAMPLE_BRIEF } from "./fixtures";

// #110 flow tests. They run one after another; the crawl runs in parallel.
test.describe.configure({ mode: "serial" });

test("Live Run on the rules engine: idea to report", async ({ page, request }) => {
  test.setTimeout(150_000);
  await setLang(page, "en");
  await page.goto("/live/");
  await page.locator("textarea").fill(SAMPLE_BRIEF);
  await page.getByRole("button", { name: "Design the study" }).click();
  await expect(page.getByText("2 · Proposed plan")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("proposed").first()).toBeVisible();
  await page.getByLabel("Engine").selectOption("rules");
  const flagged = page.getByRole("checkbox");
  if (await flagged.count()) await flagged.check();
  await page.getByRole("button", { name: "Approve and run" }).click();
  await expect(page.getByText("Completed", { exact: true })).toBeVisible({ timeout: 120_000 });
  await expect(page.locator("main").getByText(/Simulated/).first()).toBeVisible();
  const link = page.getByRole("link", { name: "Open report" });
  await expect(link).toBeVisible({ timeout: 30_000 });
  const href = await link.getAttribute("href");
  const r = await request.get(href!);
  expect(r.status()).toBe(200);
  expect(await r.text()).toMatch(/Decision report/i);
});

test("Decision Review on the seeded run shows lenses and next-test candidates", async ({ page, request }) => {
  const run = await seededRunId(request);
  await page.goto(`/council/?run=${run}`);
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Not available for this run")).toHaveCount(0);
  await expect(page.getByText("lens, not a population segment").first()).toBeVisible();
  await expect(page.getByText("Next test (Experiment Optimizer)")).toBeVisible();
});

test("Scenario Lab on the seeded run shows Parallel Egypt futures", async ({ page, request }) => {
  const run = await seededRunId(request);
  await page.goto(`/scenarios/?run=${run}`);
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Not available for this run")).toHaveCount(0);
  await expect(page.getByText(/Parallel Egypt/).first()).toBeVisible();
});

test("Creative Studio compares two messages", async ({ page, request }) => {
  test.setTimeout(120_000);
  const meta = await (await request.get("/api/meta")).json();
  test.fixme(!meta.creative_available, "needs the creative comparison API (#79); /api/meta has no creative_available yet");
  await page.goto("/creative/");
  await page.getByRole("button", { name: /Test messages/ }).click();
  await expect(page.getByText(/Results/).first()).toBeVisible({ timeout: 100_000 });
});

// Offline uses the plain Playwright test: the requests it blocks on purpose would trip the HTTP check.
// /healthz answering 404 means "no API at this address", which the client treats as offline at once; a refused
// connection is treated as a sleeping backend and retried for up to two minutes first (#114).
baseTest("Offline: cached run, offline badge, Live Run notice", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/healthz", (r) => r.fulfill({ status: 404, body: "" }));
  await page.route("**/api/**", (r) => r.abort());
  for (const path of ["/", "/scenarios/", "/reports/"]) {
    await page.goto(path);
    await expect(page.getByText("Offline · cached data").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.locator("main").getByText(/Simulated/).first()).toBeVisible();
  }
  await page.goto("/live/");
  await expect(page.getByText(/The API is offline/)).toBeVisible({ timeout: 15_000 });
  expect(errors).toEqual([]);
});
