import type { CSSProperties, ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** A picture for assistive tech: `alt` says everything the drawing shows; the caption is ordinary visible text. */
export function Figure({ alt, caption, children }: { alt: string; caption?: ReactNode; children: ReactNode }) {
  return (
    <figure className="rounded-[10px] border border-border bg-card p-3 text-[.82rem] tabular-nums sm:p-4">
      <div role="img" aria-label={alt}>{children}</div>
      {caption && <figcaption className="mt-3 text-muted-foreground">{caption}</figcaption>}
    </figure>
  )
}

const pct = (x: number, of: number) => `${(x / of) * 100}%`
/** Forced-colour modes drop backgrounds, so every mark opts back in with an outline (see [data-cue] in index.css). */
const Mark = ({ className, style }: { className: string; style: CSSProperties }) => <span data-cue className={cn('absolute rounded-sm', className)} style={style} />

export interface Step { label: string; amount: number; total?: boolean }

/** Horizontal waterfall: totals start at zero, every other step floats from the running sum. */
export function Waterfall({ steps, fmt }: { steps: Step[]; fmt: (n: number) => string }) {
  const bars = steps.map((s, i) => {
    // running sum before this step: the last total plus every change since it
    const before = steps.slice(0, i).reduce((sum, p) => (p.total ? p.amount : sum + p.amount), 0)
    const from = s.total ? 0 : before
    const to = s.total ? s.amount : before + s.amount
    return { ...s, lo: Math.min(from, to), hi: Math.max(from, to) }
  })
  const max = Math.max(...bars.map((b) => b.hi))
  return (
    <div className="grid grid-cols-[minmax(0,10.5rem)_1fr_auto] items-center gap-x-2 gap-y-1.5">
      {bars.map((b) => (
        <div key={b.label} className={cn('contents', b.total && 'font-semibold')}>
          <span>{b.label}</span>
          <span className="relative h-4">
            <Mark className={cn('inset-y-0 min-w-0.5', b.total ? 'bg-primary' : b.amount < 0 ? 'border border-muted-foreground' : 'bg-muted-foreground')}
              style={{ left: pct(b.lo, max), width: pct(b.hi - b.lo, max) }} />
          </span>
          <span className="text-right">{b.total ? '' : b.amount < 0 ? '−' : '+'}{fmt(Math.abs(b.amount))}</span>
        </div>
      ))}
    </div>
  )
}

export interface Column { label: string; value: number; text: string; ghost?: number; ghostText?: string; strong?: boolean }

/** Vertical bars from zero. `ghost` draws an outlined bar behind the filled one (the amount before discounting). */
export function Columns({ items, height = 'h-32' }: { items: Column[]; height?: string }) {
  const max = Math.max(...items.map((c) => Math.max(c.value, c.ghost ?? 0)))
  return (
    <div className="flex items-end gap-1 sm:gap-2">
      {items.map((c) => (
        <div key={c.label} className="flex min-w-0 flex-1 flex-col items-center gap-1">
          {c.ghostText && <span className="text-muted-foreground">{c.ghostText}</span>}
          <span className={cn('relative w-full', height)}>
            {c.ghost != null && <Mark className="inset-x-0 bottom-0 border border-dashed border-muted-foreground" style={{ height: pct(c.ghost, max) }} />}
            <Mark className={cn('inset-x-0 bottom-0', c.strong === false ? 'bg-muted-foreground/45' : 'bg-primary')} style={{ height: pct(c.value, max) }} />
          </span>
          <span className="font-semibold">{c.text}</span>
          <span className="whitespace-nowrap text-muted-foreground">{c.label}</span>
        </div>
      ))}
    </div>
  )
}

export interface Part { label: string; share: number; text: string; strong?: boolean }

/** One bar split into labelled shares of a whole. */
export function Split({ parts }: { parts: Part[] }) {
  return (
    <>
      <div className="flex h-5 gap-0.5">
        {parts.map((p) => <span key={p.label} data-cue className={cn('rounded-sm', p.strong ? 'bg-primary' : 'bg-muted-foreground/45')} style={{ width: `${p.share * 100}%` }} />)}
      </div>
      <dl className="mt-2 flex flex-wrap justify-between gap-x-4 gap-y-1">
        {parts.map((p) => (
          <div key={p.label} className="flex items-baseline gap-1.5">
            <span aria-hidden="true" className={cn('size-2.5 shrink-0 rounded-sm', p.strong ? 'bg-primary' : 'bg-muted-foreground/45')} />
            <dt className="text-muted-foreground">{p.label}</dt>
            <dd className="font-semibold">{p.text}</dd>
          </div>
        ))}
      </dl>
    </>
  )
}

export interface Marker { at: number; text: string; primary?: boolean }

/** Ranges on a shared price axis, with vertical markers (value, price) crossing all of them. */
export function Ranges({ min, max, rows, markers }: { min: number; max: number; rows: { label: string; low: number; high: number; text: string }[]; markers: Marker[] }) {
  const at = (x: number) => pct(x - min, max - min)
  return (
    <>
      {rows.map((r) => (
        <div key={r.label} className="mb-2">
          <div className="flex justify-between gap-2"><span>{r.label}</span><span>{r.text}</span></div>
          <div className="relative mt-1 h-4 rounded-sm bg-muted">
            <Mark className="inset-y-0 bg-muted-foreground/45" style={{ left: at(r.low), width: pct(r.high - r.low, max - min) }} />
            {markers.map((m) => <Mark key={m.text} className={cn('-inset-y-0.5 w-0.5', m.primary ? 'bg-primary' : 'bg-foreground')} style={{ left: at(m.at) }} />)}
          </div>
        </div>
      ))}
      <div className="flex flex-wrap gap-x-4">
        {markers.map((m) => (
          <span key={m.text} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={cn('h-3 w-0.5', m.primary ? 'bg-primary' : 'bg-foreground')} />{m.text}
          </span>
        ))}
      </div>
    </>
  )
}

export interface Zone { label: string; from: number; to: number; tone: 'under' | 'fair' | 'over'; text: string }
const TONE = { under: 'bg-undervalued-bg text-undervalued', fair: 'bg-muted text-foreground', over: 'bg-overvalued-bg text-overvalued' }

/** Price axis cut into the verdict bands, with the price marked above it. */
export function Bands({ min, max, zones, price, priceText }: { min: number; max: number; zones: Zone[]; price: number; priceText: string }) {
  const left = pct(price - min, max - min)
  return (
    <div className="pt-6">
      <div className="relative flex gap-0.5">
        {zones.map((z) => (
          <div key={z.label} data-cue className={cn('rounded-sm px-1 py-2 text-center', TONE[z.tone])} style={{ width: pct(z.to - z.from, max - min) }}>
            <div className="font-semibold">{z.label}</div>
            <div>{z.text}</div>
          </div>
        ))}
        <Mark className="-top-2 bottom-0 w-0.5 -translate-x-1/2 bg-foreground" style={{ left }} />
        <span className="absolute -top-7 -translate-x-1/2 whitespace-nowrap font-semibold" style={{ left }}>{priceText}</span>
      </div>
    </div>
  )
}
