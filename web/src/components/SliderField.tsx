import { Info, RotateCcw } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'
import { clamp, outOfBounds } from '../bounds'
import { beginPointerDrag, keyStep } from '../drag'
import { GLOSSARY, type TermId } from '../glossary'
import { TermBody } from './Term'

export type Unit = 'pct' | 'num' | 'int' | 'x'

const toDisp = (v: number, u: Unit) => (u === 'pct' ? +(v * 100).toFixed(2) : +v.toFixed(3))
const fromDisp = (v: number, u: Unit) => (u === 'pct' ? v / 100 : v)
const suffix: Record<Unit, string> = { pct: '%', num: '', int: '', x: 'x' }
const show = (v: number, u: Unit) => `${toDisp(v, u)}${suffix[u]}`

/** Percent cell that keeps what the user is typing ("-", "1.", "") instead of coercing it to 0 on every keystroke; commits only parseable values. */
/*  With `min`/`max` (the server's per-element limits, e.g. limits.growth_path) an out-of-range value is never sent, so it
 *  can't cause a 422: the cell is marked invalid with the allowed range, and on blur it snaps to the nearest bound. */
export function PctCell({ label, value, onChange, min = -Infinity, max = Infinity }: { label: string; value: number; onChange: (v: number) => void; min?: number; max?: number }) {
  const [txt, setTxt] = useState<string | null>(null)
  const n = txt == null ? value * 100 : parseFloat(txt)
  const parsed = Number.isFinite(n)
  const inRange = parsed && n / 100 >= min && n / 100 <= max
  const range = Number.isFinite(min) && Number.isFinite(max) ? `${+(min * 100).toFixed(2)}% to ${+(max * 100).toFixed(2)}%` : null
  return (
    <label className="flex flex-col text-muted-foreground">{label}
      <Input type="text" inputMode="decimal" className="h-7 px-1.5 text-foreground" value={txt ?? String(+(value * 100).toFixed(2))}
        aria-invalid={txt != null && !inRange}
        title={range ? `Allowed: ${range}` : undefined}
        onChange={(e) => { setTxt(e.target.value); const v = parseFloat(e.target.value) / 100; if (Number.isFinite(v) && v >= min && v <= max) onChange(v) }}
        onBlur={() => { if (parsed && !inRange) onChange(clamp(n / 100, [min, max])); setTxt(null) }} />
      {txt != null && parsed && !inRange && range && <span role="status" className="text-[.72rem] text-warn">{range}</span>}
    </label>
  )
}

/** The "i" next to a field: what the term means (glossary) and where the default came from, in one popover (click, Enter
 *  or tap), so it works on touch and is never clipped by the scrolling panel. One icon per field keeps the row quiet. */
export function Provenance({ text, term, label }: { text?: string; term?: TermId; label?: string }) {
  if (!text && !term) return null
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={term ? `About ${label ?? GLOSSARY[term].term}` : `Source: ${text}`} className="text-muted-foreground"><Info className="size-3.5" aria-hidden="true" /></Button>
      </PopoverTrigger>
      <PopoverContent className={term ? 'w-72' : 'w-56'} side="right" align="start">{term ? <TermBody id={term} source={text} /> : text}</PopoverContent>
    </Popover>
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
  /** glossary entry for the label; shown with the provenance in the field's info popover */
  term?: TermId
  error?: string
  disabled?: boolean
  onChange: (v: number) => void
  onReset: () => void
  /** context under the slider, e.g. the base-rate strip */
  footer?: ReactNode
}

/** Keys that step a native range input: each one extends the keyboard drag phase (#62). */
const STEP_KEYS = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End'])

export function SliderField({ id, label, value, def, min, max, step, unit, provenance, term, error, disabled, onChange, onReset, footer }: Props) {
  const [txt, setTxt] = useState<string | null>(null)
  const capped = !!provenance && /clamped/.test(provenance)
  const changed = def != null && Math.abs(def - value) > 1e-9
  // dynamic bounds can tighten under a value (e.g. risk-free lowered below terminal growth): say so instead of parking the thumb at the cap
  const out = !disabled && outOfBounds(value, [min, max])
  const near = clamp(value, [min, max])
  const commit = (s: string) => {
    setTxt(s)
    const n = parseFloat(s)
    if (Number.isFinite(n)) onChange(clamp(fromDisp(n, unit), [min, max]))
  }
  return (
    <div className="py-1.5">
      <div className="flex items-center gap-1.5">
        <Label htmlFor={`${id}-n`} className="flex-1 text-[.88rem]">{label}</Label>
        {capped && <Badge variant="warn">capped</Badge>}
        <Provenance text={provenance} term={term} label={label} />
        {changed && <span data-cue className="size-[7px] rounded-full bg-primary" title="differs from default" aria-hidden="true" />}
        <Input
          id={`${id}-n`} className={cn('w-[5.5rem] px-1.5 py-0.5 text-right tabular-nums', error && 'border-destructive')} type="number" aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined} inputMode="decimal" disabled={disabled}
          step={unit === 'pct' ? step * 100 : step} min={toDisp(min, unit)} max={toDisp(max, unit)}
          value={txt ?? toDisp(value, unit)} onChange={(e) => commit(e.target.value)} onBlur={() => setTxt(null)}
        />
        <span className="w-4 text-[.85rem] text-muted-foreground">{suffix[unit]}</span>
        <Button variant="ghost" size="icon" disabled={!changed || disabled} onClick={onReset} aria-label={`Reset ${label} to default`} title={def != null ? `Reset to ${show(def, unit)}` : 'Reset'}><RotateCcw className="size-3.5" aria-hidden="true" /></Button>
      </div>
      <input
        type="range" aria-label={`${label} slider`} disabled={disabled} className={cn('mt-1 block w-full', out ? 'accent-destructive' : 'accent-primary')} aria-invalid={out || undefined}
        min={min} max={max} step={step} value={clamp(value, [min, max])}
        onChange={(e) => { setTxt(null); onChange(parseFloat(e.target.value)) }}
        onPointerDown={beginPointerDrag} onKeyDown={(e) => { if (STEP_KEYS.has(e.key)) keyStep() }}
      />
      {footer}
      {out && (
        <div className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[.78rem] text-destructive">
          Outside the allowed range {show(min, unit)}–{show(max, unit)}.
          <Button variant="link" className="h-auto p-0 text-[.78rem]" onClick={() => { setTxt(null); onChange(near) }}>Clamp to {show(near, unit)}</Button>
        </div>
      )}
      {capped && <div className="mt-0.5 text-[.78rem] text-warn">Default hit a guardrail: {provenance}</div>}
      {error && <div className="mt-0.5 text-[.8rem] text-destructive" id={`${id}-err`}>{error}</div>}
    </div>
  )
}
