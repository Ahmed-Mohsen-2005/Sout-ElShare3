import { en } from "./en";
import { ar } from "./ar";
import type { MessageKey, Messages } from "./types";

export type { MessageKey, Messages };
export const catalogs: Record<"en" | "ar", Messages> = { en, ar };

/** Look up a dot path in a catalog; the key itself when missing (should not happen: keys are typed). */
export function lookup(cat: Messages, key: MessageKey): string {
  let node: unknown = cat;
  for (const part of key.split(".")) node = (node as Record<string, unknown> | undefined)?.[part];
  return typeof node === "string" ? node : key;
}

/** Replace {name} placeholders. A missing variable keeps its placeholder (and warns in development). */
export function interpolate(text: string, vars?: Record<string, string | number>): string {
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (m, k: string) => {
    if (k in vars) return String(vars[k]);
    if (process.env.NODE_ENV === "development") console.warn(`i18n: missing variable {${k}}`);
    return m;
  });
}

/** Catalog key for a confidence label from the engine ("high" | "moderate" | "low"); anything else reads as unknown. */
export const confKey = (l: string): MessageKey => (["high", "moderate", "low"].includes(l) ? `conf.${l}` : "conf.unknown") as MessageKey;
