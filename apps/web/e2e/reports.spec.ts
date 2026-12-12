import { expect, test } from "@playwright/test";

// #109: the framed report has no active content (so no blocked-script console error; the fixture fails on any
// console error) and Print / PDF prints the frame from the parent page.
let errors: string[] = [];
test.beforeEach(({ page }) => {
  errors = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(e.message));
});
test.afterEach(() => expect(errors.filter((e) => /about:srcdoc|sandbox|Blocked script/i.test(e))).toEqual([]));

test("report frame is script-free and Print calls the frame's print()", async ({ page }) => {
  await page.goto("/reports/?run=demo");
  const frame = page.frameLocator("iframe[title='Decision report']");
  await expect(frame.locator("body")).toContainText(/./, { timeout: 30_000 });
  await expect(frame.locator("button.print")).toHaveCount(0);
  expect(await frame.locator("script, [onclick]").count()).toBe(0);
  await page.evaluate(() => {
    const w = (document.querySelector("iframe[title='Decision report']") as HTMLIFrameElement).contentWindow!;
    (window as unknown as { __p: number }).__p = 0;
    w.print = () => { (window as unknown as { __p: number }).__p++; };
  });
  await page.getByRole("button", { name: "Print / PDF" }).click();
  expect(await page.evaluate(() => (window as unknown as { __p: number }).__p)).toBe(1);
});

test("Open is a single link, not a button inside a link", async ({ page }) => {
  await page.goto("/reports/?run=demo");
  await expect(page.getByRole("link", { name: "Open" })).toBeVisible();
  expect(await page.locator("a button").count()).toBe(0);
});
