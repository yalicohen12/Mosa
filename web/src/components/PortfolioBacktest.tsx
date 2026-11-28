import { useMemo, useRef, useState } from 'react'
import type { PortfolioParams } from '../api/client'
import { equityOption } from '../charts/portfolioOptions'
import { usePortfolioBacktest } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { Card, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Controls } from './portfolio/Controls'
import { SettingsTab } from './portfolio/SettingsTab'
import { Summary } from './portfolio/Summary'
import { TradesTab } from './portfolio/TradesTab'
import type { PortfolioBacktest as PB } from '../api/types'

type H = PB['horizons'][number]

function Curve({ h, invert }: { h: H; invert: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const opt = useMemo(() => equityOption({ t, h, invert, compact }), [t, h, invert, compact])
  useEChart(opt, undefined, box)
  return <div ref={box} role="img" aria-label={`Growth over ${h.years} years: the rule, the same companies held, the S&P 500 and the Nasdaq 100`} style={{ height: compact ? 230 : 290 }} />
}

const tabClass = 'px-3 py-1 text-[.85rem]'

export function PortfolioBacktest() {
  const [p, setP] = useState<PortfolioParams>({ tickers: '', scope: 'all', invert: false, slots: 10, buy: 0.2, sell: 0.2, conviction: 0, sectorCap: null })
  const [years, setYears] = useState(5)
  const q = usePortfolioBacktest(p)
  const r = q.data
  const h = r?.horizons.find((x) => x.years === years) ?? r?.horizons.at(-1)
  const skipped = r ? Object.keys(r.skipped).length : 0
  const total = r ? r.used.length + r.pending.length + skipped : 0
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[17.5rem_minmax(0,1fr)]">
      <Card className="p-4 lg:sticky lg:top-4">
        <CardTitle>Settings</CardTitle>
        <div className="mt-3"><Controls p={p} scopes={r?.scopes} onChange={setP} /></div>
      </Card>
      <div className="flex min-w-0 flex-col gap-4">
        <p className="text-sm text-muted-foreground">Hold only stocks priced well below Mosa's value (or, as a check, the opposite), sell when they are well above, and compare with holding the same companies, the S&P 500 and the Nasdaq 100 over the same days. Only companies Mosa values reliably are included{r ? ` (${r.used.length} here)` : ''}.</p>
        {r && r.pending.length > 0 && (
          <p className="rounded-md border px-3 py-2 text-sm" role="status">Preparing company histories: {r.used.length + skipped} of {total} ready. The first run builds 10 years of values per company and takes a few minutes; results use what is ready and update on their own.</p>
        )}
        {q.isPending && <Skeleton className="h-64 w-full" />}
        {q.isError && <p className="text-sm text-muted-foreground">The backtest could not be loaded. Is the API running?</p>}
        {r && r.horizons.length === 0 && r.pending.length === 0 && <p className="text-sm text-muted-foreground">Nothing to test: {skipped ? `none of these companies has a value history (${Object.values(r.skipped)[0]}).` : 'no companies selected.'}</p>}
        {r && h && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold">Last {h.years} years</h2>
              <ToggleGroup type="single" value={String(h.years)} onValueChange={(v) => v && setYears(Number(v))} aria-label="Period">
                {r.horizons.map((x) => <ToggleGroupItem key={x.years} value={String(x.years)}>{x.years}y</ToggleGroupItem>)}
              </ToggleGroup>
            </div>
            {p.invert && <p className="rounded-md border border-overvalued/40 bg-overvalued-bg px-3 py-2 text-sm">This is the mirror image of the real rule: it buys stocks priced <b>above</b> Mosa's value and sells them once they fall <b>below</b> it. If Mosa's value carries information, this should do clearly worse than the real rule.</p>}
            <Summary h={h} invert={p.invert} />
            <Card className="p-3"><Curve h={h} invert={p.invert} /></Card>
            <Card className="p-3">
              <Tabs defaultValue="trades">
                <TabsList><TabsTrigger value="trades" className={tabClass}>Trades <span className="text-muted-foreground">{h.portfolio.trades.length}</span></TabsTrigger><TabsTrigger value="settings" className={tabClass}>Compare settings</TabsTrigger></TabsList>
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
