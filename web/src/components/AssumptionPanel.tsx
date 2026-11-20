import type { ReactNode } from 'react'
import type { Assumptions, CompanyReady, ValuationResult } from '../api/types'
import { bounds } from '../bounds'
import { fmtPct } from '../format'
import { useAssumptions, type ScenarioName } from '../store'
import { SliderField, type Unit } from './SliderField'

type NumKey = { [K in keyof Assumptions]: NonNullable<Assumptions[K]> extends number ? K : never }[keyof Assumptions]
interface Spec { key: NumKey; label: string; step: number; unit: Unit }
const P = (key: NumKey, label: string, step = 0.001): Spec => ({ key, label, step, unit: 'pct' })

const GROWTH: Spec[] = [
  { key: 'horizon_years', label: 'Forecast horizon (years)', step: 1, unit: 'int' },
  P('revenue_growth_y1', 'Revenue growth, year 1'),
  P('revenue_growth_end', 'Revenue growth, final year'),
]
const MARGINS: Spec[] = [
  P('ebit_margin_start', 'EBIT margin, start'),
  P('ebit_margin_target', 'EBIT margin, target'),
  { key: 'margin_converge_years', label: 'Years to reach target margin', step: 1, unit: 'int' },
  P('tax_rate', 'Tax rate'),
  P('da_pct_rev_start', 'D&A % revenue, start'),
  P('da_pct_rev_end', 'D&A % revenue, end'),
  P('capex_pct_rev_start', 'Capex % revenue, start'),
  P('capex_pct_rev_end', 'Capex % revenue, end'),
  P('nwc_pct_delta_rev', 'NWC % of revenue change'),
  P('sbc_pct_rev', 'SBC % revenue'),
]
const WACC: Spec[] = [
  P('risk_free', 'Risk-free rate'),
  { key: 'beta', label: 'Beta', step: 0.05, unit: 'num' },
  P('equity_risk_premium', 'Equity risk premium'),
  P('specific_premium', 'Company-specific premium'),
  P('cost_of_debt_pretax', 'Pre-tax cost of debt'),
  P('debt_weight', 'Debt weight'),
]

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <details open className="section"><summary>{title}</summary>{children}</details>
}

function Toggle<T extends string>({ name, value, options, onChange }: { name: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="toggle" role="radiogroup" aria-label={name}>
      {options.map(([v, l]) => (
        <label key={v} className={value === v ? 'on' : ''}>
          <input type="radio" name={name} checked={value === v} onChange={() => onChange(v)} />{l}
        </label>
      ))}
    </div>
  )
}

// starting point for the custom path: the same linear fade the engine uses
const fadePath = (a: Assumptions) => {
  const end = a.revenue_growth_end ?? a.terminal_growth, n = a.horizon_years
  return Array.from({ length: n }, (_, t) => a.revenue_growth_y1 + (end - a.revenue_growth_y1) * t / Math.max(n - 1, 1))
}

export function AssumptionPanel({ company, result, errors }: { company: CompanyReady; result?: ValuationResult; errors: Record<string, string> }) {
  const { assumptions: a, scenario, defaults, origin, set, applyScenario, resetField, reset } = useAssumptions()
  if (!a || !defaults) return null
  const def = defaults[origin]
  const prov = company.default_provenance

  const field = (s: Spec) => {
    const [min, max] = bounds(s.key, company.limits, a, company.min_wacc_spread)
    const isEnd = s.key === 'revenue_growth_end'
    const value = isEnd ? (a.revenue_growth_end ?? a.terminal_growth) : (a[s.key] as number)
    return (
      <SliderField
        key={s.key} id={s.key} label={s.label} unit={s.unit} step={s.step} min={min} max={max}
        value={value} def={isEnd ? (def.revenue_growth_end ?? def.terminal_growth) : (def[s.key] as number)}
        provenance={prov[s.key]} error={errors[s.key]}
        onChange={(v) => set(s.key, v as never)} onReset={() => resetField(s.key)}
      />
    )
  }
  const waccOn = a.wacc_override != null
  const [wlo, whi] = company.limits.wacc_override ?? [0.03, 0.25]
  const scen: [ScenarioName, string][] = [['bear', 'Bear'], ['base', 'Base'], ['bull', 'Bull']]

  return (
    <aside className="panel" aria-label="Assumptions">
      <h2>Assumptions</h2>
      <div className="scenario-picker" role="group" aria-label="Scenario">
        {scen.map(([k, l]) => (
          <button key={k} type="button" aria-pressed={scenario === k} onClick={() => applyScenario(k as 'bear')}>{l}</button>
        ))}
        <button type="button" aria-pressed={scenario === 'custom'} disabled={scenario !== 'custom'}>Custom</button>
        <button type="button" className="link" onClick={reset}>Reset</button>
      </div>
      {errors._ && <div className="err" role="alert">{errors._}</div>}

      <Section title="Growth">{GROWTH.map(field)}
        <label className="check"><input type="checkbox" checked={!!a.growth_path} onChange={(e) => set('growth_path', e.target.checked ? fadePath(a) : null)} /> Custom growth per year</label>
        {a.growth_path && (
          <div className="growth-path" role="group" aria-label="Revenue growth by year (%)">
            {a.growth_path.map((g, i) => (
              <label key={i}>Y{i + 1}
                <input type="number" step={0.5} value={+(g * 100).toFixed(2)}
                  onChange={(e) => set('growth_path', a.growth_path!.map((x, j) => (j === i ? (+e.target.value || 0) / 100 : x)))} />
              </label>
            ))}
          </div>
        )}
      </Section>
      <Section title="Margins & reinvestment">
        {MARGINS.map(field)}
        <div className="row"><span id="sbc-l">SBC treatment</span>
          <Toggle name="sbc_treatment" value={a.sbc_treatment} options={[['expense', 'Expense'], ['addback', 'Add back']]} onChange={(v) => set('sbc_treatment', v)} />
        </div>
      </Section>
      <Section title="Discount rate">
        <div className="wacc-sum">WACC <strong>{fmtPct(waccOn ? a.wacc_override : result?.wacc, 2)}</strong> <span className="muted">{waccOn ? 'override' : 'computed'}</span></div>
        <label className="check"><input type="checkbox" checked={waccOn} onChange={(e) => set('wacc_override', e.target.checked ? +(result?.wacc ?? 0.09).toFixed(4) : null)} /> Override WACC</label>
        {waccOn
          ? <SliderField id="wacc_override" label="WACC" unit="pct" step={0.001} min={wlo} max={whi} value={a.wacc_override!} def={def.wacc_override} error={errors.wacc_override}
              onChange={(v) => set('wacc_override', v)} onReset={() => resetField('wacc_override')} />
          : WACC.map(field)}
      </Section>
      <Section title="Terminal value">
        <div className="row"><span>Method</span>
          <Toggle name="terminal_method" value={a.terminal_method} options={[['gordon', 'Gordon growth'], ['exit_multiple', 'Exit multiple']]} onChange={(v) => set('terminal_method', v)} />
        </div>
        {a.terminal_method === 'gordon' ? field(P('terminal_growth', 'Terminal growth', 0.0005)) : field({ key: 'exit_ebitda_multiple', label: 'Exit EV/EBITDA', step: 0.5, unit: 'x' })}
        <label className="check"><input type="checkbox" checked={a.mid_year} onChange={(e) => set('mid_year', e.target.checked)} /> Mid-year discounting</label>
      </Section>
    </aside>
  )
}
