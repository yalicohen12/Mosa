import { memo, useCallback } from 'react'
import type { Assumptions, BaseRate, BaseRateMetric, CompanyReady, ValuationResult } from '../api/types'
import { forecastCagr, growthByYear } from '../baserates'
import { bounds, clamp, GROWTH_PATH_LIMITS } from '../bounds'
import { fmtPct } from '../format'
import { useBaseRates } from '../hooks'
import { useAssumptions } from '../store'
import { BaseRateStrip } from './BaseRateStrip'
import { PctCell, SliderField, type Unit } from './SliderField'
import { Card } from '@/components/ui/card'
import { PanelTitle, Segmented, Section, Sub, ToggleField } from './Bits'
import { METHOD } from '../methodAnchors'
import { waccBreakdown } from '../explain'
import type { TermId } from '../glossary'
import { HowLink } from './HowLink'
import { Term } from './Term'
import { ScenarioPicker } from './ScenarioStatus'

type NumKey = { [K in keyof Assumptions]-?: NonNullable<Assumptions[K]> extends number ? K : never }[keyof Assumptions]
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

// outside view under these sliders: which universe metric, and what it is called in the sentence
const BASE_RATE: Partial<Record<NumKey, [BaseRateMetric, string]>> = {
  revenue_growth_y1: ['rev_cagr_1y', 'one-year revenue growth'],
  ebit_margin_target: ['ebit_margin', 'EBIT margin'],
  capex_pct_rev_end: ['capex_pct_rev', 'capex as a share of revenue'],
}

// glossary entry behind each field label (shown with the provenance in the field's info popover)
const TERM: Partial<Record<NumKey, TermId>> = {
  revenue_growth_y1: 'revenue_growth', revenue_growth_end: 'revenue_growth', ebit_margin_start: 'ebit_margin', ebit_margin_target: 'ebit_margin',
  tax_rate: 'tax_rate', da_pct_rev_start: 'da', da_pct_rev_end: 'da', capex_pct_rev_start: 'capex', capex_pct_rev_end: 'capex',
  nwc_pct_delta_rev: 'nwc', sbc_pct_rev: 'sbc', risk_free: 'risk_free', beta: 'beta', equity_risk_premium: 'erp',
  specific_premium: 'cost_of_equity', cost_of_debt_pretax: 'cost_of_debt', debt_weight: 'debt_weight', terminal_growth: 'terminal_growth',
  exit_ebitda_multiple: 'exit_multiple',
}

interface RowProps {
  k: NumKey; label: string; step: number; unit: Unit
  value: number; def: number | undefined; min: number; max: number
  provenance?: string; error?: string; disabled: boolean
  rate?: BaseRate; brValue: number; what?: string
  onSet: (k: NumKey, v: number) => void; onReset: (k: NumKey) => void
}

/** One assumption row. Memoised on primitive props with stable store actions, so a slider drag re-renders only the row
 *  that moved (plus rows whose bounds depend on it), not all ~25 sliders (#77). */
const FieldRow = memo(function FieldRow({ k, label, step, unit, value, def, min, max, provenance, error, disabled, rate, brValue, what, onSet, onReset }: RowProps) {
  return (
    <SliderField
      id={k} label={label} unit={unit} step={step} min={min} max={max} value={value} def={def}
      provenance={provenance} term={TERM[k]} error={error} disabled={disabled}
      onChange={(v) => onSet(k, v)} onReset={() => onReset(k)}
      footer={what && <BaseRateStrip rate={rate} value={brValue} what={what} />}
    />
  )
})

/** Terminal ROIC slider range: below ~2% the reinvestment needed for any growth exceeds NOPAT; the schema caps it at 100%. */
const TERMINAL_ROIC: [number, number] = [0.02, 1.0]

