// Motion design tokens (plan 06 5.1). Mirrored in index.css as --dur-* / --ease-*.
export interface SpringConfig { damping: number; response: number }
/** Apple-style damping ratio + response (s); mass 1, k = (2pi/response)^2, c = 4pi*damping/response. */
export const SPRING = {
  track: { damping: 1, response: 0.18 }, // numbers following a drag
  settle: { damping: 1, response: 0.35 }, // discrete jumps: scenario click, cell pick
  reveal: { damping: 1, response: 0.55 },
  press: { damping: 1, response: 0.12 },
} as const satisfies Record<string, SpringConfig>

export const DUR = { fast: 120, base: 220, chart: 220, chartDrag: 120 } as const // ms
export const EASE = { out: 'cubic-bezier(.2,.8,.2,1)', in: 'cubic-bezier(.8,.2,.8,.2)', chart: 'cubicOut' } as const
/** Pending requests show the progress hairline only after this long (plan 06 3.6). */
export const PENDING_DELAY_MS = 180
