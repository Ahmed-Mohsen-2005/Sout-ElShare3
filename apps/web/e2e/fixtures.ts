import { test as base, expect, type APIRequestContext, type Page } from "@playwright/test";
import { isAllowed } from "./allowlist";

export const ROUTES = ["/", "/studio/", "/population/", "/live/", "/simulation/", "/network/", "/scenarios/", "/creative/",
  "/business/", "/council/", "/trust/", "/reports/", "/settings/"];
/** Screens that show simulated agents and must carry the simulated label. /live/ only after a run (flow test). */
export const AGENT_ROUTES = ["/", "/simulation/", "/network/", "/scenarios/", "/business/", "/creative/", "/council/", "/reports/"];
export const SAMPLE_BRIEF = "تطبيق توصيل بقالة في المنصورة، رسوم التوصيل 10 جنيه للطلب. قارن مع 5 جنيه.";

export async function setLang(page: Page, lang: "en" | "ar") {
  await page.addInitScript((l) => localStorage.setItem("ses-lang", l), lang);
}

/** The seeded demo run as the app's ?run= value: the newest completed run, made by seed.setup.ts if none exists. */
export async function seededRunId(request: APIRequestContext): Promise<string> {
  const r = await request.get("/api/runs");
  expect(r.ok()).toBeTruthy();
  const runs = (await r.json()) as { id: number }[];
  expect(runs.length, "seed.setup.ts should have stored a run").toBeGreaterThan(0);
  return String(Math.max(...runs.map((x) => x.id)));
}

type Problems = { problems: string[] };

/** Fails a test on any console error, uncaught page error or unexpected HTTP error from the app's origin. */
export const test = base.extend<Problems>({
  problems: [async ({ page, baseURL }, use) => {
    const problems: string[] = [];
    page.on("console", (m) => {
      if (m.type() !== "error") return;
      // The browser also logs failed requests; those are judged by the response check below.
      if (m.text().startsWith("Failed to load resource")) return;
      problems.push(`console: ${m.text()}`);
    });
    page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
    page.on("response", (r) => {
      const url = r.url();
      if (r.status() >= 400 && baseURL && url.startsWith(baseURL) && !isAllowed(url, r.status())) {
        problems.push(`http ${r.status()}: ${r.request().method()} ${url.slice(baseURL.length)}`);
      }
    });
    await use(problems);
    expect(problems, problems.join("\n")).toEqual([]);
  }, { auto: true }],
});

export { expect };
