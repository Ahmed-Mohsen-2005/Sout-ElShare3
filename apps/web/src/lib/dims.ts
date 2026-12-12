import type { Persona } from "@ses/api-client";
import type { MessageKey } from "./messages";

// Persona dimensions with stable keys (used for filtering and counting) and translated labels (shown only).
// Changing the language never changes a filter value.
export type Tr = (key: MessageKey, vars?: Record<string, string | number>) => string;
export type DimKey = "gov" | "area" | "gender" | "age" | "quintile" | "internet" | "hh";

export interface Dim {
  key: DimKey;
  /** Catalog key of the dimension's name. */
  title: MessageKey;
  /** Stable value for a persona, e.g. "urban", "internet_yes", "q3", "30-44". */
  value: (p: Persona) => string;
  /** Display text for a value. govName maps an English governorate name to the Arabic one when known. */
  label: (value: string, tr: Tr, govName?: (name: string) => string) => string;
}

const ageBand = (a: number) => (a < 30 ? "18-29" : a < 45 ? "30-44" : a < 60 ? "45-59" : "60+");

export const DIMS: Dim[] = [
  { key: "gov", title: "dims.gov", value: (p) => p.gov_name, label: (v, _tr, gov) => (gov ? gov(v) : v) },
  { key: "area", title: "dims.area", value: (p) => (p.urban ? "urban" : "rural"), label: (v, tr) => tr(v === "urban" ? "dims.urban" : "dims.rural") },
  { key: "gender", title: "dims.gender", value: (p) => p.gender,
    label: (v, tr) => (v === "male" ? tr("dims.male") : v === "female" ? tr("dims.female") : v) },
  { key: "age", title: "dims.age", value: (p) => ageBand(p.age), label: (v) => v.replace("-", "–") },
  { key: "quintile", title: "dims.quintile", value: (p) => `q${p.quintile}`, label: (v, tr) => tr("dims.q", { q: v.slice(1) }) },
  { key: "internet", title: "dims.internet", value: (p) => (p.internet ? "internet_yes" : "internet_no"),
    label: (v, tr) => tr(v === "internet_yes" ? "dims.usesInternet" : "dims.noInternet") },
  { key: "hh", title: "dims.hh", value: (p) => (p.hh_size >= 7 ? "7+" : String(p.hh_size)), label: (v) => v },
];

/** Values sorted the same way in every language (by the stable value, numbers in order). */
export const sortValues = (xs: string[]) => [...xs].sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
