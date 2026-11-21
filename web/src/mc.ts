import { ApiError, getMCDefaults, runMC } from './api/client'
import type { Assumptions, Model, RIAssumptions, MCConfig, MCCorrelation, MCVarName, MCVariable, ScenarioWeights } from './api/types'
import { DEFAULT_WEIGHTS, useScenarioWeights } from './scenarioWeights'
import { useAssumptions, useMC, useRI } from './store'
import { announce } from './announce'
import { fmtPct, fmtUsd } from './format'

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

/** `mix`: the scenario weights when the run mixes bear / base / bull (#88), else null; part of the key so toggling it, or
 *  changing a weight, marks the result stale. */
export const mcKey = (a: Assumptions | RIAssumptions | null, c: MCConfig | null, n: number, seed: number, mix: ScenarioWeights | null = null) =>
  JSON.stringify([a, c, n, seed, mix])

/** The weights a run uses when "Mix scenarios" is on. Only the DCF model has bear / base / bull scenario sets to mix. */
export const mixWeights = (on: boolean, model: Model, weights: ScenarioWeights | undefined): ScenarioWeights | null =>
  on && model !== 'ri' ? weights ?? DEFAULT_WEIGHTS : null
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

// One MC operation (run or reset) at a time: a new one aborts the previous request, and a completion only touches the
// store while it is still the latest operation for the ticker on screen. Without this, a run that finished after a
// ticker switch cleared the new ticker's busy flag or showed the old ticker's error.
let seq = 0
let inflight: AbortController | null = null
interface Op { signal: AbortSignal; live: () => boolean }
function begin(ticker: string): Op {
  inflight?.abort()
  const ctl = new AbortController()
  inflight = ctl
  const id = ++seq
  return { signal: ctl.signal, live: () => id === seq && useMC.getState().ticker === ticker }
}

/** Re-centre the distributions on the current assumptions (also discards edits). */
export async function mcReset(ticker: string, a: Assumptions | RIAssumptions, model: Model = 'fcff', op?: Op) {
  const cfg = await getMCDefaults(ticker, a, model, op?.signal)
  if (op ? !op.live() : useMC.getState().ticker !== ticker) return null
  useMC.getState().patch({ config: cfg, defaults: cfg, defaultsKey: JSON.stringify(a) })
  return cfg
}

/** The Reset button: same busy / error handling as a run, so Run can't race it and a 422 shows in the banner. */
export async function mcResetAction(ticker: string, a: Assumptions | RIAssumptions, model: Model = 'fcff') {
  const op = begin(ticker)
  const { patch } = useMC.getState()
  patch({ busy: true, error: null })
  try {
    await mcReset(ticker, a, model, op)
  } catch (e) {
    if (op.live()) patch({ error: msg(e) })
  } finally {
    if (op.live()) patch({ busy: false })
  }
}

/** Screen-reader line when a simulation finishes: the median and the odds, the two numbers the tab leads with. */
export const mcDoneText = (median: number, pAbove: number | null, n: number) =>
  `Simulation complete, ${n.toLocaleString('en-US')} draws: median value ${fmtUsd(median)}${pAbove != null ? `, ${fmtPct(pAbove, 0)} chance the value is above the price` : ''}.`

/** Run with the current assumptions. Untouched distributions are re-centred first; edited ones are kept as typed. */
export async function mcRun(ticker: string, model: Model = 'fcff') {
  const { patch } = useMC.getState()
  const a = model === 'ri' ? useRI.getState().assumptions : useAssumptions.getState().assumptions
  if (!a) return
  const op = begin(ticker)
  patch({ busy: true, error: null })
  try {
    const { defaults, defaultsKey } = useMC.getState()
    let { config } = useMC.getState()
    if (!config || !isEdited(config, defaults) && defaultsKey !== JSON.stringify(a)) config = await mcReset(ticker, a, model, op)
    if (!config) return
    const { n, seed, mix: mixOn } = useMC.getState()
    const scenarios = useAssumptions.getState().defaults
    const mix = scenarios ? mixWeights(mixOn, model, useScenarioWeights.getState().byTicker[ticker]) : null
    const res = await runMC(ticker, { ...(model === 'ri' && { model }), assumptions: a, config, n, seed, ...(mix && scenarios && { mixture: { scenarios, weights: mix } }) }, op.signal)
    if (op.live()) {
      patch({ result: res, ranKey: mcKey(a, config, n, seed, mix) })
      announce(mcDoneText(res.percentiles.p50, res.prob_above_price, n)) // the run takes seconds: say when it is done (#80)
    }
  } catch (e) {
    if (op.live()) patch({ error: msg(e) })
  } finally {
    if (op.live()) patch({ busy: false })
  }
}
