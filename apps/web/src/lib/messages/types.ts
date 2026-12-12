import type { en } from "./en";

type Widen<T> = { [K in keyof T]: T[K] extends string ? string : Widen<T[K]> };
/** The catalog shape with string leaves: ar.ts must have exactly these keys. */
export type Messages = Widen<typeof en>;

type Paths<T, P extends string = ""> = {
  [K in keyof T & string]: T[K] extends string ? `${P}${K}` : Paths<T[K], `${P}${K}.`>;
}[keyof T & string];
/** A dot path to one string, e.g. "overview.leadingScenario". */
export type MessageKey = Paths<typeof en>;
