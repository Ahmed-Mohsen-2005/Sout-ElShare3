import { describe, expect, it } from "vitest";
import type { Persona } from "@ses/api-client";
import { DIMS, sortValues } from "./dims";

const p = { gov_name: "Dakahlia", gender: "female", urban: false, internet: true, quintile: 3, hh_size: 8, age: 31 } as Persona;
const tr = (k: string, v?: Record<string, string | number>) => (v ? `${k}:${Object.values(v).join(",")}` : k);

describe("persona dimensions", () => {
  it("give stable values that do not depend on the language", () => {
    expect(DIMS.map((d) => d.value(p))).toEqual(["Dakahlia", "rural", "female", "30-44", "q3", "internet_yes", "7+"]);
  });
  it("translate only the labels", () => {
    const area = DIMS.find((d) => d.key === "area")!;
    expect(area.label("rural", tr)).toBe("dims.rural");
    expect(DIMS.find((d) => d.key === "quintile")!.label("q3", tr)).toBe("dims.q:3");
    expect(DIMS.find((d) => d.key === "gov")!.label("Dakahlia", tr, () => "الدقهلية")).toBe("الدقهلية");
  });
  it("sort numbers in order", () => {
    expect(sortValues(["q10", "q2", "q1"])).toEqual(["q1", "q2", "q10"]);
  });
});
