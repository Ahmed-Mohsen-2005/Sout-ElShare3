import type { Lang } from "./i18n";

// Western digits (0-9) in both languages, so numbers match exports, charts and the report.
const nf = (digits: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: digits });

export function fmtNum(x: number | null | undefined, _lang: Lang, digits = 1): string {
  return x === null || x === undefined || Number.isNaN(x) ? "—" : nf(digits).format(x);
}

export function fmtPct(x: number | null | undefined, lang: Lang, digits = 1): string {
  return x === null || x === undefined || Number.isNaN(x) ? "—" : `${fmtNum(x, lang, digits)}%`;
}

export function fmtEGP(x: number | null | undefined, lang: Lang, digits = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return lang === "ar" ? `${fmtNum(x, lang, digits)} جنيه` : `${fmtNum(x, lang, digits)} EGP`;
}

export function fmtDate(iso: string | number, lang: Lang): string {
  return new Date(iso).toLocaleDateString(lang === "ar" ? "ar-EG" : "en-GB", { dateStyle: "medium" });
}
