import type { Run } from "@ses/api-client";

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const cell = (v: unknown) => { const s = v === null || v === undefined ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };

// One row per scenario and measure, with the provenance status and method next to every number.
export function exportScenarioCsv(run: Run) {
  const rows: unknown[][] = [["simulated", "scenario", "measure", "value", "status", "method", "n", "engine", "seed"]];
  run.variants.forEach((v) => {
    Object.entries(v.summary.measures).forEach(([k, m]) =>
      rows.push(["yes", v.brief.scenario_name, k, m.value, m.status, m.method, v.summary.n, run.engine, run.study.seed]));
    rows.push(["yes", v.brief.scenario_name, "median_wtp_egp", v.summary.median_wtp, "derived", "median of simulated willingness to pay", v.summary.n, run.engine, run.study.seed]);
    rows.push(["yes", v.brief.scenario_name, "confidence", v.summary.confidence.label, "derived", `rubric ${v.summary.confidence.rubric}`, v.summary.n, run.engine, run.study.seed]);
  });
  // BOM so Excel opens the Arabic scenario names correctly.
  download(`sout-el-share3-scenarios-seed${run.study.seed}.csv`, "﻿" + rows.map((r) => r.map(cell).join(",")).join("\n"), "text/csv;charset=utf-8");
}

export function exportRunJson(run: Run) {
  download(`sout-el-share3-run-seed${run.study.seed}.json`, JSON.stringify({ note: "Simulated screening run: synthetic households, not real respondents.", ...run }, null, 2), "application/json");
}
