import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useNavigationType } from 'react-router-dom'
import { DEFAULT_DCF_WEIGHT } from './dcfWeight'
import { useMedia } from './media'
import { useDragging, useSettled } from './drag'
import { useCoalesced } from './live'
import { buildSearch, parseSearch, type Origin, type Rec } from './urlstate'
import { getBaseRates, getCompany, getFinancials, getProvenance, getValueHistory, getValueBacktest, getPortfolioBacktest, getIcBacktest, getPortfolioToday, getSweep, getPlacebo, getTradeWalk, type PortfolioParams, getQuality, getQualityPeers, getRelative, getRoic, getRIValuation, getSensitivity, getValuation, searchTickers } from './api/client'
import type { Assumptions, AxisSpec, RIAssumptions, SensParam } from './api/types'

export function useDebouncedValue<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return v
}

/** Outside-view base rates for the slider strips: the universe changes weekly, so one fetch per ticker per session is plenty. */
export const useBaseRates = (ticker: string, enabled = true) =>
  useQuery({ queryKey: ['baserates', ticker], queryFn: ({ signal }) => getBaseRates(ticker, signal), enabled, placeholderData: keepPreviousData, staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** Quality scores for the Quality tab (#105); like statements, they change only with a new filing. */
export const useQuality = (ticker: string) =>
  useQuery({ queryKey: ['quality', ticker], queryFn: ({ signal }) => getQuality(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** Where the quality scores sit among industry peers (#105); the universe changes weekly. */
export const useQualityPeers = (ticker: string) =>
  useQuery({ queryKey: ['quality-peers', ticker], queryFn: ({ signal }) => getQualityPeers(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** ROIC tree and sustainable growth for the Overview tab (#118); changes only with a new filing. */
export const useRoic = (ticker: string) =>
  useQuery({ queryKey: ['roic', ticker], queryFn: ({ signal }) => getRoic(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** Normalised statements for the Financials tab; filings change at most daily. */
export const useFinancials = (ticker: string) =>
  useQuery({ queryKey: ['financials', ticker], queryFn: ({ signal }) => getFinancials(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** Provenance tree; fetched when the "Why this number" drawer opens. */
export const useProvenance = (ticker: string) =>
  useQuery({ queryKey: ['provenance', ticker], queryFn: ({ signal }) => getProvenance(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** Point-in-time value history for the price-vs-value chart; slow-moving, and the chart works without it while it loads. */
export const useValueHistory = (ticker: string) =>
  useQuery({ queryKey: ['value-history', ticker], queryFn: ({ signal }) => getValueHistory(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

export const useCompany = (ticker: string) =>
  useQuery({ queryKey: ['company', ticker], queryFn: ({ signal }) => getCompany(ticker, signal), staleTime: 3600e3, retry: false, refetchOnReconnect: false })

export function useTickerSearch(q: string) {
  const d = useDebouncedValue(q.trim(), 200)
  const r = useQuery({ queryKey: ['search', d], queryFn: ({ signal }) => searchTickers(d, signal), enabled: d.length > 0, placeholderData: keepPreviousData })
  // `settled`: the hits on screen answer exactly what is typed right now
  return { ...r, settled: d === q.trim() && !r.isPlaceholderData && !r.isFetching }
}

/** Live `matchMedia` match (false where unsupported, e.g. jsdom); same implementation as `useMedia`. */
export const useMediaQuery = useMedia

export function useDocTitle(title: string) {
  useEffect(() => { document.title = title }, [title])
}

/**
 * Mirrors the valuation into the query string, so the URL is a shareable valuation (#97): the scenario, the assumptions
 * that differ from it, and the Relative weight when it is not the default.
 * - Slider edits replace the history entry (debounced), so a drag never floods Back.
 * - A scenario apply or reset pushes one entry, so Back undoes it; `onPop` re-reads the URL when Back / Forward lands on
 *   an entry this hook did not just write. (Tab switches replace, see Tabs, so Back leaves the company.)
 */
export function useUrlSync(origin: Origin, a: object | null, base: object | undefined, opts: { weight?: number | null; onPop?: (search: string) => void } = {}) {
  const nav = useNavigate()
  const navType = useNavigationType()
  const { search } = useLocation()
  const { weight, onPop } = opts
  const w = weight == null || Math.abs(weight - DEFAULT_DCF_WEIGHT) < 1e-9 ? null : weight
  const written = useRef(search)
  const lastOrigin = useRef(origin)
  useEffect(() => {
    if (!a || !base) return
    const push = origin !== lastOrigin.current
    const id = setTimeout(() => {
      lastOrigin.current = origin
      const q = buildSearch(origin, a as Rec, base as Rec, w)
      if (q === search) return
      written.current = q
      nav({ search: q }, { replace: !push })
    }, push ? 0 : 300)
    return () => clearTimeout(id)
  }, [origin, a, base, w, search, nav])
  useEffect(() => {
    if (navType !== 'POP' || search === written.current) return
    written.current = search
    lastOrigin.current = parseSearch(search)?.origin ?? 'base' // the state is about to come from this URL: no push back
    onPop?.(search)
  }, [navType, search, onPop])
}

/** Result view: last good data survives 422s; `stale` drives dimming; `retry` re-sends the same request (server errors). */
function useLive<T>(q: { data: T | undefined; isFetching: boolean; error: Error | null; refetch: () => unknown }, pending: boolean) {
  const good = useRef<T | undefined>(undefined)
  if (q.data !== undefined) good.current = q.data
  const { refetch } = q
  const retry = useCallback(() => { void refetch() }, [refetch])
  return { data: good.current, stale: pending || q.isFetching, error: q.error, retry }
}

/** Keeps the latest reverse-DCF table for this ticker, so results computed without it (mid-drag) still show one. */
function useHeldReverse<T extends { reverse?: unknown }>(ticker: string, data: T | undefined): T | undefined {
  const [held, setHeld] = useState<{ ticker: string; reverse: T['reverse'] } | null>(null)
  const rev = data?.reverse
  if (rev != null && (held?.ticker !== ticker || held.reverse !== rev)) setHeld({ ticker, reverse: rev })
  if (!data || rev != null || held?.ticker !== ticker) return data
  return { ...data, reverse: held.reverse }
}

export function useValuation(ticker: string, a: Assumptions | null) {
  const [d, settle, pending] = useCoalesced(a, ticker)
  const reverse = !useDragging() // mid-drag: skip the reverse solves; release re-requests with them (#62)
  const q = useQuery({
    queryKey: ['valuation', ticker, JSON.stringify(d), reverse],
    queryFn: ({ signal }) => getValuation(ticker, d!, signal, { reverse }),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  settle(q.isFetching)
  const live = useLive(q, pending)
  return { ...live, data: useHeldReverse(ticker, live.data) }
}

export function useRIValuation(ticker: string, a: RIAssumptions | null) {
  const [d, settle, pending] = useCoalesced(a, ticker)
  const reverse = !useDragging()
  const q = useQuery({
    queryKey: ['valuation-ri', ticker, JSON.stringify(d), reverse],
    queryFn: ({ signal }) => getRIValuation(ticker, d!, signal, { reverse }),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  settle(q.isFetching)
  const live = useLive(q, pending)
  return { ...live, data: useHeldReverse(ticker, live.data) }
}

export const RI_AXES: { x: AxisSpec; y: AxisSpec } = {
  x: { param: 'cost_of_equity', step: 0.005, n: 9 },
  y: { param: 'roe_end', step: 0.01, n: 7 },
}

export function useRISensitivity(ticker: string, a: RIAssumptions | null) {
  const [d, settle, pending] = useCoalesced(useSettled(a), ticker) // the grid follows only settled inputs (#62)
  const q = useQuery({
    queryKey: ['sensitivity-ri', ticker, JSON.stringify(d)],
    queryFn: ({ signal }) => getSensitivity(ticker, { model: 'ri', assumptions: d!, ...RI_AXES }, signal),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  settle(q.isFetching)
  return useLive(q, pending)
}

export const DEFAULT_AXES: { x: AxisSpec; y: AxisSpec } = {
  x: { param: 'wacc' as SensParam, step: 0.005, n: 9 },
  y: { param: 'terminal_growth' as SensParam, step: 0.0025, n: 7 },
}

export function useSensitivity(ticker: string, a: Assumptions | null) {
  const [d, settle, pending] = useCoalesced(useSettled(a), ticker) // the grid follows only settled inputs (#62)
  const q = useQuery({
    queryKey: ['sensitivity', ticker, JSON.stringify(d)],
    queryFn: ({ signal }) => getSensitivity(ticker, { assumptions: d!, ...DEFAULT_AXES }, signal),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  settle(q.isFetching)
  // the inputs the grid on screen was computed for, so a drag can be estimated off it (#69)
  const [inputs, setInputs] = useState<Assumptions | null>(null)
  if (q.data !== undefined && !q.isPlaceholderData && d && JSON.stringify(inputs) !== JSON.stringify(d)) setInputs(d)
  return { ...useLive(q, pending), inputs }
}

/** Relative valuation for the user's live inputs. The DCF/RI weight is not part of the request: both legs come back and
 *  the blend is computed in the browser (`withBlend`, #72), so only peer or assumption changes refetch. */
export function useRelative(ticker: string, live: Assumptions | RIAssumptions | null = null) {
  // a drag on the assumption sliders sends at most one request at a time
  const [d, settle, pending] = useCoalesced({ a: live }, ticker)
  const q = useQuery({
    queryKey: ['relative', ticker, d.a ? JSON.stringify(d.a) : null],
    queryFn: ({ signal }) => getRelative(ticker, DEFAULT_DCF_WEIGHT, signal, d.a),
    placeholderData: keepPreviousData, staleTime: 300e3, retry: false, // first call per ticker computes peers (~10 s)
  })
  settle(q.isFetching)
  return { ...q, stale: pending || (q.isFetching && !q.isPending) }
}

/** Value-vs-price backtest; fetched only when the section is opened (`enabled`), since it walks 5 years of daily prices. */
export const useValueBacktest = (ticker: string, buy: number, sell: number, enabled: boolean) =>
  useQuery({ queryKey: ['value-backtest', ticker, buy, sell], queryFn: ({ signal }) => getValueBacktest(ticker, buy, sell, signal), enabled, placeholderData: keepPreviousData, staleTime: 3600e3, retry: false, refetchOnReconnect: false })

/** The market (or chosen tickers) as one portfolio. While companies are still being prepared the server returns what is ready and lists the rest as pending, so poll until none are. */
export const usePortfolioBacktest = (p: PortfolioParams) =>
  useQuery({ queryKey: ['portfolio-backtest', p], queryFn: ({ signal }) => getPortfolioBacktest(p, signal), placeholderData: keepPreviousData, staleTime: 300e3, retry: false,
    refetchInterval: (q) => (q.state.data?.pending.length ? 4000 : false) })

/** Signal quality of the value gap over the same market list; polls while companies are still being prepared. */
export const useIcBacktest = (p: Pick<PortfolioParams, 'tickers' | 'scope' | 'universe' | 'pitMembers'>) =>
  useQuery({ queryKey: ['ic-backtest', p.tickers, p.scope, p.universe, !!p.pitMembers], queryFn: ({ signal }) => getIcBacktest(p, signal), placeholderData: keepPreviousData, staleTime: 300e3, retry: false,
    refetchInterval: (q) => (q.state.data?.pending.length ? 4000 : false) })

/** Today's portfolio under the backtest rule; polls while companies are still being prepared. */
export const usePortfolioToday = (p: PortfolioParams) =>
  useQuery({ queryKey: ['portfolio-today', p], queryFn: ({ signal }) => getPortfolioToday(p, signal), placeholderData: keepPreviousData, staleTime: 300e3, retry: false,
    refetchInterval: (q) => (q.state.data?.pending.length ? 4000 : false) })

/** Every slots x ranking x threshold combination over one window; opt-in, since it runs the portfolio ~300 times. */
export const useSweep = (p: PortfolioParams, years: number, enabled: boolean) =>
  useQuery({ queryKey: ['portfolio-sweep', p.tickers, p.scope, p.universe, p.invert, p.sectorCap, p.cost, p.maxDrift, !!p.pitMembers, years], queryFn: ({ signal }) => getSweep(p, years, signal), enabled, staleTime: 300e3, retry: false })

/** Random-signal control for the selected horizon (30 shuffled runs, so slower than the main query). */
export const usePlacebo = (p: PortfolioParams, years: number | undefined) =>
  useQuery({ queryKey: ['portfolio-placebo', p, years], queryFn: ({ signal }) => getPlacebo(p, years!, signal), enabled: years != null, placeholderData: keepPreviousData, staleTime: 300e3, retry: false })

/** Price and Mosa value of one stock in the backtest, to draw a single trade against. */
export const useTradeWalk = (ticker: string | null, years: number) =>
  useQuery({ queryKey: ['portfolio-walk', ticker, years], queryFn: ({ signal }) => getTradeWalk(ticker!, years, signal), enabled: !!ticker, staleTime: 300e3, retry: false })
