import { ArrowRight, CircleHelp, Equal, TrendingDown, TrendingUp, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import type { Model } from '../api/types'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { Note } from '../dataQuality'
import { fmtPct, fmtSignedPct, fmtUsd } from '../format'
import { isStale, mcKey, mixWeights } from '../mc'
import { useWeights } from '../scenarioWeights'
import { useMC } from '../store'
import type { SummaryVM } from '../summary'
import { VERDICT_LABEL, type VerdictKind } from '../verdict'
import { useThresholds } from '../verdictConfig'
import { Sub } from './Bits'
import { METHOD } from '../methodAnchors'
import { HowLink } from './HowLink'
import { MosGauge } from './MosGauge'
import { DataQualityBadge, WarningsPanel } from './Notes'
import { Num } from './Num'

export const ANCHOR = 'verdict-anchor'

const CHIP: Record<VerdictKind, { cls: string; Icon: typeof Equal }> = {
  under: { cls: 'border-undervalued bg-undervalued-bg text-undervalued', Icon: TrendingUp },
  over: { cls: 'border-overvalued bg-overvalued-bg text-overvalued', Icon: TrendingDown },
  fair: { cls: 'border-input bg-muted text-foreground', Icon: Equal },
  nm: { cls: 'border-input bg-muted text-muted-foreground', Icon: CircleHelp },
}
/** Verdict as icon + text + tint: colour is never the only signal. */
export function VerdictChip({ kind, className }: { kind: VerdictKind; className?: string }) {
  const { cls, Icon } = CHIP[kind]
  return <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1 text-sm font-semibold', cls, className)}><Icon className="size-4" aria-hidden="true" />{VERDICT_LABEL[kind]}</span>
}

const Stat = ({ label, children }: { label: ReactNode; children: ReactNode }) => <div className="flex flex-col"><Sub>{label}</Sub>{children}</div>

/** The verdict first: identity, headline value with its verdict, the range, one sentence, the caveat. */
export function VerdictHero({ vm, notes, controls }: { vm: SummaryVM; notes: Note[]; controls?: ReactNode }) {
  const v = vm.verdict
  const th = useThresholds()
  const rel = { level: v.kind === 'nm' ? 'unusable' as const : v.low ? 'low' as const : 'ok' as const, reasons: v.reasons }
  return (
    <header id={ANCHOR} className="rounded-[10px] border border-border bg-card px-4 py-4 sm:px-5">
      <h1 className="text-2xl font-semibold">{vm.ticker} <span className="text-base font-normal text-muted-foreground">{vm.name}</span></h1>
      <div className="mt-0.5 text-[.85rem] text-muted-foreground">{vm.sector} · {vm.industry} · as of {vm.asOf} <DataQualityBadge notes={notes} reliability={rel.level === 'ok' ? null : rel} /></div>
      {v.kind === 'nm' ? (
        <div className="mt-4">
          <VerdictChip kind="nm" />
          <p className="mt-2 text-[.95rem]">Price <strong className="tabular-nums">{fmtUsd(vm.price)}</strong>. No value or verdict is shown, because the numbers would mislead.</p>
          <ul className="mt-1.5 list-disc pl-5 text-[.9rem]">{v.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      ) : (
        <>
          <div className="mt-4 flex flex-wrap items-end gap-x-7 gap-y-3">
            <div className="flex flex-col items-start gap-1">
              <Sub>{vm.valueName} <span className="sr-only">per share</span><HowLink to={vm.model === 'ri' ? METHOD.ri : METHOD.dcf} what={`the ${vm.valueName.toLowerCase()}`} /></Sub>
              <Num value={vm.value} className="text-[2.5rem] font-semibold leading-none tabular-nums text-primary" />
            </div>
            <VerdictChip kind={v.kind} className="mb-1 px-3.5 py-1.5 text-base" />
            <Stat label="Price"><strong className="text-[1.15rem] tabular-nums">{fmtUsd(vm.price)}</strong></Stat>
            <Stat label={<>Margin of safety<HowLink to={METHOD.verdict} what="the margin of safety" /></>}><strong className="text-[1.15rem] tabular-nums">{fmtSignedPct(v.mos, 0)}</strong></Stat>
            <Stat label="Upside"><strong className="text-[1.15rem] tabular-nums">{fmtSignedPct(v.upside, 0)}</strong></Stat>
          </div>
          {v.low && (
            <Alert variant="warn" role="status" className="mt-3">
              <TriangleAlert className="mr-1.5 inline size-4 align-text-bottom" aria-hidden="true" />
              <strong>Low confidence.</strong> Treat this verdict as rough.{v.reasons.length > 0 && <ul className="mt-1 list-disc pl-5">{v.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
            </Alert>
          )}
          {vm.sentence && <p className="mt-3 text-base">{vm.sentence}</p>}
          <div className="mt-3"><MosGauge vm={vm} /></div>
          {controls && <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-border pt-3">{controls}</div>}
          <p className="mt-3 text-xs text-muted-foreground">
            {th.custom ? 'Your' : 'Default'} thresholds on margin of safety (1 − price ÷ value): Undervalued at {fmtSignedPct(th.under, 0)} or more, Overvalued at {fmtSignedPct(th.over, 0).replace('-', '−')} or less, otherwise Fair. A model output for orientation, not investment advice. <Link to="/settings" className="text-primary underline underline-offset-2">Change thresholds</Link>
          </p>
        </>
      )}
    </header>
  )
}

/** One-line result: used by the sticky bar and at the top of the mobile assumptions sheet (the live value stays visible while editing). */
export function VerdictCompact({ vm, className, children }: { vm: SummaryVM; className?: string; children?: ReactNode }) {
  const v = vm.verdict
  return (
    <div className={cn('flex items-center gap-3', className)}>
      <strong>{vm.ticker}</strong>
      {v.kind === 'nm' ? <VerdictChip kind="nm" className="px-2 py-0.5 text-xs" /> : <>
        <span className="tabular-nums text-muted-foreground max-[420px]:hidden">{fmtUsd(vm.price)}</span>
        <span className="text-muted-foreground max-[420px]:hidden" aria-hidden="true">→</span>
        <Num value={vm.value} className="text-lg font-semibold tabular-nums" />
        <VerdictChip kind={v.kind} className="px-2 py-0.5 text-xs" />
        <span className="tabular-nums text-[.85rem] text-muted-foreground max-[520px]:hidden">MoS {fmtSignedPct(v.mos, 0)}</span>
      </>}
      {children}
    </div>
  )
}

/** CSS variable with the visible sticky bar's height (0px when hidden); see STICKY_PANEL. */
export const BAR_VAR = '--verdict-bar-h'

/** Condensed verdict bar that slides in once the hero / header has scrolled out of view. */
export function StickyVerdictBar({ vm, action }: { vm: SummaryVM; action?: ReactNode }) {
  const [show, setShow] = useState(false)
  useEffect(() => {
    const el = document.getElementById(ANCHOR)
    if (!el || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(([e]) => setShow(!e.isIntersecting && e.boundingClientRect.top < 0))
    io.observe(el)
    return () => io.disconnect()
  }, [])
  // Sticky side panels (assumptions, MC distributions) read this offset so the fixed bar never covers their top.
  const bar = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const root = document.documentElement.style
    root.setProperty(BAR_VAR, show && bar.current ? `${bar.current.offsetHeight}px` : '0px')
    return () => { root.removeProperty(BAR_VAR) }
  }, [show])
  return (
    <div
      ref={bar}
      inert={!show} aria-hidden={!show}
      className={cn('verdict-top-bar fixed inset-x-0 top-0 z-40 border-b border-border bg-card/95 shadow-sm backdrop-blur reduce-transparency:bg-card reduce-transparency:backdrop-blur-none transition-[transform,opacity] duration-200 motion-reduce:transition-none', show ? 'translate-y-0 opacity-100' : '-translate-y-full opacity-0')}
    >
      <VerdictCompact vm={vm} className="mx-auto max-w-[1500px] px-4 py-2">{action && <span className="ml-auto">{action}</span>}</VerdictCompact>
    </div>
  )
}

/** The three assumptions that move the value most, with where each came from; each opens the field that edits it. */
export function DriversStrip({ vm }: { vm: SummaryVM }) {
  const { search } = useLocation()
  if (!vm.drivers.length) return null
  return (
    <section aria-label="What drives this">
      <h2 className="mb-1.5 text-base font-semibold uppercase tracking-wider text-muted-foreground">What drives this</h2>
      <ul className="grid list-none grid-cols-1 gap-2.5 p-0 sm:grid-cols-3">
        {vm.drivers.map((d) => (
          <li key={d.key}>
            <Link
              to={{ pathname: `/c/${vm.ticker}/${d.tab}`, search, hash: `#${d.field}` }} aria-label={`Edit ${d.label}, now ${d.value}`}
              className="flex h-full flex-col rounded-[10px] border border-border bg-card px-3.5 py-3 text-card-foreground no-underline outline-ring hover:bg-accent focus-visible:outline-2"
            >
              <Sub>{d.label}</Sub>
              <strong className="text-xl tabular-nums">{d.value}</strong>
              {d.note && <span className="mt-0.5 line-clamp-2 text-[.8rem] text-muted-foreground">{d.note}</span>}
              <span className="mt-auto inline-flex items-center gap-1 pt-1.5 text-[.85rem] text-primary">Edit <ArrowRight className="size-3.5" aria-hidden="true" /></span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Monte Carlo result if one is cached for this ticker (and says when it no longer matches the inputs); otherwise a way in. */
export function McTeaser({ vm, model, live }: { vm: SummaryVM; model: Model; live: object | null }) {
  const mc = useMC()
  const { search } = useLocation()
  const to = { pathname: `/c/${vm.ticker}/mc`, search }
  const [weights] = useWeights(vm.ticker)
  const r = mc.ticker === vm.ticker ? mc.result : null
  if (!r) {
    return (
      <Card>
        <CardTitle>Odds <Sub>Monte Carlo</Sub></CardTitle>
        <p className="mb-2 text-[.9rem] text-muted-foreground">How often would the value beat the price if the inputs are uncertain? Not run yet for this company.</p>
        <Button asChild variant="outline"><Link to={to} className="no-underline">Run Monte Carlo</Link></Button>
      </Card>
    )
  }
  const stale = isStale(mc.ranKey, mcKey(live as never, mc.config, mc.n, mc.seed, mixWeights(mc.mix, model, weights)))
  return (
    <Card>
      <CardTitle>Odds <Sub>Monte Carlo, {r.n.toLocaleString('en-US')} runs{model === 'ri' ? ', residual income' : ''}</Sub></CardTitle>
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
        <Stat label="Chance value exceeds price"><strong className="text-xl tabular-nums">{r.prob_above_price == null ? '–' : fmtPct(r.prob_above_price, 0)}</strong></Stat>
        <Stat label="Middle 80% of values"><strong className="text-xl tabular-nums">{fmtUsd(r.percentiles.p10, 0)} to {fmtUsd(r.percentiles.p90, 0)}</strong></Stat>
        <Stat label="Median"><strong className="text-xl tabular-nums">{fmtUsd(r.percentiles.p50, 0)}</strong></Stat>
      </div>
      {stale && <p className="mt-1.5 text-[.82rem] text-warn">Based on earlier assumptions; re-run to update.</p>}
      <Button asChild variant="link" className="mt-1"><Link to={to}>Open Monte Carlo</Link></Button>
    </Card>
  )
}

/** Landing tab content below the hero: drivers, price vs value, data quality, odds. */
export function SummaryTab({ vm, chart, notes, model, live, snapshots }: { vm: SummaryVM; chart: ReactNode; notes: Note[]; model: Model; live: object | null; snapshots?: ReactNode }) {
  const nm = vm.verdict.kind === 'nm'
  return (
    <div className="flex flex-col gap-3.5">
      {!nm && <DriversStrip vm={vm} />}
      {!nm && chart}
      <WarningsPanel notes={notes} />
      {!nm && <McTeaser vm={vm} model={model} live={live} />}
      {!nm && snapshots}
    </div>
  )
}
