import type { PortfolioBacktest } from '../../api/types'
import { INDEX_NAMES, ruleName } from '../../charts/portfolioOptions'
import type { PortfolioParams } from '../../api/client'
import { fmtSignedPct } from '../../format'
import { usePlacebo } from '../../hooks'

type H = PortfolioBacktest['horizons'][number]
type Stats = H['portfolio']
const sign = (v: number) => (v >= 0 ? 'text-undervalued' : 'text-overvalued')

const SWATCH: Record<string, string> = { rule: 'bg-primary', hold: 'bg-muted-foreground', SPY: 'bg-undervalued', RSP: 'bg-warn', QQQ: 'bg-overvalued' }

function Tile({ name, s, lead, note, swatch }: { name: string; s: Stats; lead?: boolean; note?: string; swatch: string }) {
  return (
    <div className={`rounded-[10px] border px-3 py-2.5 ${lead ? 'border-primary bg-primary/5' : ''}`}>
      <div className="flex items-center gap-1.5 text-[.78rem] text-muted-foreground"><span className={`h-1 w-4 rounded-full ${SWATCH[swatch]}`} aria-hidden />{name}</div>
      <div className={`text-xl font-semibold tabular-nums ${sign(s.total_return)}`}>{fmtSignedPct(s.total_return, 0)}</div>
      <div className="mt-0.5 text-[.78rem] tabular-nums text-muted-foreground">{fmtSignedPct(s.annualised, 1)} a year · worst drop {fmtSignedPct(s.max_drawdown, 0)}</div>
      {note && <div className="text-[.72rem] text-muted-foreground">{note}</div>}
    </div>
  )
}

/** The rule against a shuffled-signal control and a dip-buying control. */
function PlaceboLine({ p, years, rule }: { p: PortfolioParams; years: number; rule: number }) {
  const q = usePlacebo(p, years), x = q.data
  if (!x || x.years !== years) return null
  return (
    <p className="text-[.82rem] text-muted-foreground" data-testid="placebo">
      Controls over the same window, same companies, same rule. Shuffled signal: each company gets another company's value-to-price ratio applied to its own price, so the signal still moves with the company's own price but says nothing about its value. Over {x.runs} shuffles it returned a median of <b className="text-foreground">{fmtSignedPct(x.placebo_median, 0)}</b> (middle 80%: {fmtSignedPct(x.placebo_p10, 0)} to {fmtSignedPct(x.placebo_p90, 0)}); the rule ({fmtSignedPct(rule, 0)}) beat {x.beats} of them (p = {x.p_value.toFixed(3)}, the share of shuffles that did as well). Dip-buying: using each stock's own price from three months earlier as its value returned <b className="text-foreground">{fmtSignedPct(x.dip_return, 0)}</b>. Beating both suggests the value adds something beyond buying dips; it is in-sample on today's survivors and does not prove an edge.
    </p>
  )
}

/** Always shown: the result is in-sample on today's survivors, so it is a look at how the model behaves, not evidence of an edge. */
function Caution() {
  return (
    <p className="rounded-md border border-dashed px-3 py-2 text-[.82rem] text-muted-foreground" data-testid="caution">
      <b className="text-foreground">Read with care.</b> The companies are today's survivors that Mosa can value reliably, and they beat an equal-weight index before any trading. Most of the return can come from a few open positions that kept rising, and sells are often triggered by Mosa's value being cut, not by the price rising. Treat this as a look at how the model behaves, not proof of an edge.
    </p>
  )
}

export function Summary({ h, invert, p }: { h: H; invert: boolean; p: PortfolioParams }) {
  const idx = Object.entries(h.indices)
  const beats = (s: Stats) => h.portfolio.total_return - s.total_return
  const lines = [['the same companies held', h.benchmark], ...idx.map(([k, v]) => [INDEX_NAMES[k] ?? k, v] as const)] as const
  const short = (Date.parse(h.portfolio.equity.at(-1)![0]) - Date.parse(h.start)) / 3.156e10 < h.years - 0.3
  return (
    <div className="flex flex-col gap-2.5">
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-5">
        <Tile swatch="rule" name={ruleName(invert)} s={h.portfolio} lead note={`${h.portfolio.trades.length} trades · in stocks ${Math.round(h.portfolio.pct_invested * 100)}% of days`} />
        <Tile swatch="hold" name="Same companies, held" s={h.benchmark} />
        {idx.map(([k, v]) => <Tile key={k} swatch={k} name={INDEX_NAMES[k] ?? k} s={v} />)}
      </div>
      <p className="text-sm">
        Over {h.years} years the rule {lines.map(([n, s], i) => <span key={n}>{i ? (i === lines.length - 1 ? ' and ' : ', ') : ''}{beats(s) >= 0 ? 'beat' : 'trailed'} {n} by <b className={sign(beats(s))}>{Math.abs(beats(s) * 100).toFixed(0)} points</b></span>)}.
        {short && <span className="text-muted-foreground"> Only {((Date.parse(h.portfolio.equity.at(-1)![0]) - Date.parse(h.start)) / 3.156e10).toFixed(1)} years of data exist for these companies.</span>}
      </p>
      <Caution />
      <PlaceboLine p={p} years={h.years} rule={h.portfolio.total_return} />
    </div>
  )
}
