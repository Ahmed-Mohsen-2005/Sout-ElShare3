import { describe, expect, it } from "vitest";
import { nextTab } from "./tabKeys";

describe("nextTab", () => {
  it("moves with the reading direction in LTR and wraps", () => {
    expect(nextTab("ArrowRight", 0, 3)).toBe(1);
    expect(nextTab("ArrowRight", 2, 3)).toBe(0);
    expect(nextTab("ArrowLeft", 0, 3)).toBe(2);
  });
  it("reverses the arrows in RTL", () => {
    expect(nextTab("ArrowRight", 1, 3, true)).toBe(0);
    expect(nextTab("ArrowLeft", 1, 3, true)).toBe(2);
  });
  it("handles Home, End and other keys", () => {
    expect(nextTab("Home", 2, 3)).toBe(0);
    expect(nextTab("End", 0, 3)).toBe(2);
    expect(nextTab("Enter", 0, 3)).toBeNull();
    expect(nextTab("ArrowRight", 0, 0)).toBeNull();
  });
});
