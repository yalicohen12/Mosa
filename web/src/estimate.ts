import type { Assumptions, SensitivityGrid } from './api/types'

/**
 * A first-frame estimate while a WACC or terminal-growth drag waits for the server (#69). The sensitivity grid the
 * client already holds is a WACC x terminal-growth surface around the settled inputs; when the only inputs that changed
 * since that grid are those two, the value is read off the surface by bilinear interpolation. Anything else (another
 * field changed, WACC override switched off, a point outside the grid, an infeasible corner) gives no estimate.
 */
const AXIS_FIELD = { wacc: 'wacc_override', terminal_growth: 'terminal_growth' } as const
const ALLOWED = new Set<string>(Object.values(AXIS_FIELD))

/** Index i with axis[i] <= v <= axis[i+1] (axis ascending or descending), and the fraction along that cell. */
function locate(axis: number[], v: number): { i: number; t: number } | null {
  for (let i = 0; i < axis.length - 1; i++) {
    const a = axis[i], b = axis[i + 1]
    if ((v - a) * (v - b) <= 0 && a !== b) return { i, t: (v - a) / (b - a) }
  }
  return null
}

/** Bilinear value at (x, y) on the grid; null outside it or when a corner is infeasible. `values[yi][xi]`. */
export function bilinear(grid: SensitivityGrid, x: number, y: number): number | null {
  const px = locate(grid.x.values, x), py = locate(grid.y.values, y)
  if (!px || !py) return null
  const v = (yi: number, xi: number) => grid.values[yi]?.[xi]
  const c = [v(py.i, px.i), v(py.i, px.i + 1), v(py.i + 1, px.i), v(py.i + 1, px.i + 1)]
  if (c.some((n) => n == null || !Number.isFinite(n))) return null
  const [a, b, d, e] = c as number[]
  const top = a + (b - a) * px.t, bottom = d + (e - d) * px.t
  return top + (bottom - top) * py.t
}

export function gridEstimate(grid: SensitivityGrid | undefined, gridInputs: Assumptions | null | undefined, live: Assumptions | null | undefined): number | null {
  if (!grid || !gridInputs || !live || grid.x.param !== 'wacc' || grid.y.param !== 'terminal_growth') return null
  const keys = new Set([...Object.keys(gridInputs), ...Object.keys(live)]) as Set<keyof Assumptions>
  const changed = [...keys].filter((k) => JSON.stringify(gridInputs[k]) !== JSON.stringify(live[k]))
  if (!changed.length || changed.some((k) => !ALLOWED.has(k))) return null
  // the grid's base column is the WACC the grid was computed at; an override that was switched off has no known WACC
  if (changed.includes('wacc_override') && live.wacc_override == null) return null
  const [by, bx] = grid.base_cell
  const x = live.wacc_override ?? grid.x.values[bx]
  const y = live.terminal_growth ?? grid.y.values[by]
  return bilinear(grid, x, y)
}
