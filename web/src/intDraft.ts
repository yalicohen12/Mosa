/** Parse a typed draft into an integer in [min, max]; null when it is not a number (the field then reverts). */
export function parseIntDraft(text: string, min: number, max: number): number | null {
  const t = text.trim()
  if (!/^[+-]?\d+(\.\d+)?$/.test(t)) return null
  return Math.min(max, Math.max(min, Math.round(+t)))
}
