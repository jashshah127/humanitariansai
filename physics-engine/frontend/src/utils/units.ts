// How the engine's unit strings ("m/s^2", "kg*m^2", "ohm") are shown in an answer.
// Display only: the strings themselves are never changed or sent back.

/** "" and "dimensionless" mean the value has no unit. */
export function hasUnit(unit: string | null | undefined): unit is string {
  return !!unit && unit !== "dimensionless";
}

/** "m/s^2" -> "m/s²", "kg*m^2" -> "kg·m²", "ohm" -> "Ω". */
export function displayUnit(unit: string): string {
  return unit
    .replace(/\bohms?\b/g, "Ω")
    .replace(/\*/g, "·")
    .replace(/\^2\b/g, "²")
    .replace(/\^3\b/g, "³");
}

/** " m/s²" (with the leading space) for a numeric value, "" when there's nothing to add. */
export function unitSuffix(value: unknown, unit: string | null | undefined): string {
  // A string value is a symbolic answer (a formula): units don't apply.
  return typeof value === "number" && hasUnit(unit) ? ` ${displayUnit(unit)}` : "";
}
