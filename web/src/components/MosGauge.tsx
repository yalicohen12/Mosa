import { useEffect, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { fmtUsd } from '../format'
import { BAND_WORD, fairZone, gapText, gaugeScale, REVEAL_KEY, stickyBand } from '../gauge'
import { SPRING, usePrefersReducedMotion, useSpring } from '../motion'
import type { SummaryVM } from '../summary'
import { bandOfMos, type Band } from '../verdictConfig'

const FILL: Record<Band, string> = { under: 'bg-undervalued', over: 'bg-overvalued', fair: 'bg-muted-foreground/50' }
const TEXT: Record<Band, string> = { under: 'text-undervalued', over: 'text-overvalued', fair: 'text-foreground' }
const HATCH = 'bg-[repeating-linear-gradient(135deg,var(--muted-foreground)_0_1.5px,transparent_1.5px_6px)] opacity-45'

const session = () => { try { return typeof window === 'undefined' ? null : window.sessionStorage } catch { return null } }

/**
 * Margin-of-safety gauge (#68): one axis with the bear-to-bull range, the fair zone (hatched: the prices at which the
 * verdict would be Fair), and a fill from the price to the value coloured by the verdict. On the first view of a ticker in a
 * session the value marker springs out from the price; never under reduced motion. Crossing a threshold uses a small
 * hysteresis so the colour and label do not chatter, and pulses once. Every number and the verdict are also in text.
 */
export function MosGauge({ vm }: { vm: SummaryVM }) {
  const { bear, bull, value, price, ticker } = vm
  const reduce = usePrefersReducedMotion()
  const [revealed, setRevealed] = useState(() => reduce || !!session()?.getItem(REVEAL_KEY(ticker)))
  // one press pulse when the reveal lands, only for a positive verdict
  const [pop, setPop] = useState(false)
  const positive = bandOfMos(1 - price / value) === 'under'
  useEffect(() => {
    if (revealed) return
    try { session()?.setItem(REVEAL_KEY(ticker), '1') } catch { /* private mode: replays, harmless */ }
    const id = requestAnimationFrame(() => setRevealed(true))
    const t = positive ? setTimeout(() => setPop(true), 550) : undefined
    return () => { cancelAnimationFrame(id); clearTimeout(t) }
  }, [revealed, ticker, positive])
  const shown = useSpring(revealed ? value : price, SPRING.reveal) ?? value

  // hysteretic band (adjusting state while rendering, React's documented pattern for "state from previous render")
  const mos = 1 - price / value
  const [band, setBand] = useState<Band>(() => bandOfMos(mos))
  const [pulse, setPulse] = useState(0)
  const next = stickyBand(mos, band)
  if (next !== band) { setBand(next); setPulse((p) => p + 1) }
  useEffect(() => {
    if (pulse === 0) return
    if (typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches) navigator.vibrate?.(8)
  }, [pulse])

  const [z0, z1] = fairZone(value)
  const s = gaugeScale([bear, bull, value, price, z0, z1])
  const pct = (v: number) => `${s.x(v)}%`
  const a = Math.min(price, shown), b = Math.max(price, shown)
  const outside = price > bull ? 'The price is above even the bull case.' : price < bear ? 'The price is below even the bear case.' : null
  const key = (glyph: ReactNode, text: ReactNode) => <li className="flex items-center gap-1.5 whitespace-nowrap">{glyph}{text}</li>
  const summary = `${BAND_WORD[band]}: ${gapText(value, price)}. ${vm.valueName} ${fmtUsd(value)}, price ${fmtUsd(price)}; bear to bull ${fmtUsd(bear, 0)} to ${fmtUsd(bull, 0)}; Fair between ${fmtUsd(z0, 0)} and ${fmtUsd(z1, 0)}.`

  return (
    <figure className="m-0" aria-label={`Margin-of-safety gauge. ${summary}`}>
      <div className="relative mx-2 mt-3 h-4" aria-hidden="true">
        <div className="absolute inset-x-0 top-1/2 h-2 -translate-y-1/2 rounded-full bg-border" />
        <div className="absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-primary/20" style={{ left: pct(bear), width: `${s.x(bull) - s.x(bear)}%` }} />
        <div data-testid="fair-zone" className={cn('absolute top-1/2 h-4 -translate-y-1/2 rounded-sm', HATCH)} style={{ left: pct(z0), width: `${s.x(z1) - s.x(z0)}%` }} />
        <div data-testid="gap-fill" data-band={band} className={cn('absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full transition-colors duration-150', FILL[band])} style={{ left: pct(a), width: `${s.x(b) - s.x(a)}%` }} />
        <span key={`${pulse}-${pop}`} className={cn('absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rotate-45 border-2 border-card bg-primary', (pulse > 0 || pop) && 'gauge-pulse')} style={{ left: pct(shown) }} />
        <span className="absolute -top-1 h-6 w-[3px] -translate-x-1/2 rounded-sm bg-foreground" style={{ left: pct(price) }} />
      </div>
      <p className={cn('m-0 mt-2 text-center text-[.9rem] font-medium', TEXT[band])}>{BAND_WORD[band]}: {gapText(value, price)}</p>
      <ul className="m-0 mt-1.5 flex list-none flex-wrap justify-center gap-x-5 gap-y-1 p-0 text-[.85rem] tabular-nums">
        {key(<span className="h-2.5 w-6 rounded-full bg-primary/20" aria-hidden="true" />, <>Bear to bull <strong>{fmtUsd(bear, 0)} to {fmtUsd(bull, 0)}</strong></>)}
        {key(<span className={cn('h-3 w-6 rounded-sm', HATCH)} aria-hidden="true" />, <>Fair zone <strong>{fmtUsd(z0, 0)} to {fmtUsd(z1, 0)}</strong></>)}
        {key(<span className="size-2.5 rotate-45 bg-primary" aria-hidden="true" />, <>{vm.valueName} <strong>{fmtUsd(value)}</strong></>)}
        {key(<span className="h-3.5 w-[3px] rounded-sm bg-foreground" aria-hidden="true" />, <>Price <strong>{fmtUsd(price)}</strong></>)}
      </ul>
      {outside && <figcaption className="mt-1 text-center text-[.82rem] text-muted-foreground">{outside}</figcaption>}
    </figure>
  )
}
