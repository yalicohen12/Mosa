import type { BaseRate } from '../api/types'
import { percentileRank, rankPhrase } from '../baserates'
import { fmtPct } from '../format'
import { cn } from '@/lib/utils'

const years = (r: BaseRate) => (r.first_year != null && r.last_year != null ? (r.first_year === r.last_year ? `${r.first_year}` : `${r.first_year}–${r.last_year}`) : '')

/**
 * Outside view under an assumption slider: where `value` sits among real company-years of similar companies.
 * The sentence carries the meaning (screen readers and colour-blind users get everything from it); the bar is decoration.
 */
export function BaseRateStrip({ rate, value, what }: { rate: BaseRate | undefined; value: number; what: string }) {
  if (!rate) return null
  const span = years(rate)
  const group = `${rate.group.label}${span ? `, ${span}` : ''}`
  if (!rate.quantiles || !rate.percentiles) {
    return (
      <p className="mt-0.5 text-[.75rem] text-muted-foreground" data-testid="base-rate">
        Base rate for {what}: insufficient sample ({rate.n} company-years, needs {rate.min_n}).
      </p>
    )
  }
  const q = rate.quantiles, p = rate.percentiles
  const pct = percentileRank(value, q)
  // scale: p1..p99, so the 5-95 band and the marker always fit; a value beyond p1/p99 sits at the edge
  const lo = q[0], hi = q[q.length - 1], w = hi - lo || 1
  const at = (x: number) => `${Math.min(100, Math.max(0, ((x - lo) / w) * 100))}%`
  const extreme = pct < 5 || pct > 95
  return (
    <div className="mt-1" data-testid="base-rate">
      <div className="relative h-2" aria-hidden="true">
        <div className="absolute inset-y-[3px] rounded-full bg-muted" style={{ left: at(p.p5), right: `calc(100% - ${at(p.p95)})` }} />
        <div className="absolute inset-y-[2px] rounded-full bg-muted-foreground/35" style={{ left: at(p.p25), right: `calc(100% - ${at(p.p75)})` }} />
        <div className="absolute inset-y-0 w-px bg-muted-foreground" style={{ left: at(p.p50) }} />
        <div className={cn('absolute top-0 size-2 -translate-x-1/2 rotate-45 border', extreme ? 'border-warn bg-warn' : 'border-primary bg-primary')} style={{ left: at(value) }} />
      </div>
      <p className="mt-0.5 text-[.75rem] leading-snug text-muted-foreground">
        <span className={cn(extreme && 'font-medium text-warn')}>{fmtPct(value)} is {rankPhrase(pct)}</span>{' '}
        {rate.n.toLocaleString('en-US')} company-years ({group}{rate.group.widened ? '; no closer peer group had enough data' : ''}).
        {' '}Median {fmtPct(p.p50)}, middle half {fmtPct(p.p25)} to {fmtPct(p.p75)}.
      </p>
    </div>
  )
}
