import { describe, expect, it } from "vitest";
import { displayUnit, hasUnit, unitSuffix } from "./units.ts";

describe("displayUnit", () => {
  it.each([
    ["m/s^2", "m/s²"],
    ["m^2", "m²"],
    ["kg*m^2", "kg·m²"],
    ["rad/s^2", "rad/s²"],
    ["ohm", "Ω"],
    ["N/C", "N/C"],
    ["J/K", "J/K"],
    ["Hz", "Hz"],
  ])("%s -> %s", (raw, shown) => {
    expect(displayUnit(raw)).toBe(shown);
  });
});

describe("unitSuffix", () => {
  it("adds the unit after a number", () => {
    expect(unitSuffix(180, "m")).toBe(" m");
  });
  it("adds nothing for no unit, dimensionless, or a formula", () => {
    expect(unitSuffix(3, "")).toBe("");
    expect(unitSuffix(3, "dimensionless")).toBe("");
    expect(unitSuffix(3, undefined)).toBe("");
    expect(unitSuffix("a*t", "m/s")).toBe("");
  });
  it("hasUnit is false for empty and dimensionless", () => {
    expect([hasUnit(""), hasUnit("dimensionless"), hasUnit(null), hasUnit("m")]).toEqual([
      false,
      false,
      false,
      true,
    ]);
  });
});
