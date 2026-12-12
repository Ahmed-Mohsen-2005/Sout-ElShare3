// Fails when an internal task ID (M1-09, B-05 style: M<n>-<nn> or B<n>-<nn>) appears in rendered text of a page or
// component. IDs in // and /* */ comments are allowed. Run: npm run copy:check
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const dirs = ["src/app", "src/components"].map((d) => join(root, d));
const ID = /\b[MB]\d-\d{1,2}\b/g;

function* walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* walk(p);
    else if (p.endsWith(".tsx")) yield p;
  }
}

// Blank out comments (keeping newlines so line numbers stay right). Strings and JSX text are kept: both render.
function stripComments(src) {
  let out = "", i = 0, q = null;
  while (i < src.length) {
    const c = src[i], n = src[i + 1];
    if (q) {
      out += c;
      if (c === "\\") { out += n ?? ""; i += 2; continue; }
      if (c === q) q = null;
      i++;
    } else if (c === "/" && n === "/" && src[i - 1] !== ":") {
      while (i < src.length && src[i] !== "\n") { out += " "; i++; }
    } else if (c === "/" && n === "*") {
      const end = src.indexOf("*/", i + 2);
      const stop = end < 0 ? src.length : end + 2;
      out += src.slice(i, stop).replace(/[^\n]/g, " ");
      i = stop;
    } else {
      if (c === '"' || c === "'" || c === "`") q = c;
      out += c;
      i++;
    }
  }
  return out;
}

const hits = [];
for (const d of dirs) for (const f of walk(d)) {
  stripComments(readFileSync(f, "utf8")).split("\n").forEach((line, k) => {
    for (const m of line.matchAll(ID)) hits.push(`${relative(root, f)}:${k + 1}: ${m[0]}`);
  });
}
if (hits.length) {
  console.error("Internal task IDs in user-facing text (move them into a code comment):\n" + hits.join("\n"));
  process.exit(1);
}
console.log("copy:check ok: no internal task IDs in rendered text");
