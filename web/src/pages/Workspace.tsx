// Company page layout: a left rail (views + live verdict) and, on the Valuation view, one dense canvas
// (stat tiles, chart, bridge, reverse DCF, sensitivity, forecast) beside a sticky assumptions column.
// Monte Carlo and Relative are their own views. Phone: the rail becomes a scrolling top row and the assumptions open in the sheet.
import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { cn } from '@/lib/utils'
import { fmtSignedPct, fmtUsd } from '../format'
import { useMediaQuery } from '../hooks'
import type { Model } from '../api/types'
import type { SummaryVM } from '../summary'
import { AssumptionsLayout, MOBILE } from '../components/AssumptionsLayout'
import { Sub } from '../components/Bits'
import { DriversStrip, McTeaser, VerdictChip } from '../components/Summary'

export interface Pieces {
  ticker: string
  tab: string
  vm: SummaryVM
  model: Model
  live: object | null
  panel: ReactNode        // assumptions panel
  heroControls: ReactNode // scenario chips + modified status
  notesPanel: ReactNode   // data-quality warnings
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
  heavyView: ReactNode    // Monte Carlo / Relative / Financials / Quality content for the current tab
}

// The old summary/overview/dcf routes all land on Valuation, so existing links keep working.
const GROUPS = [
  ['Valuation', [['val', 'Valuation', 'summary'], ['mc', 'Monte Carlo', 'mc'], ['rel', 'Relative', 'rel']]],
  ['Company', [['financials', 'Financials', 'financials'], ['quality', 'Quality', 'quality']]],
] as const
const viewOf = (tab: string) => (['mc', 'rel', 'financials', 'quality'].includes(tab) ? tab : 'val')

const Tile = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="flex flex-col gap-0.5 rounded-[10px] border border-border bg-card px-3.5 py-2.5">
    <Sub>{label}</Sub><strong className="text-2xl tabular-nums leading-tight">{children}</strong>
  </div>
)

function Valuation(p: Pieces) {
  const { vm } = p
  const nm = vm.verdict.kind === 'nm'
  return (
    <div className="flex min-w-0 flex-col gap-3.5">
      <div className="grid grid-cols-[repeat(3,minmax(0,1fr))] gap-3">
        <Tile label={vm.valueName}>{fmtUsd(vm.value)}</Tile>
        <Tile label="Price">{fmtUsd(vm.price)}</Tile>
        <Tile label="Margin of safety">{nm ? '–' : fmtSignedPct(vm.verdict.mos, 0)}</Tile>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <VerdictChip kind={vm.verdict.kind} className="px-3 py-1 text-base" />
        {p.heroControls}
      </div>
      {vm.sentence && <p className="m-0 text-sm text-muted-foreground">{vm.sentence}</p>}
      {p.freshness}
      {p.notesPanel}
      <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-3.5 min-[900px]:grid-cols-2">
        <div className="flex flex-col gap-3.5 min-[900px]:col-span-2">{p.resultsCol(<>{p.alerts}{p.story}{p.chart}</>)}</div>
        <div className="min-w-0">{p.valuation}</div>
        <div className="min-w-0">{p.reverse}</div>
        <div className="min-w-0 min-[900px]:col-span-2">{p.heatmap}</div>
        <div className="min-w-0 min-[900px]:col-span-2">{p.forecast}</div>
        <div className="min-w-0 min-[900px]:col-span-2">{p.earnings}</div>
        {!nm && <div className="min-[900px]:col-span-2"><McTeaser vm={vm} model={p.model} live={p.live} /></div>}
        {!nm && <div className="flex min-w-0 flex-col gap-3.5 min-[900px]:col-span-2">{p.snapshots}</div>}
      </div>
    </div>
  )
}

export function Workspace(p: Pieces) {
  const { search } = useLocation()
  const mobile = useMediaQuery(MOBILE)
  const view = viewOf(p.tab)
  const nm = p.vm.verdict.kind === 'nm'
  const main = view === 'val'
    ? (mobile
      ? <AssumptionsLayout vm={p.vm} panel={p.panel}><Valuation {...p} /></AssumptionsLayout>
      : (
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-3.5 min-[1100px]:grid-cols-[minmax(0,1fr)_340px]">
          <Valuation {...p} />
          <aside aria-label="Assumptions" className="min-w-0 min-[1100px]:sticky min-[1100px]:top-3 min-[1100px]:max-h-[calc(100dvh-1.5rem)] min-[1100px]:overflow-y-auto">
            {!nm && <div className="mb-3 [&_ul]:!grid-cols-1"><DriversStrip vm={p.vm} /></div>}
            {p.panel}
          </aside>
        </div>
      ))
    : <div className="flex min-w-0 flex-col gap-3.5">{p.heavyView}</div>
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 min-[1100px]:grid-cols-[176px_minmax(0,1fr)]">
      <nav aria-label="Valuation views" className="flex flex-col gap-3 min-[1100px]:sticky min-[1100px]:top-3">
        <div className="hidden rounded-[10px] border border-border bg-card px-3 py-2.5 min-[1100px]:block">
          <h1 className="m-0 text-xl font-semibold">{p.vm.ticker}</h1>
          <p className="m-0 text-xs leading-snug text-muted-foreground">{p.vm.name}<br />{p.vm.sector}</p>
          <dl className="m-0 mt-2.5 grid grid-cols-[auto_1fr] items-baseline gap-x-2 gap-y-1 border-t border-border pt-2.5 text-sm">
            <dt className="text-xs text-muted-foreground">Price</dt><dd className="m-0 text-right tabular-nums">{fmtUsd(p.vm.price)}</dd>
            <dt className="text-xs text-muted-foreground">{p.vm.valueName}</dt><dd className="m-0 text-right font-semibold tabular-nums">{fmtUsd(p.vm.value)}</dd>
            {!nm && <><dt className="text-xs text-muted-foreground">MoS</dt><dd className="m-0 text-right tabular-nums">{fmtSignedPct(p.vm.verdict.mos, 0)}</dd></>}
          </dl>
          <VerdictChip kind={p.vm.verdict.kind} className="mt-2.5 px-2 py-0.5 text-xs" />
        </div>
        <div className="flex gap-4 overflow-x-auto min-[1100px]:flex-col min-[1100px]:gap-3">
          {GROUPS.map(([group, items]) => (
            <div key={group} className="min-w-0">
              <h2 className="mb-1 hidden px-3 text-[.68rem] font-semibold uppercase tracking-widest text-muted-foreground min-[1100px]:block">{group}</h2>
              <ul className="m-0 flex list-none gap-1 p-0 min-[1100px]:flex-col">
                {items.map(([id, label, to]) => (
                  <li key={id}>
                    <Link to={{ pathname: `/c/${p.ticker}/${to}`, search }} aria-current={view === id ? 'page' : undefined}
                      className={cn('block whitespace-nowrap rounded-md border px-3 py-2 text-sm no-underline outline-ring focus-visible:outline-2',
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
