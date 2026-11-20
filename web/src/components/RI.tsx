import { useMemo, type ReactNode } from 'react'
import type { CompanyRI, RIAssumptions, RIValuation } from '../api/types'
import { riBounds } from '../bounds'
import { fmtPct, fmtSignedPct, fmtUsd, upsideClass } from '../format'
import { historySeries, roeGapPt, sumPv } from '../ri'
import { useRI, type ScenarioName } from '../store'
import { useChartTheme, useEChart } from '../theme'
import type { Note } from '../dataQuality'
import { DataQualityBadge } from './Notes'
import { ScenarioStatus } from './ScenarioStatus'
import { SliderField, type Unit } from './SliderField'

type NumKey = { [K in keyof RIAssumptions]: RIAssumptions[K] extends number ? K : never }[keyof RIAssumptions]
interface Spec { key: NumKey; label: string; step: number; unit: Unit }
const P = (key: NumKey, label: string, step = 0.001): Spec => ({ key, label, step, unit: 'pct' })
const RETURNS: Spec[] = [P('roe_start', 'ROE, first forecast year'), P('roe_end', 'ROE, sustainable (end of fade)'), P('payout', 'Payout (dividends + buybacks) / NI', 0.005)]
const DISCOUNT: Spec[] = [P('cost_of_equity', 'Cost of equity (Ke)'), P('risk_free', 'Risk-free rate')]
const TERMINAL: Spec[] = [P('terminal_growth', 'Terminal growth', 0.0005), { key: 'persistence', label: 'Persistence of excess returns (ω)', step: 0.05, unit: 'num' }]

export const TV_WARN = 0.75

export function RIPanel({ company, errors }: { company: CompanyRI; errors: Record<string, string> }) {
  const { assumptions: a, scenario, defaults, origin, set, applyScenario, resetField, reset } = useRI()
  if (!a || !defaults) return null
  const def = defaults[origin], prov = company.default_provenance
  const field = (s: Spec) => {
    const [min, max] = riBounds(s.key, a)
    return (
      <SliderField key={s.key} id={s.key} label={s.label} unit={s.unit} step={s.step} min={min} max={max}
        value={a[s.key]} def={def[s.key]} provenance={prov[s.key]} error={errors[s.key]}
        onChange={(v) => set(s.key, v)} onReset={() => resetField(s.key)} />
    )
  }
  const scen: [ScenarioName, string][] = [['bear', 'Bear'], ['base', 'Base'], ['bull', 'Bull']]
  return (
    <aside className="panel" aria-label="Assumptions">
      <h2>Assumptions <span className="muted">residual income</span></h2>
      <div className="scenario-picker" role="group" aria-label="Scenario">
        {scen.map(([k, l]) => <button key={k} type="button" aria-pressed={scenario === k} onClick={() => applyScenario(k as 'bear')}>{l}</button>)}
        <button type="button" aria-pressed={scenario === 'custom'} disabled={scenario !== 'custom'}>Custom</button>
        <button type="button" className="link" onClick={reset}>Reset</button>
      </div>
      {errors._ && <div className="err" role="alert">{errors._}</div>}
      <details open className="section"><summary>Returns & payout</summary>
        <SliderField id="horizon_years" label="Forecast horizon (years)" unit="int" step={1} min={5} max={10} value={a.horizon_years} def={def.horizon_years}
          provenance={prov.horizon_years} onChange={(v) => set('horizon_years', v)} onReset={() => resetField('horizon_years')} />
        {RETURNS.map(field)}
      </details>
      <details open className="section"><summary>Cost of equity</summary>{DISCOUNT.map(field)}</details>
      <details open className="section"><summary>Terminal value & book basis</summary>
        {TERMINAL.map(field)}
        <label className="check" title={prov.use_tangible}>
          <input type="checkbox" checked={a.use_tangible} onChange={(e) => set('use_tangible', e.target.checked)} /> Tangible book (else total common equity)
        </label>
        {prov.use_tangible && <div className="muted">{prov.use_tangible}</div>}
      </details>
    </aside>
  )
}

export function RIHeader({ company, result, notes }: { company: CompanyRI; result?: RIValuation; notes: Note[] }) {
  const { scenario, origin, prev, undo, reset, applyScenario } = useRI()
  const sv = company.scenario_values
  const up = result && company.price ? result.value_per_share / company.price - 1 : null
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
        <div><span className="muted">RI value</span><strong className="big">{fmtUsd(result?.value_per_share)}</strong></div>
        <div><span className="muted">Upside</span><strong className={upsideClass(up)}>{fmtSignedPct(up)}</strong></div>
        <div><span className="muted">Margin of safety</span><strong className={upsideClass(result?.margin_of_safety)}>{fmtSignedPct(result?.margin_of_safety)}</strong></div>
        {result && result.tv_share > TV_WARN && <span className="badge warn">Terminal value is {fmtPct(result.tv_share, 0)} of the value</span>}
      </div>
    </header>
  )
}