/** What the terminal year implies about the return on new capital (#84): a reality check on "free" terminal growth. */
export function ImpliedRonic({ result, a }: { result?: ValuationResult; a: Assumptions }) {
  if (!result || a.terminal_growth <= 0) return null
  const r = result.terminal.implied_ronic
  const wt = result.wacc + a.terminal_wacc_delta
  if (r == null) {
    return (
      <p className="py-1 text-[.8rem] text-warn" role="note">
        <Term id="ronic">Return on new capital</Term> implied: <strong>unbounded</strong>. The terminal value grows without net reinvestment, so growth is free; turn on terminal ROIC to charge for it.
      </p>
    )
  }
  const high = r > 3 * wt
  return (
    <p className={`py-1 text-[.8rem] ${high ? 'text-warn' : 'text-muted-foreground'}`} role="note">
      <Term id="ronic">Return on new capital</Term> implied: <strong className="tabular-nums">{fmtPct(r)}</strong>, {(r / wt).toFixed(1)}× the {fmtPct(wt)} terminal discount rate
      {high ? '. Growth is nearly free at that return; a lower terminal ROIC is more conservative.' : '.'}
    </p>
  )
}

export function AssumptionPanel({ company, result, errors }: { company: CompanyReady; result?: ValuationResult; errors: Record<string, string> }) {
  const { assumptions: a, scenario, defaults, origin, set, applyScenario, resetField, reset } = useAssumptions()
  const rates = useBaseRates(company.ticker).data
  const setNum = useCallback((k: NumKey, v: number) => set(k, v as never), [set])
  if (!a || !defaults) return null
  const rate = (m: BaseRateMetric) => (rates?.available ? rates.metrics[m] : undefined)
  const def = defaults[origin]
  const prov = company.default_provenance

  const field = (s: Spec) => {
    const [min, max] = bounds(s.key, company.limits, a, company.min_wacc_spread)
    const isEnd = s.key === 'revenue_growth_end'
    // with a custom per-year path the engine ignores the year-1 and final-year sliders (app/engine/dcf.py)
    const byPath = !!a.growth_path && (isEnd || s.key === 'revenue_growth_y1')
    const value = isEnd ? (a.revenue_growth_end ?? a.terminal_growth) : (a[s.key] as number)
    const br = BASE_RATE[s.key]
    // under a custom path the year-1 slider is ignored, so compare the path's first year instead
    const brValue = s.key === 'revenue_growth_y1' && a.growth_path?.length ? a.growth_path[0] : value
    return (
      <FieldRow
        key={s.key} k={s.key} label={s.label} unit={s.unit} step={s.step} min={min} max={max}
        value={value} def={isEnd ? (def.revenue_growth_end ?? def.terminal_growth) : (def[s.key] as number)}
        provenance={prov[s.key]} error={errors[s.key]} disabled={byPath}
        rate={br && rate(br[0])} brValue={brValue} what={br?.[1]} onSet={setNum} onReset={resetField}
      />
    )
  }
  const waccOn = a.wacc_override != null
  const [wlo, whi] = company.limits.wacc_override ?? [0.03, 0.25]
  const gp = company.limits.growth_path ?? GROWTH_PATH_LIMITS // per-element bounds the server enforces (#96)

  return (
    <Card as="aside" aria-label="Assumptions" className="sticky top-[calc(var(--verdict-bar-h,0px)+8px)] max-h-[calc(100vh-16px-var(--verdict-bar-h,0px)-var(--notice-h,0px))] overflow-y-auto p-3.5 max-[1099px]:static max-[1099px]:max-h-none">
      <PanelTitle>Assumptions</PanelTitle>
      <ScenarioPicker scenario={scenario} onPick={applyScenario} onReset={reset} />
      {errors._ && <div className="text-[.8rem] text-destructive">{errors._}</div>}

      <Section title="Growth">{GROWTH.map(field)}
        <ToggleField id="growth-path" checked={!!a.growth_path} onChange={(on) => set('growth_path', on ? growthByYear(a) : null)}>Custom growth per year</ToggleField>
        {a.growth_path && <p className="text-[.78rem] text-muted-foreground">Year-1 and final-year growth are set by the per-year path below.</p>}
        {a.growth_path && (
          <div className="grid grid-cols-5 gap-x-1.5 gap-y-1 text-[.8rem]" role="group" aria-label="Revenue growth by year (%)">
            {a.growth_path.map((g, i) => (
              <PctCell key={i} label={`Y${i + 1}`} value={g} min={gp[0]} max={gp[1]} onChange={(v) => set('growth_path', a.growth_path!.map((x, j) => (j === i ? v : x)))} />
            ))}
          </div>
        )}
        {rate('rev_cagr_5y') && (
          <div className="pt-1.5">
            <div className="text-[.88rem]">Forecast revenue CAGR, first {Math.min(5, a.horizon_years)} years <strong className="tabular-nums">{fmtPct(forecastCagr(a))}</strong></div>
            <BaseRateStrip rate={rate('rev_cagr_5y')} value={forecastCagr(a)} what="five-year revenue CAGR" />
          </div>
        )}
        {rates?.available && <p className="pt-1 text-[.72rem] text-muted-foreground">{rates.note}</p>}
      </Section>
      <Section title="Margins & reinvestment">
        {MARGINS.map(field)}
        <div className="flex items-center justify-between py-1.5 text-[.88rem]"><span>SBC treatment</span>
          <Segmented label="SBC treatment" value={a.sbc_treatment} options={[['expense', 'Expense'], ['addback', 'Add back']]} onChange={(v) => set('sbc_treatment', v)} />
        </div>
      </Section>
      <Section title="Discount rate">
        <div className="py-1 text-[.9rem]"><Term id="wacc" live={!waccOn && result ? waccBreakdown(a, result.wacc) : undefined}>WACC</Term> <strong>{fmtPct(waccOn ? a.wacc_override : result?.wacc, 2)}</strong> <Sub>{waccOn ? 'override' : 'computed'}</Sub><HowLink to={METHOD.wacc} what="WACC" /></div>
        <ToggleField id="wacc-override" kind="switch" checked={waccOn} onChange={(on) => set('wacc_override', on ? +clamp(result?.wacc ?? 0.09, [wlo, whi]).toFixed(4) : null)}>Override WACC</ToggleField>
        {waccOn
          ? <SliderField id="wacc_override" label="WACC" term="wacc" unit="pct" step={0.001} min={wlo} max={whi} value={a.wacc_override!} def={def.wacc_override} error={errors.wacc_override}
              onChange={(v) => set('wacc_override', v)} onReset={() => resetField('wacc_override')} />
          : WACC.map(field)}
      </Section>
      <Section title="Terminal value">
        <div className="flex items-center justify-between py-1.5 text-[.88rem]"><span>Method</span>
          <Segmented label="Terminal value method" value={a.terminal_method} options={[['gordon', 'Gordon growth'], ['exit_multiple', 'Exit multiple']]} onChange={(v) => set('terminal_method', v)} />
        </div>
        {a.terminal_method === 'gordon' ? field(P('terminal_growth', 'Terminal growth', 0.0005)) : field({ key: 'exit_ebitda_multiple', label: 'Exit EV/EBITDA', step: 0.5, unit: 'x' })}
        {a.terminal_method === 'gordon' && (
          <>
            <ToggleField id="terminal-roic" kind="switch" checked={a.terminal_roic != null}
              onChange={(on) => set('terminal_roic', on ? +clamp(def.terminal_roic ?? result?.wacc ?? 0.1, TERMINAL_ROIC).toFixed(3) : null)}>
              Charge for growth (terminal ROIC)
            </ToggleField>
            {a.terminal_roic != null && (
              <SliderField id="terminal_roic" label="Return on new capital" term="ronic" unit="pct" step={0.005} min={TERMINAL_ROIC[0]} max={TERMINAL_ROIC[1]}
                value={a.terminal_roic} def={def.terminal_roic ?? undefined} provenance={prov.terminal_roic} error={errors.terminal_roic}
                onChange={(v) => set('terminal_roic', v)} onReset={() => resetField('terminal_roic')} />
            )}
            <ImpliedRonic result={result} a={a} />
          </>
        )}
        <ToggleField id="mid-year" kind="switch" checked={a.mid_year} onChange={(v) => set('mid_year', v)}>Mid-year discounting</ToggleField>
      </Section>
    </Card>
  )
}
