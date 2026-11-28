import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { PortfolioParams } from '../api/client'
import type { PortfolioToday as PT } from '../api/types'
import { fmtPct, fmtUsd } from '../format'
import { usePortfolioToday } from '../hooks'
import { Sub } from './Bits'
import { Controls } from './portfolio/Controls'
import { SortTable, type Col } from './portfolio/SortTable'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'

type Pick = PT['picks'][number]

const COLS: Col<Pick>[] = [
  { key: 'ticker', label: 'Stock', get: (r) => r.ticker, render: (r) => <Link className="font-medium text-primary hover:underline" to={`/c/${r.ticker}`}>{r.ticker}</Link> },
  { key: 'sector', label: 'Sector', get: (r) => r.sector },
  { key: 'price', label: 'Price', get: (r) => r.price, render: (r) => fmtUsd(r.price), right: true },
  { key: 'value', label: 'Mosa value', get: (r) => r.value, render: (r) => <span title={`bear ${fmtUsd(r.bear)} · bull ${fmtUsd(r.bull)} · as of ${r.value_asof}`}>{fmtUsd(r.value)}</span>, right: true },
  { key: 'discount', label: 'Below value', get: (r) => r.discount, render: (r) => fmtPct(r.discount, 0), right: true },
  { key: 'sell', label: 'Exit target', get: (r) => r.sell_target, render: (r) => fmtUsd(r.sell_target), right: true },
  { key: 'weight', label: 'Weight', get: (r) => r.weight, render: (r) => fmtPct(r.weight, 0), right: true },
]

export function PortfolioToday() {
  const [p, setP] = useState<PortfolioParams>({ tickers: '', scope: 'all', invert: false, slots: 10, buy: 0.2, sell: 0.2, conviction: 0, sectorCap: null, cost: 0, maxDrift: null })
  const q = usePortfolioToday(p)
  const r = q.data
  const skipped = r ? Object.keys(r.skipped).length : 0
  const mix = r ? Object.entries(r.sector_mix).sort((a, b) => b[1] - a[1]) : []
  return (
    <div className="grid grid-cols-1 items-start gap-4 min-[1100px]:grid-cols-[340px_minmax(0,1fr)]">
      <Card as="aside" className="min-[1100px]:sticky min-[1100px]:top-3">
        <details open className="group">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-[.95rem] font-semibold [&::-webkit-details-marker]:hidden">
            Settings <Sub>{p.slots} slots · buy {Math.round(p.buy * 100)}% below value</Sub>
            <span aria-hidden className="text-muted-foreground transition-transform group-open:rotate-180">▾</span>
          </summary>
          <div className="mt-3"><Controls today p={p} scopes={r?.scopes} onChange={setP} /></div>
        </details>
      </Card>
      <div className="flex min-w-0 flex-col gap-3.5">
        <p className="text-[.85rem] text-muted-foreground">If you started fresh today, the Backtest's rule would hold these: stocks priced well below Mosa's value, best-ranked first, equal weight. It is the same rule the Backtest tab tests, applied to today's prices; it is not a recommendation.</p>
        {r && r.pending.length > 0 && <p className="rounded-md border px-3 py-2 text-sm" role="status">Preparing company histories: {r.candidates + skipped} of {r.candidates + skipped + r.pending.length} ready. Results use what is ready and update on their own.</p>}
        {q.isPending && <Skeleton className="h-64 w-full" />}
        {q.isError && <p className="text-sm text-muted-foreground">The portfolio could not be loaded. Is the API running?</p>}
        {r && (
          <>
            <p className="text-sm" data-testid="summary">
              <b>{r.qualified}</b> of {r.candidates} stocks qualify; <b>{r.picks.length}</b> chosen for {r.slots} slots{r.cash_weight > 0 ? `, ${fmtPct(r.cash_weight, 0)} in cash` : ''}.
              {r.as_of && <span className="text-muted-foreground"> Prices as of {r.as_of}.</span>}
            </p>
            {r.picks.length > 0 ? <SortTable rows={r.picks} cols={COLS} init="discount" rowKey={(x) => x.ticker} maxHeight={520} /> : r.pending.length === 0 && <p className="text-sm text-muted-foreground">No stock is priced that far below its value under these settings.</p>}
            {mix.length > 0 && (
              <Card>
                <h2 className="mb-2 text-[.95rem] font-semibold">Sector mix</h2>
                <ul className="flex flex-col gap-1 text-sm" data-testid="mix">
                  {mix.map(([s, w]) => (
                    <li key={s} className="grid grid-cols-[10rem_minmax(0,1fr)_3rem] items-center gap-2">
                      <span className="truncate">{s}</span>
                      <span className="h-2 rounded-full bg-muted"><span className="block h-2 rounded-full bg-primary" style={{ width: `${w * 100}%` }} /></span>
                      <span className="text-right tabular-nums">{fmtPct(w, 0)}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
            {r.near_misses.length > 0 && (
              <Card>
                <h2 className="mb-2 text-[.95rem] font-semibold">Not chosen</h2>
                <ul className="flex flex-col gap-0.5 text-sm" data-testid="misses">
                  {r.near_misses.map((m) => <li key={m.ticker}><Link className="font-medium text-primary hover:underline" to={`/c/${m.ticker}`}>{m.ticker}</Link> <span className="text-muted-foreground">{m.sector} · {fmtPct(m.discount, 0)} below value · {m.reason}</span></li>)}
                </ul>
              </Card>
            )}
            <p className="rounded-md border border-dashed px-3 py-2 text-[.82rem] text-muted-foreground" data-testid="caution"><b className="text-foreground">Read with care.</b> {r.caution}</p>
            <p className="text-[.76rem] text-muted-foreground">{r.value_source}</p>
            {skipped > 0 && (
              <details className="text-sm text-muted-foreground"><summary className="cursor-pointer">{skipped} companies left out</summary>
                <ul className="mt-1">{Object.entries(r.skipped).map(([t, why]) => <li key={t}>{t}: {why}</li>)}</ul>
              </details>
            )}
          </>
        )}
      </div>
    </div>
  )
}
