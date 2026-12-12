import { rmSync } from "node:fs";
import { DB_FILES } from "./paths";

// Fresh throwaway databases for every run. Playwright starts the web server after this.
export default function globalSetup() {
  for (const f of DB_FILES) rmSync(f, { force: true });
}
