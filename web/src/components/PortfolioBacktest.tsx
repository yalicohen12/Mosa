import { PortfolioBound } from './SurvivorshipBound'
import { Warmup } from './portfolio/Warmup'
import { useMemo, useRef, useState } from 'react'
import type { PortfolioParams } from '../api/client'
import { equityOption } from '../charts/portfolioOptions'
import { usePortfolioBacktest } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { useMediaQuery } from '../hooks'
import { chartHeight, ChartFrame } from './ChartFrame'
import { Sub } from './Bits'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Controls } from './portfolio/Controls'
import { PitNote } from './portfolio/PitNote'
import { SettingsTab } from './portfolio/SettingsTab'
import { Summary } from './portfolio/Summary'
import { TradesTab } from './portfolio/TradesTab'
import type { PortfolioBacktest as PB } from '../api/types'

type H = PB['horizons'][number]

function Curve({ h, invert }: { h: H; invert: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const opt = useMemo(() => equityOption({ t, h, invert, compact }), [t, h, invert, compact])
  const ref = useEChart(opt, undefined, box)
  return <ChartFrame chartRef={ref} title="Growth" sub={`last ${h.years} years`} height={chartHeight(compact)} aria={`Growth over ${h.years} years: the rule, the same companies held, the S&P 500, the equal-weight S&P 500 and the Nasdaq 100`} />
}

const n = (v: unknown) => (typeof v === 'number' ? v : null)
const LIST: Record<string, string> = { unfiltered: 'companies Mosa rates reliable today', filtered: 'companies Mosa rates reliable today whose value history stays within 0.5x-2x of today\'s value', preregistered: 'the largest companies by 2015 revenue that still have a ticker' }

/** The company list is picked with hindsight; say how, and how many names each step removed. */
function UniverseNote({ u, used, delisted }: { u: Record<string, unknown>; used: number; delisted: string[] }) {
  if (u.pit) return <PitNote pit={u.pit as Record<string, unknown>} />
  const cand = n(u.candidates), nr = n(u.removed_not_reliable_fcff), pit = n(u.removed_pit_over_live), sc = n(u.removed_by_scope)
  return (
    <p className="text-sm text-muted-foreground" data-testid="universe-note">
      List: {LIST[String(u.mode)] ?? 'custom'} ({used} here). <b className="text-foreground">Survivorship bias:</b> only companies that trade today are in it; failed or acquired companies are missing
      {cand != null && nr != null && <>. Removed before this list: {nr} of {cand} candidates (not reliable or not valued by the cash-flow model)</>}
      {pit != null && <>; {pit} more whose old value disagreed with today's by more than 2x (a filter applied after the fact)</>}
      {sc ? <>; {sc} outside the chosen index (today's members)</> : null}
      . {delisted.length > 0 ? `${delisted.length} stopped trading in the window (${delisted.slice(0, 5).join(', ')}${delisted.length > 5 ? ', ...' : ''}) and are counted as a total loss.` : 'None of these stopped trading, as expected for a list of current tickers.'}
    </p>
  )
}

const tabClass = 'px-3 py-1 text-[.85rem]'

export function PortfolioBacktest() {
  const [p, setP] = useState<PortfolioParams>({ tickers: '', scope: 'all', universe: 'unfiltered', invert: false, slots: 10, buy: 0.2, sell: 0.2, conviction: 0, sectorCap: null, cost: 0, maxDrift: null })
  const [years, setYears] = useState(5)
  const wide = useMediaQuery('(min-width: 1100px)')
  const q = usePortfolioBacktest(p)
  const r = q.data
  const h = r?.horizons.find((x) => x.years === years) ?? r?.horizons.at(-1)
  const skipped = r ? Object.keys(r.skipped).length : 0
  const total = r ? r.used.length + r.pending.length + skipped : 0
  return (
    <div className="grid grid-cols-1 items-start gap-4 min-[1100px]:grid-cols-[340px_minmax(0,1fr)]">
      {/* the valuation tab's rail width; native disclosure, open beside the results on desktop, tucked away on narrow screens */}
      <Card as="aside" className="min-[1100px]:sticky min-[1100px]:top-3">
        <details open={wide} key={String(wide)} className="group">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-[.95rem] font-semibold [&::-webkit-details-marker]:hidden">
            Settings <Sub>{p.invert ? 'mirror · ' : ''}{p.tickers.trim() ? 'your tickers' : p.scope === 'all' ? 'whole list' : p.scope} · {p.slots} slots · buy {Math.round(p.buy * 100)}% / sell {Math.round(p.sell * 100)}%</Sub>
            <span aria-hidden className="text-muted-foreground transition-transform group-open:rotate-180">▾</span>
          </summary>
          <div className="mt-3"><Controls p={p} scopes={r?.scopes} onChange={setP} /></div>
        </details>
      </Card>
      <div className="flex min-w-0 flex-col gap-3.5">
        <section className="flex flex-col gap-1.5" aria-label="What this tests">
          <h2 className="text-lg font-semibold leading-snug">What if you only owned stocks Mosa says are cheap?</h2>
          <p className="text-[.95rem] leading-relaxed">
            Over the past 1, 3, 5 or 10 years, buy a stock when its price falls well below Mosa's value, sell it when the price climbs well above, and see what you would have made against simply holding the same companies, the S&P 500 and the Nasdaq 100.
          </p>
          <p className="text-sm text-muted-foreground">Change the rule on the left; the tiles below update.</p>
          {r && <UniverseNote u={r.universe} used={r.used.length} delisted={Object.keys(r.delisted)} />}
        </section>
        {r && r.pending.length > 0 && (
          <Warmup ready={r.used.length + skipped} total={total} note="The first run builds 10 years of values per company and takes a few minutes." />
        )}
        {q.isPending && <Skeleton className="h-64 w-full" />}
        {q.isError && <p className="text-sm text-muted-foreground">The backtest could not be loaded. Is the API running?</p>}
        {r && r.horizons.length === 0 && r.pending.length === 0 && <p className="text-sm text-muted-foreground">Nothing to test: {skipped ? `none of these companies has a value history (${Object.values(r.skipped)[0]}).` : 'no companies selected.'}</p>}
        {r && h && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[.95rem] font-semibold">Last {h.years} years</h2>
              <ToggleGroup type="single" value={String(h.years)} onValueChange={(v) => v && setYears(Number(v))} aria-label="Period">
                {r.horizons.map((x) => <ToggleGroupItem key={x.years} value={String(x.years)}>{x.years}y</ToggleGroupItem>)}
              </ToggleGroup>
            </div>
            {p.invert && <p className="rounded-md border border-overvalued/40 bg-overvalued-bg px-3 py-2 text-sm">This is the mirror image of the real rule: it buys stocks priced <b>above</b> Mosa's value and sells them once they fall <b>below</b> it. If Mosa's value carries information, this should do clearly worse than the real rule.</p>}
            <Summary h={h} invert={p.invert} p={p} />
            <Curve h={h} invert={p.invert} />
            <PortfolioBound r={r} years={h.years} />
            <Card>
              <Tabs defaultValue="trades">
                <TabsList><TabsTrigger value="trades" className={tabClass}>Trades <span className="opacity-70">{h.portfolio.trades.length}</span></TabsTrigger><TabsTrigger value="settings" className={tabClass}>Compare settings</TabsTrigger></TabsList>
                <TabsContent value="trades"><TradesTab h={h} sectors={r.sectors} years={h.years} /></TabsContent>
                <TabsContent value="settings"><SettingsTab p={p} years={h.years} onApply={(a) => setP({ ...p, ...a })} /></TabsContent>
              </Tabs>
            </Card>
            {skipped > 0 && (
              <details className="text-sm text-muted-foreground"><summary className="cursor-pointer">{skipped} companies left out</summary>
                <ul className="mt-1">{Object.entries(r.skipped).map(([t, why]) => <li key={t}>{t}: {why}</li>)}</ul>
              </details>
            )}
            <p className="text-[.76rem] text-muted-foreground">{r.method}</p>
          </>
        )}
      </div>
    </div>
  )
}