export function RISummary({ r, price }: { r: RIValuation; price: number }) {
  const rows: [string, ReactNode, string?][] = [
    ['Opening book value / share', fmtUsd(r.bv0)],
    ['Σ PV of residual income', fmtUsd(sumPv(r.rows))],
    ['PV of terminal residual income', fmtUsd(r.tv_pv)],
    ['Value per share', fmtUsd(r.value_per_share), 'total'],
    ['Price', fmtUsd(price)],
    ['Margin of safety', <span className={upsideClass(r.margin_of_safety)}>{fmtSignedPct(r.margin_of_safety)}</span>, 'total'],
  ]
  return (
    <section className="card">
      <h3>Valuation <span className="muted">USD per share</span></h3>
      <table className="bridge"><tbody>{rows.map(([l, v, c]) => <tr key={l} className={c}><th scope="row">{l}</th><td>{v}</td></tr>)}</tbody></table>
      <div className={`tvbar ${r.tv_share > TV_WARN ? 'warn' : ''}`}>
        <div className="muted">Terminal value is {fmtPct(r.tv_share, 0)} of value per share {r.tv_share > TV_WARN && <span className="badge warn">high</span>}</div>
        <div className="bar" role="img" aria-label={`Terminal value ${fmtPct(r.tv_share, 0)} of value per share`}><i style={{ width: `${Math.min(100, Math.max(0, r.tv_share) * 100)}%` }} /></div>
      </div>
    </section>
  )
}

export function RIForecastTable({ r }: { r: RIValuation }) {
  return (
    <section className="card">
      <h3>Residual income forecast <span className="muted">USD per share; RI = (ROE − Ke) × opening book</span></h3>
      <div className="scroll">
        <table className="forecast">
          <thead><tr><th scope="col">Year</th><th scope="col">ROE</th><th scope="col">Opening BV</th><th scope="col">RI</th><th scope="col">PV</th></tr></thead>
          <tbody>
            {r.rows.map((x) => (
              <tr key={x.year}>
                <th scope="row">Y{x.year}</th><td>{fmtPct(x.roe)}</td><td>{fmtUsd(x.bv_open)}</td>
                <td>{fmtUsd(x.ri)}</td><td>{fmtUsd(x.pv)}</td>
              </tr>
            ))}
            <tr className="term"><th scope="row">Terminal</th><td /><td /><td /><td>{fmtUsd(r.tv_pv)}</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  )
}

export function RIReverseCard({ r, a, price }: { r: RIValuation; a: RIAssumptions; price: number }) {
  const imp = (r.reverse?.roe_end?.solved ? r.reverse.roe_end.implied : null)
  const gap = roeGapPt(imp, a.roe_end)
  return (
    <section className="card">
      <h3>Reverse RI <span className="muted">what the {fmtUsd(price)} price implies</span></h3>
      <table className="reverse"><thead><tr><th scope="col">Variable</th><th scope="col">Market-implied</th><th scope="col">Yours</th><th scope="col">Δ</th></tr></thead>
        <tbody><tr>
          <th scope="row">Sustainable ROE</th>
          {imp != null && gap != null
            ? <><td>{fmtPct(imp, 2)}</td><td>{fmtPct(a.roe_end, 2)}</td><td className="delta">{gap > 0 ? '▲' : '▼'} {Math.abs(gap).toFixed(2)} pt</td></>
            : <><td className="muted">No solution</td><td>{fmtPct(a.roe_end, 2)}</td><td /></>}
        </tr></tbody>
      </table>
    </section>
  )
}

export function RIHistoryChart({ company }: { company: CompanyRI }) {
  const t = useChartTheme()
  const s = useMemo(() => historySeries(company.history), [company.history])
  const option = useMemo(() => {
    const line = (name: string, data: (number | null)[], color: string, y: 0 | 1) => ({
      name, type: 'line', yAxisIndex: y, data, connectNulls: false, symbolSize: 6, itemStyle: { color },
      lineStyle: { color, width: 2, type: y ? 'dashed' : 'solid' },
    })
    const axis = (fmt: (v: number) => string, split: boolean) => ({ type: 'value', scale: true, axisLabel: { color: t.muted, formatter: fmt }, splitLine: { show: split, lineStyle: { color: t.border, opacity: 0.5 } } })
    return {
      animation: false,
      grid: { left: 48, right: 48, top: 30, bottom: 24 },
      legend: { top: 0, textStyle: { color: t.muted } },
      tooltip: { trigger: 'axis', valueFormatter: (v: number | null) => (v == null ? '–' : Math.abs(v) < 2 ? fmtPct(v) : fmtUsd(v)) },
      xAxis: { type: 'category', data: s.labels, axisLine: { lineStyle: { color: t.border } }, axisLabel: { color: t.muted } },
      yAxis: [axis((v) => `$${v}`, true), axis((v) => `${Math.round(v * 100)}%`, false)],
      series: [
        line('Book value / sh', s.bv, t['chart-line'], 0), line('Tangible BV / sh', s.tbv, t.accent, 0),
        line('ROE', s.roe, t.accent, 1), line('ROTCE', s.rotce, t.warn, 1), line('Payout', s.payout, t.muted, 1),
      ],
    }
  }, [t, s])
  const ref = useEChart(option)
  return (
    <section className="card">
      <h3>Book value, ROE and payout <span className="muted">fiscal years; solid = $/share (left), dashed = % (right)</span></h3>
      <div ref={ref} className="chart" role="img" aria-label={`Book value per share, ROE, ROTCE and payout history for ${company.ticker}`} />
    </section>
  )
}
