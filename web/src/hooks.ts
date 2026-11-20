import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ApiError, getCompany, getRelative, getRIValuation, getSensitivity, getValuation, searchTickers } from './api/client'
import type { Assumptions, AxisSpec, RIAssumptions, SensParam } from './api/types'

export function useDebouncedValue<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setV(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return v
}

export const useCompany = (ticker: string) =>
  useQuery({ queryKey: ['company', ticker], queryFn: ({ signal }) => getCompany(ticker, signal), staleTime: 3600e3, retry: false })

export function useTickerSearch(q: string) {
  const d = useDebouncedValue(q.trim(), 200)
  return useQuery({ queryKey: ['search', d], queryFn: ({ signal }) => searchTickers(d, signal), enabled: d.length > 0, placeholderData: keepPreviousData })
}

/** Result view: last good data survives 422s; `stale` drives dimming. */
function useLive<T>(q: { data: T | undefined; isFetching: boolean; error: Error | null }, pending: boolean) {
  const good = useRef<T | undefined>(undefined)
  if (q.data !== undefined) good.current = q.data
  return { data: good.current, stale: pending || q.isFetching, error: q.error instanceof ApiError ? q.error : q.error }
}

export function useValuation(ticker: string, a: Assumptions | null) {
  const d = useDebouncedValue(a, 150)
  const q = useQuery({
    queryKey: ['valuation', ticker, JSON.stringify(d)],
    queryFn: ({ signal }) => getValuation(ticker, d!, signal),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  return useLive(q, a !== d)
}

export function useRIValuation(ticker: string, a: RIAssumptions | null) {
  const d = useDebouncedValue(a, 150)
  const q = useQuery({
    queryKey: ['valuation-ri', ticker, JSON.stringify(d)],
    queryFn: ({ signal }) => getRIValuation(ticker, d!, signal),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  return useLive(q, a !== d)
}

export const RI_AXES: { x: AxisSpec; y: AxisSpec } = {
  x: { param: 'cost_of_equity', step: 0.005, n: 9 },
  y: { param: 'roe_end', step: 0.01, n: 7 },
}

export function useRISensitivity(ticker: string, a: RIAssumptions | null) {
  const d = useDebouncedValue(a, 300)
  const q = useQuery({
    queryKey: ['sensitivity-ri', ticker, JSON.stringify(d)],
    queryFn: ({ signal }) => getSensitivity(ticker, { model: 'ri', assumptions: d!, ...RI_AXES }, signal),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  return useLive(q, a !== d)
}

export const DEFAULT_AXES: { x: AxisSpec; y: AxisSpec } = {
  x: { param: 'wacc' as SensParam, step: 0.005, n: 9 },
  y: { param: 'terminal_growth' as SensParam, step: 0.0025, n: 7 },
}

export function useSensitivity(ticker: string, a: Assumptions | null) {
  const d = useDebouncedValue(a, 300)
  const q = useQuery({
    queryKey: ['sensitivity', ticker, JSON.stringify(d)],
    queryFn: ({ signal }) => getSensitivity(ticker, { assumptions: d!, ...DEFAULT_AXES }, signal),
    enabled: !!d, placeholderData: keepPreviousData, retry: false,
  })
  return useLive(q, a !== d)
}

export function useRelative(ticker: string, dcfWeight: number) {
  const w = useDebouncedValue(dcfWeight, 300)
  const q = useQuery({
    queryKey: ['relative', ticker, w],
    queryFn: ({ signal }) => getRelative(ticker, w, signal),
    placeholderData: keepPreviousData, staleTime: 300e3, retry: false, // first call per ticker computes peers (~10 s)
  })
  return { ...q, stale: w !== dcfWeight || (q.isFetching && !q.isPending) }
}
