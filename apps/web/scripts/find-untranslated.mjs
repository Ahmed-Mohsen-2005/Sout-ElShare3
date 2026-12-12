// Finds English UI text that bypasses the message catalog in screens already converted to i18n (issue #103).
// Flags JSX text nodes and title/sub/label/placeholder/aria-label string props that contain English words.
// Usage: npm run i18n:check            (converted screens only; fails on a hit)
//        npm run i18n:check -- --all   (every screen; report only, for planning part 2)
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = new URL("../src/", import.meta.url).pathname;
// Screens converted so far. Add a file here once its text goes through useT().
const CONVERTED = [
  "app/page.tsx", "app/scenarios/page.tsx", "app/business/page.tsx", "app/reports/page.tsx",
  "app/live/page.tsx", "app/studio/page.tsx", "components/charts.tsx",
];
// Words that stay in English on purpose (product names, formats, units in code samples).
const ALLOW = /^(Excel|PowerPoint|PDF|LLM|API|EGP|CSV|JSON|A\/B|n|R\d+|v\d+|OK)$/;

const all = process.argv.includes("--all");
const walk = (d) => readdirSync(d).flatMap((f) => { const p = join(d, f); return statSync(p).isDirectory() ? walk(p) : [p]; });
const files = all ? walk(ROOT).filter((p) => p.endsWith(".tsx") && !p.includes("/lib/messages/")) : CONVERTED.map((f) => join(ROOT, f));

const text = /(?<![=-])>\s*([A-Za-z][^<>{}]*[A-Za-z][^<>{}]*)\s*</g;
const prop = /\b(title|sub|label|placeholder|aria-label)="([^"]*[A-Za-z]{2,}[^"]*)"/g;
let hits = 0;
for (const file of files) {
  // Code samples (<code>…</code>) stay as written.
  const lines = readFileSync(file, "utf8").split("\n").map((l) => l.replace(/<code[^>]*>.*?<\/code>/g, ""));
  lines.forEach((line, i) => {
    if (/^\s*(\/\/|\*|\/\*)/.test(line) || line.includes("i18n-ignore")) return;
    const found = [];
    for (const m of line.matchAll(text)) {
      const s = m[1].trim();
      if (/[a-z]{2,}/i.test(s) && !s.split(/\s+/).every((w) => ALLOW.test(w)) && !/^[\w.]+\(/.test(s) && !/[=&|?]/.test(s)) found.push(s);
    }
    for (const m of line.matchAll(prop)) {
      // Page titles stay English in this part: the Shell shows the Arabic nav title beside them.
      if (m[1] === "title" && /PageHeader/.test(line)) continue;
      if (!m[2].split(/\s+/).every((w) => ALLOW.test(w))) found.push(`${m[1]}="${m[2]}"`);
    }
    for (const s of found) { hits++; console.log(`${relative(ROOT, file)}:${i + 1}  ${s}`); }
  });
}
if (hits) {
  console.log(`\n${hits} untranslated string(s). Move them into src/lib/messages/en.ts and ar.ts and use tr("key").`);
  if (!all) process.exit(1);
} else console.log(`No untranslated strings in ${files.length} file(s).`);
