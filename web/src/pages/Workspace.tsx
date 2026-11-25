// Company page layout: a left rail (views + live verdict). The Valuation view answers "cheap or dear, and why?" on one screen
// (verdict, one sentence, price vs value, the three drivers), then offers the working in four sub-tabs; the assumptions live in a
// drawer. Monte Carlo, Relative, Financials and Quality are their own views. Phone: the rail becomes a scrolling top row.
import { SlidersHorizontal } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'
import { fmtSignedPct, fmtUsd } from '../format'
import type { Model } from '../api/types'
import type { SummaryVM } from '../summary'
import { Sub } from '../components/Bits'
import { DriversStrip, McTeaser, VerdictChip, VerdictCompact } from '../components/Summary'
import { useScrollEdges } from '@/lib/useScrollEdges'

export interface Pieces {
  ticker: string
  tab: string
  vm: SummaryVM
  model: Model
  live: object | null
  panel: ReactNode        // assumptions panel
  heroControls: ReactNode // scenario chips + modified status
  banner: ReactNode       // low-reliability banner: stays on the first screen
  caveats: ReactNode      // data-quality notes: behind "Data and caveats"
  freshness: ReactNode    // data freshness strip
  toolbar: ReactNode      // watch + copy link
  story: ReactNode        // what the price implies, against history
  chart: ReactNode        // price vs value
  alerts: ReactNode       // rejected-input / compute error
  valuation: ReactNode    // value bridge
  reverse: ReactNode
  forecast: ReactNode
  heatmap: ReactNode
  earnings: ReactNode     // earnings power + ROIC
  snapshots: ReactNode    // saved scenarios, snapshots, journal, valuation file
  resultsCol: (children: ReactNode) => ReactNode // dims while a new response is on its way
  why?: ReactNode         // "Why this number" drawer trigger (FCFF companies)
  heavyView: ReactNode    // Monte Carlo / Relative / Financials / Quality content for the current tab
}

// The old summary/overview/dcf routes all land on Valuation, so existing links keep working.
const GROUPS = [
  ['Valuation', [['val', 'Valuation', 'summary'], ['mc', 'Monte Carlo', 'mc'], ['rel', 'Relative', 'rel']]],
  ['Company', [['financials', 'Financials', 'financials'], ['quality', 'Quality', 'quality']]],
] as const
const viewOf = (tab: string) => (['mc', 'rel', 'financials', 'quality'].includes(tab) ? tab : 'val')

// tone: teal = Mosa's value (primary), blue/orange = under/overvalued; "fair" and "nm" stay neutral
const TONE = {
  value: 'border-primary/50 bg-card text-primary',
  under: 'border-undervalued bg-undervalued-bg text-undervalued',
  over: 'border-overvalued bg-overvalued-bg text-overvalued',
  none: 'border-border bg-card text-foreground',
} as const
const Tile = ({ label, tone = 'none', children }: { label: string; tone?: keyof typeof TONE; children: ReactNode }) => (
  <div className={cn('flex flex-col gap-0.5 rounded-[10px] border px-3.5 py-2.5', TONE[tone])}>
    <Sub>{label}</Sub><strong className="text-2xl tabular-nums leading-tight">{children}</strong>
  </div>
)

/** Assumptions in a right-hand drawer; a link from a driver ("Edit growth", `#field`) opens it and focuses the field. */
function AssumptionsDrawer({ vm, panel }: { vm: SummaryVM; panel: ReactNode }) {
  const [open, setOpen] = useState(false)
  const { hash, key } = useLocation()
  useEffect(() => { if (hash) setOpen(true) }, [hash, key])
  useEffect(() => {
    if (!hash || !open) return
    const id = setTimeout(() => { const el = document.getElementById(hash.slice(1)); el?.scrollIntoView({ block: 'center' }); el?.focus({ preventScroll: true }) }, 80)
    return () => clearTimeout(id)
  }, [hash, key, open])
  return (
    <>
      <Button variant="default" onClick={() => setOpen(true)}><SlidersHorizontal aria-hidden="true" />Adjust assumptions</Button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent aria-describedby={undefined} className="co-theme !inset-y-0 !left-auto !right-0 !top-0 !bottom-auto h-dvh max-h-none w-[min(420px,100vw)] rounded-none border-l border-t-0">
          <div className="border-b border-border px-4 py-3 pr-14"><SheetTitle className="sr-only">Assumptions</SheetTitle><VerdictCompact vm={vm} /></div>
          <div className="overflow-y-auto p-3">{panel}</div>
        </SheetContent>
      </Sheet>
    </>
  )
}

const SUBTABS = [['value', 'Value'], ['risk', 'Risk and odds'], ['earnings', 'Earnings and returns'], ['notes', 'My notes']] as const

