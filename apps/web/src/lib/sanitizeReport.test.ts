// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { hasActiveContent, sanitizeReport } from "./sanitizeReport";

const REPORT = `<!DOCTYPE html><html><head><script>alert(1)</script></head><body>
<button class="print" onclick="window.print()">Download PDF</button>
<h1 onmouseover="x()">Decision report</h1>
<section dir="rtl"><p>محاكاة</p></section>
<table><tr><td>stated intent</td><td>32%</td></tr></table>
<a href="javascript:alert(1)">bad</a><a href="https://example.org/source">source</a>
<iframe src="x"></iframe><object data="y"></object><embed src="z"><noscript>n</noscript>
</body></html>`;

describe("sanitizeReport", () => {
  const out = sanitizeReport(REPORT);
  it("removes scripts, handlers, javascript: links, embeds and the print button", () => {
    expect(hasActiveContent(REPORT)).toBe(true);
    expect(hasActiveContent(out)).toBe(false);
    expect(out).not.toContain("Download PDF");
    expect(out).not.toMatch(/onclick|onmouseover|javascript:/);
  });
  it("keeps content, tables and RTL blocks", () => {
    expect(out).toContain("Decision report");
    expect(out).toContain('dir="rtl"');
    expect(out).toContain("محاكاة");
    expect(out).toContain("<td>32%</td>");
    expect(out.startsWith("<!DOCTYPE html>")).toBe(true);
  });
  it("opens links in a new tab", () => {
    expect(out).toContain('href="https://example.org/source" target="_blank" rel="noopener"');
  });
});
