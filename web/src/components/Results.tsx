import type { ReactNode } from 'react'
import type { CompanyReady, ForecastRow, ReverseKey, ValuationResult } from '../api/types'
import { fmtM, fmtPct, fmtSignedPct, fmtUsd, fmtX, upsideClass } from '../format'
import type { Note } from '../dataQuality'
import { useAssumptions } from '../store'
import { DataQualityBadge } from './Notes'
import { ScenarioStatus } from './ScenarioStatus'

export const TV_WARN = 0.75
const num = (n: number | null | undefined, f: (x: number) => string = fmtM): ReactNode =>
  n == null ? '–' : f(n)

export function CompanyHeader({ company, result, notes }: { company: CompanyReady; result?: ValuationResult; notes: Note[] }) {
  const { scenario, origin, prev, undo, reset, applyScenario } = useAssumptions()
  const sv = company.scenario_values
  const tv = result?.terminal.tv_share_of_ev
  return (
    <header className="company-head">
      <div>
        <h1>{company.ticker} <span className="name">{company.name}</span></h1>
        <div className="muted">{company.sector} · {company.industry} · as of {company.as_of} <DataQualityBadge notes={notes} reliability={company.reliability} /></div>
      </div>
      <div className="price"><span className="muted">Price</span><strong>{fmtUsd(company.price)}</strong></div>
      <div className="chips" aria-label="Scenario values">
        {(['bear', 'base', 'bull'] as const).map((k) => (
          <button key={k} type="button" className="chip" aria-pressed={scenario === k} onClick={() => applyScenario(k)}>
            {k[0].toUpperCase() + k.slice(1)} <strong>{fmtUsd(sv[k], 0)}</strong>
          </button>
        ))}
        <span className="stat" title="Bear, base and bull values weighted by scenario probability">Scenario-weighted <strong>{fmtUsd(sv.blended, 0)}</strong></span>
      </div>
      <ScenarioStatus scenario={scenario} origin={origin} canUndo={!!prev} onUndo={undo} onResetScenario={reset} />
      <div className="tile" aria-live="polite">
        <div><span className="muted">DCF value</span><strong className="big">{fmtUsd(result?.value_per_share)}</strong></div>
        <div><span className="muted">Upside</span><strong className={upsideClass(result?.upside)}>{fmtSignedPct(result?.upside)}</strong></div>
        <div><span className="muted">Margin of safety</span><strong className={upsideClass(result?.margin_of_safety)}>{fmtSignedPct(result?.margin_of_safety)}</strong></div>
        {tv != null && tv > TV_WARN && <span className="badge warn">Terminal value is {fmtPct(tv, 0)} of EV</span>}
      </div>
    </header>
  )
}

export function ValuationSummary({ r }: { r: ValuationResult }) {
  const b = r.bridge, t = r.terminal
  const share = t.tv_share_of_ev ?? 0
  const rows: [string, ReactNode, string?][] = [
    ['Σ PV of FCFF', fmtM(r.sum_pv_fcff)],
    ['PV of terminal value', fmtM(t.pv_tv)],
    ['Enterprise value', fmtM(r.enterprise_value), 'total'],
    ['− Debt', fmtM(b.debt)],
    ['− Leases', fmtM(b.leases)],
    ['− Minorities', fmtM(b.minorities)],
    ['− Preferred', fmtM(b.preferred)],
    ['+ Cash & investments', fmtM(b.cash_and_investments)],
    ['Equity value', fmtM(r.equity_value), 'total'],
    ['÷ Diluted shares (M)', fmtM(r.diluted_shares)],
    ['Value per share', fmtUsd(r.value_per_share), 'total'],
  ]
  return (
    <section className="card">
      <h3>Valuation bridge <span className="muted">USD millions</span></h3>
      <table className="bridge"><tbody>
        {rows.map(([l, v, c]) => <tr key={l} className={c}><th scope="row">{l}</th><td>{v}</td></tr>)}
      </tbody></table>
      <div className={`tvbar ${share > TV_WARN ? 'warn' : ''}`}>
        <div className="muted">Terminal value is {fmtPct(share, 0)} of EV {share > TV_WARN && <span className="badge warn">high</span>}</div>
        <div className="bar" role="img" aria-label={`Terminal value ${fmtPct(share, 0)} of enterprise value`}><i style={{ width: `${Math.min(100, share * 100)}%` }} /></div>
      </div>
      <div className="implied muted">
        Implied exit multiple ≈ {fmtX(t.implied_exit_multiple)} · implied perpetual growth ≈ {fmtPct(t.implied_growth, 2)}
      </div>
    </section>
  )
}

