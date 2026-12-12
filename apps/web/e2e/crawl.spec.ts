import { AGENT_ROUTES, ROUTES, expect, seededRunId, setLang, test } from "./fixtures";

// #110: 13 routes x {en, ar} x {1440, 390} on the seeded demo run. The fixture fails a visit on console errors,
// page errors and unexpected HTTP errors; here we add overflow, the simulated label and RTL.
const SIZES = [{ width: 1440, height: 900 }, { width: 390, height: 844 }];

for (const lang of ["en", "ar"] as const) for (const size of SIZES) for (const route of ROUTES) {
  test(`crawl ${route} ${lang} ${size.width}px`, async ({ page, request }) => {
    const run = await seededRunId(request);
    await page.setViewportSize(size);
    await setLang(page, lang);
    await page.goto(`${route}?run=${run}`);
    await page.waitForLoadState("networkidle");
    await expect(page.locator("main")).toBeVisible();
    if (size.width === 390) {
      const sw = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(sw, "horizontal overflow").toBeLessThanOrEqual(size.width);
    }
    if (AGENT_ROUTES.includes(route)) {
      await expect(page.locator("main").getByText(lang === "en" ? /Simulated/ : /محاكاة/).first()).toBeVisible();
    }
    if (lang === "ar") await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  });
}
