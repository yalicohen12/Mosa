import { ApiError, getMCDefaults, runMC } from './api/client'
import type { Assumptions, Model, RIAssumptions, MCConfig, MCCorrelation, MCVarName, MCVariable } from './api/types'
import { useAssumptions, useMC, useRI } from './store'

export const MC_VARS: Record<MCVarName, { label: string; phrase: string; unit: 'pct' | 'x' }> = {
  revenue_growth_y1: { label: 'Year-1 revenue growth', phrase: 'year-1 growth', unit: 'pct' },
  ebit_margin_target: { label: 'Target EBIT margin', phrase: 'target EBIT margin', unit: 'pct' },
  wacc: { label: 'WACC', phrase: 'WACC', unit: 'pct' },
  terminal_growth: { label: 'Terminal growth', phrase: 'terminal growth', unit: 'pct' },
  exit_ebitda_multiple: { label: 'Exit EBITDA multiple', phrase: 'exit EBITDA multiple', unit: 'x' },
  capex_pct_rev: { label: 'Capex % of revenue', phrase: 'capex intensity', unit: 'pct' },
  roe_start: { label: 'Starting ROE', phrase: 'starting ROE', unit: 'pct' },
  roe_end: { label: 'Sustainable ROE', phrase: 'sustainable ROE', unit: 'pct' },
  payout: { label: 'Payout ratio', phrase: 'payout', unit: 'pct' },
  cost_of_equity: { label: 'Cost of equity', phrase: 'cost of equity', unit: 'pct' },
}

export const mcKey = (a: Assumptions | RIAssumptions | null, c: MCConfig | null, n: number, seed: number) => JSON.stringify([a, c, n, seed])
/** Results are stale when anything that feeds the run differs from what produced them. */
export const isStale = (ranKey: string | null, curKey: string) => ranKey !== curKey
export const isEdited = (cfg: MCConfig | null, defaults: MCConfig | null) => JSON.stringify(cfg) !== JSON.stringify(defaults)

export const patchVar = (c: MCConfig, name: MCVarName, p: Partial<MCVariable>): MCConfig =>
  ({ ...c, variables: c.variables.map((v) => (v.name === name ? { ...v, ...p } : v)) })

/** Switching distribution seeds the new parameters from the old ones so the shape stays sensible. */
export function switchDist(v: MCVariable, dist: MCVariable['dist']): MCVariable {
  if (dist === v.dist) return v
  if (dist === 'triangular') {
    const sd = v.sd ?? 0
    return { ...v, dist, low: v.low ?? v.center - 2 * sd, high: v.high ?? v.center + 2 * sd }
  }
  return { ...v, dist, sd: v.sd ?? (((v.high ?? v.center) - (v.low ?? v.center)) / 4 || 0.01) }
}

export const setRho = (c: MCConfig, i: number, rho: number): MCConfig =>
  ({ ...c, correlations: c.correlations.map((r, j) => (j === i ? { ...r, rho } : r)) })
export const removePair = (c: MCConfig, i: number): MCConfig => ({ ...c, correlations: c.correlations.filter((_, j) => j !== i) })
export const hasPair = (c: MCConfig, a: MCVarName, b: MCVarName) => c.correlations.some((r) => (r.a === a && r.b === b) || (r.a === b && r.b === a))
export function addPair(c: MCConfig, a: MCVarName, b: MCVarName, rho = 0.3): MCConfig {
  if (a === b || hasPair(c, a, b)) return c
  const names = c.variables.map((v) => v.name)
  if (!names.includes(a) || !names.includes(b)) return c
  return { ...c, correlations: [...c.correlations, { a, b, rho } as MCCorrelation] }
}

const msg = (e: unknown) => (e instanceof ApiError ? (typeof e.detail === 'string' ? e.detail : Object.values(e.fieldErrors()).join('; ')) : (e as Error).message)

/** Re-centre the distributions on the current assumptions (also discards edits). */
export async function mcReset(ticker: string, a: Assumptions | RIAssumptions, model: Model = 'fcff') {
  const st = useMC.getState()
  const cfg = await getMCDefaults(ticker, a, model)
  if (useMC.getState().ticker !== ticker) return null
  st.patch({ config: cfg, defaults: cfg, defaultsKey: JSON.stringify(a) })
  return cfg
}

/** Run with the current assumptions. Untouched distributions are re-centred first; edited ones are kept as typed. */
export async function mcRun(ticker: string, model: Model = 'fcff') {
  const { patch } = useMC.getState()
  const a = model === 'ri' ? useRI.getState().assumptions : useAssumptions.getState().assumptions
  if (!a) return
  patch({ busy: true, error: null })
  try {
    const { defaults, defaultsKey } = useMC.getState()
    let { config } = useMC.getState()
    if (!config || !isEdited(config, defaults) && defaultsKey !== JSON.stringify(a)) config = await mcReset(ticker, a, model)
    if (!config) return
    const { n, seed } = useMC.getState()
    const res = await runMC(ticker, { ...(model === 'ri' && { model }), assumptions: a, config, n, seed })
    if (useMC.getState().ticker === ticker) patch({ result: res, ranKey: mcKey(a, config, n, seed) })
  } catch (e) {
    patch({ error: msg(e) })
  } finally {
    patch({ busy: false })
  }
}