type RowDef = { label: string; get: (r: ForecastRow) => ReactNode; hist?: (h: CompanyReady['history'][number]) => ReactNode }
export function ForecastTable({ r, company }: { r: ValuationResult; company: CompanyReady }) {
  const hist = company.history.filter((h) => h.label !== 'TTM').slice(-3)
  const rows: RowDef[] = [
    { label: 'Revenue', get: (x) => num(x.revenue), hist: (h) => num(h.revenue) },
    { label: 'Growth', get: (x) => num(x.growth, (v) => fmtPct(v)) },
    { label: 'EBIT margin', get: (x) => num(x.ebit_margin, (v) => fmtPct(v)), hist: (h) => num(h.ebit_margin, (v) => fmtPct(v)) },
    { label: 'EBIT', get: (x) => num(x.ebit) },
    { label: 'Taxes', get: (x) => num(x.taxes) },
    { label: 'NOPAT', get: (x) => num(x.nopat) },
    { label: 'D&A', get: (x) => num(x.da) },
    { label: 'Capex', get: (x) => num(-x.capex) },
    { label: 'Δ NWC', get: (x) => num(-x.delta_nwc) },
    ...(r.forecast.some((x) => x.sbc_addback) ? [{ label: 'SBC add-back', get: (x: ForecastRow) => num(x.sbc_addback) }] : []),
    { label: 'FCFF', get: (x) => num(x.fcff), hist: (h) => num(h.fcf) },
    { label: 'Discount factor', get: (x) => (x.discount_factor == null ? '–' : x.discount_factor.toFixed(4)) },
    { label: 'PV of FCFF', get: (x) => num(x.pv_fcff) },
  ]
  const T = r.forecast_terminal
  return (
    <section className="card">
      <h3>Forecast <span className="muted">USD millions</span></h3>
      <div className="scroll">
        <table className="forecast">
          <thead><tr>
            <th scope="col" />
            {hist.map((h) => <th key={h.label} scope="col" className="hist">{h.label}</th>)}
            {r.forecast.map((x) => <th key={x.year_index} scope="col">FY{x.fiscal_year}</th>)}
            {T && <th scope="col" className="term">Terminal</th>}
          </tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <th scope="row">{row.label}</th>
                {hist.map((h) => <td key={h.label} className="hist">{row.hist ? row.hist(h) : ''}</td>)}
                {r.forecast.map((x) => <td key={x.year_index}>{row.get(x)}</td>)}
                {T && <td className="term">{row.get(T)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

const REV: [ReverseKey, string][] = [
  ['revenue_growth_y1', 'Revenue growth, year 1'], ['ebit_margin_target', 'Target EBIT margin'], ['wacc', 'WACC'], ['terminal_growth', 'Terminal growth'],
]
export function ReverseDcfCard({ r }: { r: ValuationResult }) {
  return (
    <section className="card">
      <h3>Reverse DCF <span className="muted">what the {fmtUsd(r.price)} price implies, one variable at a time</span></h3>
      <table className="reverse"><thead><tr><th scope="col">Variable</th><th scope="col">Market-implied</th><th scope="col">Yours</th><th scope="col">Δ</th></tr></thead>
        <tbody>
          {REV.map(([k, l]) => {
            const s = r.reverse?.[k]
            if (!s) return null
            const d = s.implied == null ? null : s.implied - s.current
            return (
              <tr key={k}>
                <th scope="row">{l}</th>
                {s.solved && s.implied != null
                  ? <><td>{fmtPct(s.implied, 2)}</td><td>{fmtPct(s.current, 2)}</td><td className="delta">{d! > 0 ? '▲' : '▼'} {(Math.abs(d!) * 100).toFixed(2)} pt</td></>
                  : <><td className="muted">{s.reason ?? 'No solution'}</td><td>{fmtPct(s.current, 2)}</td><td /></>}
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}
