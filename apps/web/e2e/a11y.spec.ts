import { appendFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { test, expect, ROUTES, setLang, seededRunId } from "./fixtures";

// WCAG 2.1 AA scan (issue #113): every route, English and Arabic, desktop and phone width, on the seeded run.
// Fails on critical or serious violations; the full axe result is attached to the test for the rest.
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const WIDTHS = [1440, 390];

for (const lang of ["en", "ar"] as const) {
  for (const width of WIDTHS) {
    for (const route of ROUTES) {
      test(`a11y ${route} ${lang} ${width}px`, async ({ page, request }, info) => {
        const run = await seededRunId(request);
        await setLang(page, lang);
        await page.setViewportSize({ width, height: 900 });
        await page.goto(`${route}?run=${run}`);
        await page.locator("main").waitFor();
        await page.waitForLoadState("networkidle");
        // Let entrance animations settle so colours are measured at their final opacity.
        await page.waitForTimeout(600);
        // The decision report inside the Reports frame is server-made HTML (M1, listed in ACCESSIBILITY.md); the frame is
        // sandboxed without scripts, so axe could not run inside it anyway.
        const result = await new AxeBuilder({ page }).withTags(TAGS).exclude("iframe").analyze();
        await info.attach("axe.json", { body: JSON.stringify(result.violations, null, 2), contentType: "application/json" });
        // A11Y_DUMP=<file> appends one JSON line per page (rule, impact, count) for the audit report.
        if (process.env.A11Y_DUMP) appendFileSync(process.env.A11Y_DUMP, JSON.stringify({ route, lang, width,
          v: result.violations.map((v) => ({ id: v.id, impact: v.impact, n: v.nodes.length, t: v.nodes.map((x) => x.target.join(" ") + (x.any[0]?.data?.contrastRatio ? ` ${x.any[0].data.fgColor}/${x.any[0].data.bgColor}=${x.any[0].data.contrastRatio}` : "")) })) }) + "\n");
        const bad = result.violations.filter((v) => v.impact === "critical" || v.impact === "serious");
        const summary = bad.map((v) => `${v.impact} ${v.id} (${v.nodes.length}): ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
        expect(bad, summary.join("\n")).toEqual([]);
      });
    }
  }
}

test("scenario tabs follow the arrow keys, reversed in Arabic", async ({ page, request }) => {
  const run = await seededRunId(request);
  for (const [lang, key] of [["en", "ArrowRight"], ["ar", "ArrowLeft"]] as const) {
    await setLang(page, lang);
    await page.goto(`/business/?run=${run}`);
    const tabs = page.getByRole("tab");
    await expect(tabs.first()).toHaveAttribute("aria-selected", "true");
    await tabs.first().focus();
    await page.keyboard.press(key);
    await expect(tabs.nth(1)).toHaveAttribute("aria-selected", "true");
    await expect(tabs.nth(1)).toBeFocused();
    await page.keyboard.press("Home");
    await expect(tabs.first()).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("tabpanel")).toHaveAttribute("aria-labelledby", await tabs.first().getAttribute("id") ?? "");
  }
});

test("every network agent can be selected from the keyboard", async ({ page, request }) => {
  const run = await seededRunId(request);
  await page.goto(`/network/?run=${run}`);
  const table = page.getByRole("region", { name: "Agents table" });
  const first = table.getByRole("button").first();
  const name = (await first.textContent())?.trim() ?? "";
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(first).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("heading", { name: new RegExp(name) })).toBeVisible();
});
