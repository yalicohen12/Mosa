import { useState } from 'react'
import { clamp } from '../bounds'

export type Unit = 'pct' | 'num' | 'int' | 'x'

const toDisp = (v: number, u: Unit) => (u === 'pct' ? +(v * 100).toFixed(2) : +v.toFixed(3))
const fromDisp = (v: number, u: Unit) => (u === 'pct' ? v / 100 : v)
const suffix: Record<Unit, string> = { pct: '%', num: '', int: '', x: 'x' }
const show = (v: number, u: Unit) => `${toDisp(v, u)}${suffix[u]}`

/** Percent cell that keeps what the user is typing ("-", "1.", "") instead of coercing it to 0 on every keystroke; commits only parseable values. */
export function PctCell({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  const [txt, setTxt] = useState<string | null>(null)
  return (
    <label>{label}
      <input type="text" inputMode="decimal" value={txt ?? String(+(value * 100).toFixed(2))}
        onChange={(e) => { setTxt(e.target.value); const n = parseFloat(e.target.value); if (Number.isFinite(n)) onChange(n / 100) }}
        onBlur={() => setTxt(null)} />
    </label>
  )
}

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
  const capped = !!provenance && /clamped/.test(provenance)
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
        {capped && <span className="capped">capped</span>}
        {provenance && <span className="tip" tabIndex={0} role="note" aria-label={`Source: ${provenance}`} data-tip={provenance}>i</span>}
        {changed && <span className="dot" title="differs from default" aria-hidden="true" />}
        <input
          id={`${id}-n`} className="num" type="number" aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined} inputMode="decimal" disabled={disabled}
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
      {capped && <div className="capnote">Default hit a guardrail: {provenance}</div>}
      {error && <div className="err" id={`${id}-err`} role="alert">{error}</div>}
    </div>
  )
}
