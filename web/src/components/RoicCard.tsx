import { Card } from '@/components/ui/card'
import { Alert } from '@/components/ui/alert'
import type { Assumptions } from '../api/types'
import { forecastCagr } from '../baserates'
import { fmtPct, fmtX } from '../format'
import { useRoic } from '../hooks'
import { growthCheck } from '../roic'
import { Sub } from './Bits'

const Node = ({ label, value, sub }: { label: string; value: string; sub?: string }) => (
  <div className="rounded-md border border-border bg-background px-3 py-2">
    <div className="text-[.78rem] text-muted-foreground">{label}</div>
    <div className="text-lg font-semibold tabular-nums">{value}</div>
    {sub && <div className="text-[.75rem] text-muted-foreground">{sub}</div>}
  </div>
)
const Op = ({ children }: { children: string }) => <span aria-hidden="true" className="self-center text-lg text-muted-foreground">{children}</span>

/** ROIC tree (NOPAT margin x capital turnover), reinvestment, and growth the business can fund vs your forecast (#118). */
export function RoicCard({ ticker, assumptions }: { ticker: string; assumptions: Assumptions | null }) {
  const q = useRoic(ticker)
  const t = q.data
  if (q.isError || (!q.isPending && !t)) return null
  if (!t) return <Card className="p-4"><h3 className="text-[.95rem] font-semibold">Return on invested capital</h3><p className="mt-2 text-sm text-muted-foreground">Loading…</p></Card>
  const check = growthCheck(t, assumptions ? forecastCagr(assumptions) : null)
  const years = t.years.slice(-5)
  return (
    <Card className="p-4">
      <h3 className="text-[.95rem] font-semibold">Return on invested capital <Sub>{t.latest_year ? `FY${t.latest_year}, from the 10-K` : ''}</Sub></h3>
      <div className="mt-3 flex flex-wrap items-stretch gap-2" role="group" aria-label="ROIC tree: ROIC equals NOPAT margin times capital turnover">
        <Node label="ROIC" value={fmtPct(t.roic, 1)} sub="NOPAT ÷ invested capital" />
        <Op>=</Op>
        <Node label="NOPAT margin" value={fmtPct(t.nopat_margin, 1)} sub={`EBIT margin ${fmtPct(t.ebit_margin, 1)} × (1 − tax ${fmtPct(t.tax_rate, 0)})`} />
        <Op>×</Op>
        <Node label="Capital turnover" value={fmtX(t.capital_turnover)} sub="revenue ÷ invested capital" />
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-1 text-[.88rem] sm:grid-cols-3">
        <div><dt className="text-muted-foreground">Reinvestment rate, 3 years</dt><dd className="tabular-nums">{fmtPct(t.reinvestment_rate_3y, 0)}</dd></div>
        <div><dt className="text-muted-foreground">Return on new capital{t.roiic_years ? `, ${t.roiic_years} years` : ''}</dt><dd className="tabular-nums">{fmtPct(t.roiic, 0)}</dd></div>
        <div><dt className="text-muted-foreground">Sustainable growth</dt><dd className="tabular-nums">{fmtPct(t.sustainable_growth, 1)}</dd></div>
      </dl>
      {check && (check.warn
        ? <Alert variant="warn" role="status" className="mt-3 text-[.88rem]"><strong>Growth above what reinvestment funds.</strong> {check.sentence}</Alert>
        : <p className="mt-3 text-[.88rem]">{check.sentence}</p>)}
      {t.notes.map((n) => <p key={n} className="mt-2 text-[.82rem] text-muted-foreground">{n}</p>)}
      {years.length > 0 && (
        <table className="mt-3 w-full text-right text-[.82rem] tabular-nums">
          <caption className="sr-only">ROIC by fiscal year</caption>
          <thead><tr className="text-muted-foreground"><th scope="col" className="text-left font-normal">Fiscal year</th>{years.map((y) => <th key={y.fiscal_year} scope="col" className="font-normal">FY{y.fiscal_year}</th>)}</tr></thead>
          <tbody>
            <tr><th scope="row" className="text-left font-normal">ROIC</th>{years.map((y) => <td key={y.fiscal_year}>{fmtPct(y.roic, 1)}</td>)}</tr>
            <tr><th scope="row" className="text-left font-normal">NOPAT margin</th>{years.map((y) => <td key={y.fiscal_year}>{fmtPct(y.nopat_margin, 1)}</td>)}</tr>
            <tr><th scope="row" className="text-left font-normal">Capital turnover</th>{years.map((y) => <td key={y.fiscal_year}>{fmtX(y.capital_turnover)}</td>)}</tr>
            <tr><th scope="row" className="text-left font-normal">Reinvestment rate</th>{years.map((y) => <td key={y.fiscal_year}>{fmtPct(y.reinvestment_rate, 0)}</td>)}</tr>
          </tbody>
        </table>
      )}
      <p className="mt-2 text-[.75rem] text-muted-foreground">
        Invested capital = total assets − cash and investments − equity stakes − non-debt current liabilities − lease liabilities.
        Sustainable growth = 3-year reinvestment rate × latest ROIC. See the methodology page.
      </p>
    </Card>
  )
}
