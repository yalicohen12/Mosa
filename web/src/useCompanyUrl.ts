import { useCallback, useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { notify } from '@/lib/notify'
import { useDcfWeights } from './dcfWeight'
import { useUrlSync } from './hooks'
import { checkWeight, droppedNotice, type Checked } from './urlCheck'
import { parseSearch, type Origin, type UrlInit } from './urlstate'

interface Opts<A, D> {
  ticker: string
  defaults: D
  /** validate a decoded link against the schema and slider bounds (checkFcffUrl / checkRiUrl) */
  check: (url: UrlInit | null) => Checked
  init: (ticker: string, defaults: D, url?: UrlInit | null) => void
  fromUrl: (url: UrlInit | null) => void
  origin: Origin
  live: A | null
  base: A | undefined
}

/** The company page's URL contract (#97): read and validate the link once per company load (URL > local draft >
 *  defaults), report out-of-range values, restore the Relative weight, keep the URL in sync, and follow Back / Forward. */
export function useCompanyUrl<A extends object, D extends Record<Origin, A>>(o: Opts<A, D>) {
  const { search } = useLocation()
  const weight = useDcfWeights((s) => s.byTicker[o.ticker])
  const setWeight = useDcfWeights((s) => s.set)
  const { ticker, defaults, check, init, fromUrl } = o
  useEffect(() => {
    const c = check(parseSearch(search))
    const wc = checkWeight(search)
    if (wc.w != null) setWeight(ticker, wc.w)
    init(ticker, defaults, c.url)
    const dropped = [...c.dropped, ...wc.dropped]
    if (dropped.length) void notify(droppedNotice(dropped), { kind: 'error' })
  }, [defaults]) // eslint-disable-line react-hooks/exhaustive-deps -- the URL is read once per company load; later edits flow state -> URL
  const onPop = useCallback((s: string) => {
    fromUrl(check(parseSearch(s)).url ?? null)
    const wc = checkWeight(s)
    if (wc.w != null) setWeight(ticker, wc.w)
  }, [check, fromUrl, setWeight, ticker])
  useUrlSync(o.origin, o.live, o.base, { weight, onPop })
}
