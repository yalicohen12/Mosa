import type { Assumptions, CompanyReady, ValuationResult } from '../api/types'
import { bounds, clamp, GROWTH_PATH_LIMITS } from '../bounds'
import { fmtPct } from '../format'
import { useAssumptions } from '../store'
import { PctCell, SliderField, type Unit } from './SliderField'
import { Card } from '@/components/ui/card'
import { PanelTitle, Segmented, Section, Sub, ToggleField } from './Bits'
import { ScenarioPicker } from './ScenarioStatus'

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
    // with a custom per-year path the engine ignores the year-1 and final-year sliders (app/engine/dcf.py)
    const byPath = !!a.growth_path && (isEnd || s.key === 'revenue_growth_y1')
    const value = isEnd ? (a.revenue_growth_end ?? a.terminal_growth) : (a[s.key] as number)
    return (
      <SliderField
        key={s.key} id={s.key} label={s.label} unit={s.unit} step={s.step} min={min} max={max}
        value={value} def={isEnd ? (def.revenue_growth_end ?? def.terminal_growth) : (def[s.key] as number)}
        provenance={prov[s.key]} error={errors[s.key]} disabled={byPath}
        onChange={(v) => set(s.key, v as never)} onReset={() => resetField(s.key)}
      />
    )
  }
  const waccOn = a.wacc_override != null
  const [wlo, whi] = company.limits.wacc_override ?? [0.03, 0.25]
  const gp = company.limits.growth_path ?? GROWTH_PATH_LIMITS // per-element bounds the server enforces (#96)

  return (
    <Card as="aside" aria-label="Assumptions" className="sticky top-[calc(var(--verdict-bar-h,0px)+8px)] max-h-[calc(100vh-16px-var(--verdict-bar-h,0px))] overflow-y-auto p-3.5 max-[1099px]:static max-[1099px]:max-h-none">
      <PanelTitle>Assumptions</PanelTitle>
      <ScenarioPicker scenario={scenario} onPick={applyScenario} onReset={reset} />
      {errors._ && <div className="text-[.8rem] text-destructive" role="alert">{errors._}</div>}

      <Section title="Growth">{GROWTH.map(field)}
        <ToggleField id="growth-path" checked={!!a.growth_path} onChange={(on) => set('growth_path', on ? fadePath(a) : null)}>Custom growth per year</ToggleField>
        {a.growth_path && <p className="text-[.78rem] text-muted-foreground">Year-1 and final-year growth are set by the per-year path below.</p>}
        {a.growth_path && (
          <div className="grid grid-cols-5 gap-x-1.5 gap-y-1 text-[.8rem]" role="group" aria-label="Revenue growth by year (%)">
            {a.growth_path.map((g, i) => (
              <PctCell key={i} label={`Y${i + 1}`} value={g} min={gp[0]} max={gp[1]} onChange={(v) => set('growth_path', a.growth_path!.map((x, j) => (j === i ? v : x)))} />
            ))}
          </div>
        )}
      </Section>
      <Section title="Margins & reinvestment">
        {MARGINS.map(field)}
        <div className="flex items-center justify-between py-1.5 text-[.88rem]"><span>SBC treatment</span>
          <Segmented label="SBC treatment" value={a.sbc_treatment} options={[['expense', 'Expense'], ['addback', 'Add back']]} onChange={(v) => set('sbc_treatment', v)} />
        </div>
      </Section>
      <Section title="Discount rate">
        <div className="py-1 text-[.9rem]">WACC <strong>{fmtPct(waccOn ? a.wacc_override : result?.wacc, 2)}</strong> <Sub>{waccOn ? 'override' : 'computed'}</Sub></div>
        <ToggleField id="wacc-override" kind="switch" checked={waccOn} onChange={(on) => set('wacc_override', on ? +clamp(result?.wacc ?? 0.09, [wlo, whi]).toFixed(4) : null)}>Override WACC</ToggleField>
        {waccOn
          ? <SliderField id="wacc_override" label="WACC" unit="pct" step={0.001} min={wlo} max={whi} value={a.wacc_override!} def={def.wacc_override} error={errors.wacc_override}
              onChange={(v) => set('wacc_override', v)} onReset={() => resetField('wacc_override')} />
          : WACC.map(field)}
      </Section>
      <Section title="Terminal value">
        <div className="flex items-center justify-between py-1.5 text-[.88rem]"><span>Method</span>
          <Segmented label="Terminal value method" value={a.terminal_method} options={[['gordon', 'Gordon growth'], ['exit_multiple', 'Exit multiple']]} onChange={(v) => set('terminal_method', v)} />
        </div>
        {a.terminal_method === 'gordon' ? field(P('terminal_growth', 'Terminal growth', 0.0005)) : field({ key: 'exit_ebitda_multiple', label: 'Exit EV/EBITDA', step: 0.5, unit: 'x' })}
        <ToggleField id="mid-year" kind="switch" checked={a.mid_year} onChange={(v) => set('mid_year', v)}>Mid-year discounting</ToggleField>
      </Section>
    </Card>
  )
}
