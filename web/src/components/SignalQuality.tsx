import { useMemo, useRef, useState } from 'react'
import type { IcBacktest } from '../api/types'
import { icSeriesOption, quantileOption } from '../charts/icOptions'
import { fmtPct } from '../format'
import { useIcBacktest } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { chartHeight, ChartFrame } from './ChartFrame'
import { SortTable, type Col } from './portfolio/SortTable'
import { Warmup } from './portfolio/Warmup'
import { UNIVERSES, UniverseNote } from './portfolio/UniverseNote'
import type { Universe } from '../api/client'
import { IcBound } from './SurvivorshipBound'

type H = IcBacktest['horizons'][number]
type Stock = IcBacktest['stocks'][number]
const NA = 'n/a'
const num = (v: number | null | undefined, dp = 2) => (v == null ? NA : `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(dp)}`)
const label = (m: number) => (m % 12 === 0 ? `${m / 12}y` : `${m}m`)
const tone = (v: number | null | undefined) => (v == null ? '' : v > 0 ? 'text-undervalued' : v < 0 ? 'text-overvalued' : '')

function Stat({ name, value, sub, lead }: { name: string; value: string; sub?: string; lead?: boolean }) {
  return (
    <div className={`rounded-[10px] border px-3 py-2.5 ${lead ? 'border-primary bg-primary/5' : ''}`}>
      <div className="text-[.78rem] text-muted-foreground">{name}</div>
      <div className="text-xl font-semibold tabular-nums">{value}</div>
      {sub && <div className="mt-0.5 text-[.78rem] tabular-nums text-muted-foreground">{sub}</div>}
    </div>
  )
}

/** A plain-language line under a section: what it shows and how to read it. */
const Plain = ({ children }: { children: React.ReactNode }) => <p className="text-sm leading-relaxed text-muted-foreground" data-testid="ic-plain">{children}</p>

/** One sentence on whether the headline IC is distinguishable from luck, from its Newey-West t. */
function verdict(h: H): string {
  const m = h.raw.mean, t = h.raw.t_nw
  if (m == null || t == null) return 'Not enough dates to say anything.'
  if (t >= 2) return m > 0 ? 'The link is positive and unlikely to be luck, though the dates overlap, so it is weaker than it looks.' : 'The link is negative and unlikely to be luck: the stocks called cheap did worse.'
  if (t > -2 && t < 1) return 'Indistinguishable from noise: no reliable link at this horizon.'
  return 'A hint, but not strong enough to rule out luck.'
}

/** Mean IC, its Newey-West t, hit rate and how many dates stand behind it, for the chosen horizon. */
function Cards({ h }: { h: H }) {
  const r = h.raw, no = h.non_overlap, sn = h.sector_neutral
  const q = h.quantiles
  return (
    <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4" data-testid="ic-cards">
      <Stat lead name="Mean rank IC" value={num(r.mean, 3)} sub={`t ${num(r.t_nw, 1)} (Newey-West) · ${r.n} dates`} />
      <Stat name="Hit rate · IR" value={r.hit == null ? NA : fmtPct(r.hit, 0)} sub={`dates with IC above zero · IR ${num(r.ir, 2)}`} />
      <Stat name="Non-overlapping" value={num(no.mean, 3)} sub={`t ${num(no.t_naive, 1)} · only ${no.n} independent dates`} />
      <Stat name="Sector-neutral" value={num(sn.mean, 3)} sub={`t ${num(sn.t_nw, 1)} · ${sn.n} dates`} />
      {q && <Stat name="Cheapest minus priciest" value={fmtPct(q.spread.mean, 1)} sub={`t ${num(q.spread.t_nw, 1)} · bucket order ${num(q.monotonicity, 2)}`} />}
      <Stat name="Stocks closing the gap" value={h.ec_share_positive == null ? NA : fmtPct(h.ec_share_positive, 0)} sub={`of ${h.ec_stocks} · median slope ${num(h.ec_median_beta, 2)}${h.ec_median_half_life_months != null ? ` · half-life ${Math.round(h.ec_median_half_life_months)} months` : ''}`} />
    </div>
  )
}

function IcChart({ h }: { h: H }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const opt = useMemo(() => icSeriesOption({ t, h, compact }), [t, h, compact])
  const ref = useEChart(opt, undefined, box)
  return <ChartFrame chartRef={ref} title="Rank IC over time" sub={`${label(h.months)} forward return`} height={chartHeight(compact)} aria={`Rank correlation between the value gap and the ${label(h.months)} forward return at each quarter-end`}
    summary="Above zero: the stocks Mosa called cheapest did better than the ones it called dear. Each point is one quarter-end's cross-section; neighbouring points share most of their forward window." />
}