function Valuation(p: Pieces) {
  const { vm } = p
  const nm = vm.verdict.kind === 'nm'
  return (
    <div className="flex min-w-0 flex-col gap-4">
      {/* layer 1: the answer */}
      <div className="grid grid-cols-[repeat(3,minmax(0,1fr))] gap-3">
        <Tile label={vm.valueName} tone={nm ? 'none' : 'value'}>{fmtUsd(vm.value)}</Tile>
        <Tile label="Price">{fmtUsd(vm.price)}</Tile>
        <Tile label="Margin of safety" tone={vm.verdict.kind === 'under' || vm.verdict.kind === 'over' ? vm.verdict.kind : 'none'}>{nm ? '–' : fmtSignedPct(vm.verdict.mos, 0)}</Tile>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <VerdictChip kind={vm.verdict.kind} className="px-3 py-1 text-base" />
        {p.heroControls}
        <span className="ml-auto flex flex-wrap items-center gap-2">{p.why}<AssumptionsDrawer vm={vm} panel={p.panel} /></span>
      </div>
      {vm.sentence && <p className="m-0 text-base">{vm.sentence}</p>}
      {p.banner}
      {p.resultsCol(<>{p.alerts}{p.chart}</>)}
      {!nm && <DriversStrip vm={vm} />}
      <details className="rounded-[10px] border border-border bg-card px-3.5 py-2 text-sm">
        <summary className="cursor-pointer font-medium">Data and caveats</summary>
        <div className="mt-2 flex flex-col gap-2.5">{p.freshness}{p.caveats}</div>
      </details>
      {/* layer 2: the working, one section at a time */}
      <Tabs defaultValue="value" className="mt-1">
        <TabsList aria-label="Valuation detail" className="flex-wrap border-b border-border pb-2">
          {SUBTABS.map(([id, label]) => <TabsTrigger key={id} value={id}>{label}</TabsTrigger>)}
        </TabsList>
        <TabsContent value="value" className="mt-3.5 flex flex-col gap-3.5">
          {p.story}
          <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-3.5 min-[900px]:grid-cols-2"><div className="min-w-0">{p.valuation}</div><div className="min-w-0">{p.reverse}</div></div>
          {p.forecast}
        </TabsContent>
        <TabsContent value="risk" className="mt-3.5 flex flex-col gap-3.5">
          {p.heatmap}
          {!nm && <McTeaser vm={vm} model={p.model} live={p.live} />}
        </TabsContent>
        <TabsContent value="earnings" className="mt-3.5">{p.earnings}</TabsContent>
        <TabsContent value="notes" className="mt-3.5 flex flex-col gap-3.5">{p.snapshots}</TabsContent>
      </Tabs>
    </div>
  )
}

export function Workspace(p: Pieces) {
  const { search } = useLocation()
  const view = viewOf(p.tab)
  const nm = p.vm.verdict.kind === 'nm'
  const main = view === 'val' ? <Valuation {...p} /> : <div className="flex min-w-0 flex-col gap-3.5">{p.heavyView}</div>
  // phone: the groups sit in one sideways-scrolling row; each group keeps its natural width (shrink-0) so a group can never
  // be squeezed under its neighbour, and a fade marks the edge that hides more links (#358)
  const { ref: railRef, fade } = useScrollEdges(view, '[aria-current="page"]')
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 min-[1100px]:grid-cols-[176px_minmax(0,1fr)]">
      <nav aria-label="Valuation views" className="flex flex-col gap-3 min-[1100px]:sticky min-[1100px]:top-3">
        <div className="hidden rounded-[10px] border border-border bg-card px-3 py-2.5 min-[1100px]:block">
          <h1 className="m-0 text-xl font-semibold">{p.vm.ticker}</h1>
          <p className="m-0 text-xs leading-snug text-muted-foreground">{p.vm.name}<br />{p.vm.sector}</p>
          <dl className="m-0 mt-2.5 grid grid-cols-[auto_1fr] items-baseline gap-x-2 gap-y-1 border-t border-border pt-2.5 text-sm">
            <dt className="text-xs text-muted-foreground">Price</dt><dd className="m-0 text-right tabular-nums">{fmtUsd(p.vm.price)}</dd>
            <dt className="text-xs text-muted-foreground">{p.vm.valueName}</dt><dd className="m-0 text-right font-semibold tabular-nums">{fmtUsd(p.vm.value)}</dd>
            {!nm && <><dt className="text-xs text-muted-foreground">MoS</dt><dd className={cn('m-0 text-right font-semibold tabular-nums', p.vm.verdict.kind === 'under' && 'text-undervalued', p.vm.verdict.kind === 'over' && 'text-overvalued')}>{fmtSignedPct(p.vm.verdict.mos, 0)}</dd></>}
          </dl>
          <VerdictChip kind={p.vm.verdict.kind} className="mt-2.5 px-2 py-0.5 text-xs" />
        </div>
        <div ref={railRef} data-testid="view-rail" className={cn('flex gap-4 overflow-x-auto scroll-px-4 p-0.5 [scrollbar-width:none] min-[1100px]:flex-col min-[1100px]:gap-3', fade)}>
          {GROUPS.map(([group, items]) => (
            <div key={group} className="shrink-0">
              <h2 className="mb-1 hidden px-3 text-[.68rem] font-semibold uppercase tracking-widest text-muted-foreground min-[1100px]:block">{group}</h2>
              <ul className="m-0 flex list-none gap-2 p-0 min-[1100px]:flex-col min-[1100px]:gap-1">
                {items.map(([id, label, to]) => (
                  <li key={id}>
                    <Link to={{ pathname: `/c/${p.ticker}/${to}`, search }} aria-current={view === id ? 'page' : undefined}
                      className={cn('block whitespace-nowrap rounded-md border px-3 py-2 text-sm pointer-coarse:flex pointer-coarse:min-h-11 pointer-coarse:items-center no-underline outline-ring focus-visible:outline-2',
                        view === id ? 'border-primary bg-primary font-semibold text-primary-foreground' : 'border-transparent text-foreground hover:bg-accent')}>
                      {label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-1">{p.toolbar}</div>
      </nav>
      <div className="min-w-0">{main}</div>
    </div>
  )
}
