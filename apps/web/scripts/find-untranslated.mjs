// Finds English UI text that bypasses the message catalog (issues #103, #112).
// Flags JSX text nodes and title/sub/label/placeholder/aria-label string props that contain English words.
// Usage: npm run i18n:check   (every .tsx under src/app and src/components; fails on a hit)
// Mark a line that must stay English on purpose with an `i18n-ignore` comment.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = new URL("../src/", import.meta.url).pathname;
// Words that stay in English on purpose (product names, formats, units in code samples).
// "Sout El Share3" is the product name and stays in Latin script beside the Arabic name.
const ALLOW = /^(Excel|PowerPoint|PDF|LLM|API|EGP|CSV|JSON|A\/B|n|R\d+|v\d+|OK|Sout|El|Share3)$/;

const walk = (d) => readdirSync(d).flatMap((f) => { const p = join(d, f); return statSync(p).isDirectory() ? walk(p) : [p]; });
const files = ["app", "components"].flatMap((d) => walk(join(ROOT, d))).filter((p) => p.endsWith(".tsx") && !p.includes(".test."));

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
  process.exit(1);
} else console.log(`No untranslated strings in ${files.length} file(s).`);
