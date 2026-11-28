import type { IcBacktest, PortfolioBacktest } from '../api/types'
import { fmtPct } from '../format'
import { Card } from '@/components/ui/card'

const num = (v: number | null | undefined, dp = 2) => (v == null ? 'n/a' : `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(dp)}`)
const th = 'px-2 py-1 text-right font-normal'

/** Survivorship sensitivity for the IC: names with no current ticker cannot be priced, so mix them in at return R. */
export function IcBound({ r, months }: { r: IcBacktest; months: number }) {
  const rows = r.bound.filter((b) => b.months === months)
  if (rows.length === 0) return null
  const cell = (c: IcBacktest['bound'][number]['uniform']) => (
    <td className={`px-2 py-1 text-right ${c.holds ? '' : 'text-overvalued'}`} title={c.holds ? 'sign and |t| ≥ 2 survive' : 'sign or significance lost'}>
      {num(c.mean_ic, 3)} <span className="text-[.7rem] text-muted-foreground">t {num(c.t_nw, 1)} · Q5−Q1 {fmtPct(c.spread, 1)}</span>
    </td>
  )
  return (
    <Card>
      <h3 className="mb-1 text-[.95rem] font-semibold">If the missing {fmtPct(rows[0].f, 0)} of names returned R <span className="text-[.85em] font-normal text-muted-foreground">survivorship sensitivity, {months} months</span></h3>
      <div className="overflow-auto">
        <table className="w-full text-[.82rem] tabular-nums" data-testid="ic-bound">
          <thead><tr className="text-muted-foreground"><th scope="col" className="px-2 py-1 text-left font-normal">Missing names return</th><th scope="col" className={th}>Ranked evenly</th><th scope="col" className={th}>Pessimistic: looked cheapest</th><th scope="col" className={th}>Optimistic: looked dearest</th></tr></thead>
          <tbody>
            {rows.map((b) => (
              <tr key={b.scenario} className="border-t">
                <th scope="row" className="whitespace-nowrap px-2 py-1 text-left font-normal">{b.scenario}</th>
                {cell(b.uniform)}{cell(b.pessimistic)}{cell(b.optimistic)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-[.76rem] text-muted-foreground">Mean rank IC with the missing names added to every date ({r.missing_note}). Red: sign or |t| ≥ 2 lost. A bound, not a model: every missing name gets the same return, and where they would have ranked is unknown.</p>
    </Card>
  )
}

/** Survivorship sensitivity for the portfolio: (1-f) of the result plus f of R. */
export function PortfolioBound({ r, years }: { r: PortfolioBacktest; years: number }) {
  const rows = r.bound.filter((b) => b.years === years)
  if (rows.length === 0) return null
  return (
    <Card>
      <h3 className="mb-1 text-[.95rem] font-semibold">If the missing {fmtPct(rows[0].f, 0)} of names returned R <span className="text-[.85em] font-normal text-muted-foreground">survivorship sensitivity, {years} years</span></h3>
      <div className="overflow-auto">
        <table className="w-full text-[.82rem] tabular-nums" data-testid="pf-bound">
          <thead><tr className="text-muted-foreground"><th scope="col" className="px-2 py-1 text-left font-normal">Missing names return</th><th scope="col" className={th}>Hold-all benchmark</th><th scope="col" className={th}>Rule</th><th scope="col" className={th}>Excess</th><th scope="col" className={th}>Excess if rule overweights them 2x</th></tr></thead>
          <tbody>
            {rows.map((b) => (
              <tr key={b.scenario} className="border-t">
                <th scope="row" className="whitespace-nowrap px-2 py-1 text-left font-normal">{b.scenario} <span className="text-[.7rem] text-muted-foreground">{fmtPct(b.ret, 0)}</span></th>
                <td className="px-2 py-1 text-right">{fmtPct(b.bench, 1)}</td><td className="px-2 py-1 text-right">{fmtPct(b.rule, 1)}</td>
                <td className="px-2 py-1 text-right">{fmtPct(b.excess, 1)}</td><td className="px-2 py-1 text-right">{fmtPct(b.excess_tilt, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-[.76rem] text-muted-foreground">Total return over the window. Missing: {r.missing_note}. Crude: a buy-and-hold blend of (1−f) of the result and f of R, the same R for every missing name; the real benchmark rebalances daily.</p>
    </Card>
  )
}
