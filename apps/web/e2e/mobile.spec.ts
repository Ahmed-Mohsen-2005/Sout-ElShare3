import { expect, test } from "@playwright/test";

// #102: every page fits a phone screen in both languages, and the navigation drawer works.
const ROUTES = ["/", "/studio/", "/population/", "/live/", "/simulation/", "/network/", "/scenarios/", "/creative/",
  "/business/", "/council/", "/trust/", "/reports/", "/settings/"];

for (const lang of ["en", "ar"]) for (const width of [390, 360]) for (const r of ROUTES) {
  test(`${r} ${lang} ${width}px has no horizontal overflow`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.addInitScript((l) => localStorage.setItem("ses-lang", l), lang);
    await page.goto(`${r}?run=demo`);
    await page.waitForLoadState("networkidle");
    const sw = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(sw).toBeLessThanOrEqual(width);
  });
}

test("drawer opens, navigates, closes", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/?run=demo");
  const menu = page.getByRole("button", { name: "Open navigation" });
  await menu.click();
  const dialog = page.getByRole("dialog", { name: "Main navigation" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("link").first()).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(menu).toBeFocused();
  await menu.click();
  await dialog.getByRole("link", { name: "Scenario Lab" }).click();
  await expect(page).toHaveURL(/\/scenarios\//);
  await expect(dialog).toBeHidden();
});

test("desktop keeps the sidebar and hides the menu button", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/?run=demo");
  await expect(page.getByRole("button", { name: "Open navigation" })).toBeHidden();
  await expect(page.getByRole("navigation", { name: "Main", exact: true })).toBeVisible();
});