function QuantileChart({ h }: { h: H }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const q = h.quantiles
  const opt = useMemo(() => (q ? quantileOption({ t, q, compact }) : {}), [t, q, compact])
  const ref = useEChart(opt, undefined, box)
  return <ChartFrame chartRef={ref} title="Return by value gap" sub={q ? `${q.buckets === 5 ? 'quintiles' : 'terciles'} · ${label(h.months)}` : undefined} height={chartHeight(compact, 240, 220)} status={q ? 'ready' : 'empty'} message="Not enough stocks per date."
    aria={`Average ${label(h.months)} log return of stocks grouped by how far Mosa's value is above the price`} />
}

/** Mean within-sector IC by horizon: a cell needs 5 names on at least 12 dates. */
function SectorHeatmap({ r }: { r: IcBacktest }) {
  const ms = r.horizons.map((h) => h.months)
  return (
    <Card>
      <h3 className="mb-1 text-[.95rem] font-semibold">By sector <span className="text-[.85em] font-normal text-muted-foreground">mean rank IC inside each sector</span></h3>
      <div className="overflow-auto">
        <table className="w-full text-[.82rem] tabular-nums" data-testid="ic-sectors">
          <thead><tr className="text-muted-foreground"><th scope="col" className="px-2 py-1 text-left font-normal">Sector</th><th scope="col" className="px-2 py-1 text-right font-normal">Stocks</th>{ms.map((m) => <th key={m} scope="col" className="px-2 py-1 text-right font-normal">{label(m)}</th>)}</tr></thead>
          <tbody>
            {r.sectors.map((s) => (
              <tr key={s.sector} className="border-t">
                <th scope="row" className="whitespace-nowrap px-2 py-1 text-left font-normal">{s.sector}</th>
                <td className="px-2 py-1 text-right text-muted-foreground">{s.tickers}</td>
                {s.cells.map((c) => {
                  const k = c.mean_ic == null ? 0 : Math.min(1, Math.abs(c.mean_ic) / 0.3) * 55
                  return (
                    <td key={c.months} className="px-2 py-1 text-right" style={c.mean_ic == null ? undefined : { background: `color-mix(in srgb, var(${c.mean_ic >= 0 ? '--heat-under' : '--heat-over'}) ${k}%, transparent)` }}
                      title={`${c.n_dates} dates`}>
                      {c.mean_ic == null ? <span className="text-muted-foreground">{NA}</span> : <>{num(c.mean_ic, 2)} <span className="text-[.7rem] text-muted-foreground">{c.n_dates}</span></>}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-[.76rem] text-muted-foreground">Small number: dates behind the average. n/a: fewer than 5 stocks per date or fewer than 12 dates. Sectors are today's, not point-in-time.</p>
    </Card>
  )
}

function StockTable({ r, months }: { r: IcBacktest; months: number }) {
  const slope = (s: Stock) => s.slopes.find((x) => x.months === months)
  const cols: Col<Stock>[] = [
    { key: 'ticker', label: 'Ticker', get: (s) => s.ticker },
    { key: 'sector', label: 'Sector', get: (s) => s.sector },
    { key: 'points', label: 'Dates', get: (s) => s.points, right: true },
    { key: 'beta', label: `Slope ${label(months)}`, get: (s) => slope(s)?.beta ?? null, right: true, render: (s) => <span className={tone(slope(s)?.beta)}>{num(slope(s)?.beta, 2)}</span> },
    { key: 'hl', label: 'Half-life (months)', get: (s) => slope(s)?.half_life_months ?? null, right: true, render: (s) => (slope(s)?.half_life_months == null ? NA : Math.round(slope(s)!.half_life_months!)) },
    { key: 'n', label: 'Points', get: (s) => slope(s)?.n ?? 0, right: true },
  ]
  return <SortTable rows={r.stocks} cols={cols} init="beta" rowKey={(s) => s.ticker} />
}

export function SignalQuality() {
  const [months, setMonths] = useState(12)
  const [universe, setUniverse] = useState<Universe>('unfiltered')
  const [pitMembers, setPit] = useState(false)
  const q = useIcBacktest({ tickers: '', scope: 'all', universe, pitMembers })
  const r = q.data
  const h = r?.horizons.find((x) => x.months === months) ?? r?.horizons.at(-1)
  const skipped = r ? Object.keys(r.skipped).length : 0
  return (
    <div className="flex min-w-0 flex-col gap-3.5">
      <section className="flex flex-col gap-1.5" aria-label="What this tests">
        <h2 className="text-lg font-semibold leading-snug">Does Mosa's value gap predict what the price does next?</h2>
        <p className="text-[.95rem] leading-relaxed">At each quarter-end, rank the stocks by how far Mosa's value is above the price, then see whether the high-gap stocks did better over the next 3 months to 3 years. Zero means no information; above zero means the gap helped.</p>
        <p className="text-sm text-muted-foreground">{r && r.dates ? `${r.used.length} companies, ${r.dates} quarter-ends from ${r.first} to ${r.last}. ` : ''}Long horizons have few independent dates, so read the t-statistics, not just the averages.</p>
      </section>
      <label className="flex flex-col gap-1 text-sm sm:w-80">Company list
        <select aria-label="Company list" className="h-8 rounded-md border bg-background px-2 text-sm" value={universe} onChange={(e) => setUniverse(e.currentTarget.value as Universe)}>
          {UNIVERSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" aria-label="Only stocks that were in the S&P 500 at the time" checked={pitMembers} onChange={(e) => setPit(e.currentTarget.checked)} />Only stocks that were in the S&P 500 at the time <span className="text-[.76rem] text-muted-foreground">(each quarter-end ranks only that date's members; leavers included)</span></label>
      {r && <UniverseNote u={r.universe ?? {}} used={r.used.length} delisted={[]} />}
      {r && r.pending.length > 0 && <Warmup ready={r.used.length + skipped} total={r.used.length + r.pending.length + skipped} note="The first run builds 15 years of values per company and takes a few minutes." />}
      {q.isPending && <Skeleton className="h-64 w-full" />}
      {q.isError && <p className="text-sm text-muted-foreground">Signal quality could not be loaded. Is the API running?</p>}
      {r && !h && r.pending.length === 0 && <p className="text-sm text-muted-foreground">Nothing to test: no company has a value history.</p>}
      {r && h && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[.95rem] font-semibold">Forward return over {label(h.months)}</h2>
            <ToggleGroup type="single" value={String(h.months)} onValueChange={(v) => v && setMonths(Number(v))} aria-label="Horizon">
              {r.horizons.map((x) => <ToggleGroupItem key={x.months} value={String(x.months)}>{label(x.months)}</ToggleGroupItem>)}
            </ToggleGroup>
          </div>
          <Cards h={h} />
          <Plain><b>In plain terms:</b> each quarter we line stocks up from most to least undervalued by Mosa, wait {label(h.months)}, and check whether the cheap ones really did better. <b>Mean rank IC</b> is that match, from −1 to +1: 0 is no link, and about 0.05 is already decent for a stock signal. <b>t</b> says whether it could be luck (above 2: probably not; below 1: noise). The <b>non-overlapping</b> card repeats the test using only independent dates, so it is the cautious one. <b>Sector-neutral</b> removes the effect of one sector beating another. {verdict(h)}</Plain>
          <div className="grid grid-cols-1 gap-3.5 min-[1100px]:grid-cols-2">
            <IcChart h={h} />
            <QuantileChart h={h} />
          </div>
          <Plain><b>Left chart:</b> the match score at each quarter-end. Above zero means the cheap calls worked that quarter; a line that jumps between positive and negative means the link is unstable. <b>Right chart:</b> stocks sorted into groups from cheapest to dearest by Mosa, with each group's average return. If the model works the bars climb left to right; flat bars mean no information.</Plain>
          <IcBound r={r} months={h.months} />
          <Plain><b>What the table above is for:</b> we can only test companies that still exist today, so the result flatters the model. The table shows how the result would change if the missing companies had done badly.</Plain>
          <Plain><b>By sector:</b> the same match score inside each sector. Green means the model's cheap calls worked there, red means they backfired. Each sector has few stocks, so treat this as a hint about where to look, not a finding.</Plain>
          <SectorHeatmap r={r} />
          <Card>
            <h3 className="mb-1 text-[.95rem] font-semibold">Does each stock's price close its own gap? <span className="text-[.85em] font-normal text-muted-foreground">forward {label(h.months)} return regressed on the stock's own gap</span></h3>
            <Plain><b>Per stock:</b> when a stock looked cheap against Mosa's value, did its price move toward that value? A positive slope says it did; the half-life is roughly how many months it takes to close half the gap. Long half-lives mean gaps close slowly.</Plain>
            <StockTable r={r} months={h.months} />
            <p className="mt-1 text-[.76rem] text-muted-foreground">A positive slope means the price moved toward value. Half-life only when the slope is between 0 and 1. n/a: under 20 points. Points overlap, so treat single stocks as indicative.</p>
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
  )
}
