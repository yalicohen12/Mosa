import { useState } from 'react'
import { clamp } from '../bounds'

export type Unit = 'pct' | 'num' | 'int' | 'x'

const toDisp = (v: number, u: Unit) => (u === 'pct' ? +(v * 100).toFixed(2) : +v.toFixed(3))
const fromDisp = (v: number, u: Unit) => (u === 'pct' ? v / 100 : v)
const suffix: Record<Unit, string> = { pct: '%', num: '', int: '', x: 'x' }
const show = (v: number, u: Unit) => `${toDisp(v, u)}${suffix[u]}`

interface Props {
  id: string
  label: string
  value: number
  def: number | null | undefined
  min: number
  max: number
  step: number
  unit: Unit
  provenance?: string
  error?: string
  disabled?: boolean
  onChange: (v: number) => void
  onReset: () => void
}

export function SliderField({ id, label, value, def, min, max, step, unit, provenance, error, disabled, onChange, onReset }: Props) {
  const [txt, setTxt] = useState<string | null>(null)
  const changed = def != null && Math.abs(def - value) > 1e-9
  const commit = (s: string) => {
    setTxt(s)
    const n = parseFloat(s)
    if (Number.isFinite(n)) onChange(clamp(fromDisp(n, unit), [min, max]))
  }
  return (
    <div className={`field ${error ? 'has-error' : ''}`}>
      <div className="field-head">
        <label htmlFor={`${id}-n`}>{label}</label>
        {provenance && /clamped/.test(provenance) && <span className="capped" title={provenance}>capped</span>}
        {provenance && <span className="tip" tabIndex={0} role="note" aria-label={`Source: ${provenance}`} data-tip={provenance}>i</span>}
        {changed && <span className="dot" title="differs from default" aria-hidden="true" />}
        <input
          id={`${id}-n`} className="num" type="number" inputMode="decimal" disabled={disabled}
          step={unit === 'pct' ? step * 100 : step} min={toDisp(min, unit)} max={toDisp(max, unit)}
          value={txt ?? toDisp(value, unit)} onChange={(e) => commit(e.target.value)} onBlur={() => setTxt(null)}
        />
        <span className="unit">{suffix[unit]}</span>
        <button type="button" className="reset" disabled={!changed || disabled} onClick={onReset} aria-label={`Reset ${label} to default`} title={def != null ? `Reset to ${show(def, unit)}` : 'Reset'}>↺</button>
      </div>
      <input
        type="range" aria-label={`${label} slider`} disabled={disabled}
        min={min} max={max} step={step} value={clamp(value, [min, max])}
        onChange={(e) => { setTxt(null); onChange(parseFloat(e.target.value)) }}
      />
      {error && <div className="err" role="alert">{error}</div>}
    </div>
  )
}
