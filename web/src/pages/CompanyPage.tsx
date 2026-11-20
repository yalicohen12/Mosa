import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Link, Navigate, useLocation, useParams } from 'react-router-dom'
import { ApiError } from '../api/client'
import type { CompanyReady, CompanyRI } from '../api/types'
import { AssumptionPanel } from '../components/AssumptionPanel'
import { ReliabilityBanner, WarningsPanel } from '../components/Notes'
import { PriceValueChart } from '../components/PriceValueChart'
import { CompanyHeader, ForecastTable, ReverseDcfCard, ValuationSummary } from '../components/Results'
import { RIForecastTable, RIHeader, RIHistoryChart, RIPanel, RIReverseCard, RISummary } from '../components/RI'
import { SensitivityHeatmap } from '../components/SensitivityHeatmap'
import { Footer } from '../components/Shell'
import { TabPanel, Tabs, type TabDef } from '../components/Tabs'
import { clamp, RI_LIMITS } from '../bounds'
import { toNotes } from '../dataQuality'
import { useCompany, useDocTitle, useRISensitivity, useRIValuation, useSensitivity, useUrlSync, useValuation } from '../hooks'
import { remember } from '../recent'
import { useAssumptions, useRI } from '../store'
import { parseSearch } from '../urlstate'

// Heavy tabs load on demand (plan 07 4, #76); the default DCF tab stays in the route chunk.
const MonteCarloTab = lazy(() => import('../components/MonteCarlo').then((m) => ({ default: m.MonteCarloTab })))
const RelativeTab = lazy(() => import('../components/Relative').then((m) => ({ default: m.RelativeTab })))

const TAB_IDS = ['overview', 'dcf', 'mc', 'rel'] as const
type Tab = (typeof TAB_IDS)[number]
const DEFAULT_TAB: Tab = 'dcf'
const tabsFor = (ri: boolean): TabDef[] => [
  { id: 'overview', label: 'Overview' }, { id: 'dcf', label: ri ? 'Residual income' : 'DCF' }, { id: 'mc', label: 'Monte Carlo' }, { id: 'rel', label: 'Relative' },
]

const Loading = ({ what }: { what: string }) => <div className="state" role="status"><span className="spinner" aria-hidden="true" />Loading {what}…</div>

function CopyLink() {
  const [done, setDone] = useState(false)
  return (
    <button type="button" className="link copy" onClick={() => { navigator.clipboard?.writeText(window.location.href).then(() => { setDone(true); setTimeout(() => setDone(false), 2000) }, () => {}) }}>
      {done ? 'Link copied' : 'Copy link'}<span className="sr-only" role="status">{done ? 'Link copied to clipboard' : ''}</span>
    </button>
  )
}

export default function CompanyPage() {
  const { ticker = '', tab } = useParams()
  const T = ticker.toUpperCase()
  const co = useCompany(T)
  const ri = co.data?.status === 'ready' && co.data.model === 'ri'
  const tabs = tabsFor(ri)
  const active = TAB_IDS.find((t) => t === tab)
  const label = tabs.find((t) => t.id === (active ?? DEFAULT_TAB))?.label
  useDocTitle(co.data?.status === 'ready' ? `${T} ${label} · Mosa` : `${T} · Mosa`)
  useEffect(() => { if (co.data?.status === 'ready') remember(T) }, [co.data, T])
  if (tab && !active) return <Navigate to={`/c/${T}`} replace />
  return (
    <>
      <div className="shell">
        <nav className="topbar"><Link to="/">← Search</Link></nav>
        {co.isPending && <div className="state" role="status"><span className="spinner" aria-hidden="true" />Loading {T}… first load can take a few seconds.</div>}
        {co.error && <div className="state"><div className="banner critical" role="alert">
          {co.error instanceof ApiError && co.error.status === 404 ? `Unknown ticker ${T}.` : `Could not load ${T}: ${co.error.message}`}
        </div><button onClick={() => co.refetch()}>Retry</button></div>}
        {co.data?.status === 'unsupported' && <div className="state"><h1>{co.data.name} ({T})</h1><div className="banner warn">Not supported yet: {co.data.reason}</div></div>}
        {co.data?.status === 'ready' && (co.data.model === 'ri'
          ? <RICompany company={co.data} tab={active ?? DEFAULT_TAB} tabs={tabs} />
          : <ReadyCompany company={co.data} tab={active ?? DEFAULT_TAB} tabs={tabs} />)}
      </div>
      <Footer />
    </>
  )
}

function ReadyCompany({ company, tab, tabs }: { company: CompanyReady; tab: Tab; tabs: TabDef[] }) {
  const { search } = useLocation()
  const { init, ticker, defaults, assumptions, origin, set } = useAssumptions()
  // the URL is read once per company load; later edits flow store -> URL, not back
  useEffect(() => { init(company.ticker, company.default_assumptions, parseSearch(search)) }, [company]) // eslint-disable-line react-hooks/exhaustive-deps
  const live = ticker === company.ticker && defaults === company.default_assumptions ? assumptions : null
  useUrlSync(origin, live, defaults?.[origin])
  const val = useValuation(company.ticker, live)
  const sens = useSensitivity(company.ticker, tab === 'dcf' ? live : null)
  const errs = val.error instanceof ApiError ? val.error.fieldErrors() : val.error ? { _: val.error.message } : {}
  const notes = useMemo(() => toNotes(company.data_quality, val.data?.warnings), [company.data_quality, val.data?.warnings])

  const pick = (x: number, y: number, xp: string, yp: string) => {
    if (xp !== 'wacc' || yp !== 'terminal_growth') return
    const L = company.limits
    set('wacc_override', clamp(x, L.wacc_override ?? [0.03, 0.25]))
    set('terminal_growth', clamp(y, L.terminal_growth ?? [-0.02, 0.06]))
  }

  return (
    <main>
      <CompanyHeader company={company} result={val.data} notes={notes} />
      <ReliabilityBanner reliability={company.reliability} />
      <WarningsPanel notes={notes} />
      <Tabs base={`/c/${company.ticker}`} tabs={tabs} active={tab} extra={<CopyLink />} />
      <TabPanel active={tab}>
        {tab === 'overview' && (
          <div className="stack">
            <PriceValueChart company={company} live={val.data?.value_per_share} />
          </div>
        )}
        <Suspense fallback={<Loading what="tab" />}>
          {tab === 'rel' && <RelativeTab company={company} />}
          {tab === 'mc' && live && <MonteCarloTab ticker={company.ticker} />}
        </Suspense>
        {tab === 'dcf' && (
          <div className="dcf">
            <AssumptionPanel company={company} result={val.data} errors={errs} />
            <div className={`results ${val.stale ? 'stale' : ''}`} aria-busy={val.stale}>
              {val.error && <div className="banner critical" role="alert">Input rejected, showing last valid result. {errs._ ?? Object.entries(errs).map(([k, m]) => `${k}: ${m}`).join('; ')}</div>}
              <PriceValueChart company={company} live={val.data?.value_per_share} />
              {!val.data && !val.error && <div className="state"><span className="spinner" aria-hidden="true" />Computing…</div>}
              {val.data && <>
                <ValuationSummary r={val.data} />
                <ForecastTable r={val.data} company={company} />
                <ReverseDcfCard r={val.data} />
              </>}
              <SensitivityHeatmap grid={sens.data} stale={sens.stale} onPick={pick} />
              {sens.error && <div className="banner warn" role="alert">Sensitivity unavailable for these inputs.</div>}
            </div>
          </div>
        )}
      </TabPanel>
    </main>
  )
}

function RICompany({ company, tab, tabs }: { company: CompanyRI; tab: Tab; tabs: TabDef[] }) {
  const { search } = useLocation()
  const { init, ticker, defaults, assumptions, origin, set } = useRI()
  useEffect(() => { init(company.ticker, company.default_assumptions, parseSearch(search)) }, [company]) // eslint-disable-line react-hooks/exhaustive-deps
  const live = ticker === company.ticker && defaults === company.default_assumptions ? assumptions : null
  useUrlSync(origin, live, defaults?.[origin])
  const val = useRIValuation(company.ticker, live)
  const sens = useRISensitivity(company.ticker, tab === 'dcf' ? live : null)
  const errs = val.error instanceof ApiError ? val.error.fieldErrors() : val.error ? { _: val.error.message } : {}
  const notes = useMemo(() => toNotes(company.data_quality), [company.data_quality])
  const pick = (x: number, y: number, xp: string, yp: string) => {
    if (xp !== 'cost_of_equity' || yp !== 'roe_end') return
    set('cost_of_equity', clamp(x, RI_LIMITS.cost_of_equity))
    set('roe_end', clamp(y, RI_LIMITS.roe_end))
  }
  return (
    <main>
      <RIHeader company={company} result={val.data} notes={notes} />
      <ReliabilityBanner reliability={company.reliability} />
      <WarningsPanel notes={notes} />
      <Tabs base={`/c/${company.ticker}`} tabs={tabs} active={tab} extra={<CopyLink />} />
      <TabPanel active={tab}>
        {tab === 'overview' && <div className="stack"><PriceValueChart company={company} live={val.data?.value_per_share} label="RI" /><RIHistoryChart company={company} /></div>}
        <Suspense fallback={<Loading what="tab" />}>
          {tab === 'rel' && <RelativeTab company={company} />}
          {tab === 'mc' && live && <MonteCarloTab ticker={company.ticker} model="ri" />}
        </Suspense>
        {tab === 'dcf' && (
          <div className="dcf">
            <RIPanel company={company} errors={errs} />
            <div className={`results ${val.stale ? 'stale' : ''}`} aria-busy={val.stale}>
              {val.error && <div className="banner critical" role="alert">Input rejected, showing last valid result. {errs._ ?? Object.entries(errs).map(([k, m]) => `${k}: ${m}`).join('; ')}</div>}
              <PriceValueChart company={company} live={val.data?.value_per_share} label="RI" />
              <RIHistoryChart company={company} />
              {!val.data && !val.error && <div className="state"><span className="spinner" aria-hidden="true" />Computing…</div>}
              {val.data && live && <>
                <RISummary r={val.data} price={company.price} />
                <RIForecastTable r={val.data} />
                <RIReverseCard r={val.data} a={live} price={company.price} />
              </>}
              <SensitivityHeatmap grid={sens.data} stale={sens.stale} onPick={pick} />
              {sens.error && <div className="banner warn" role="alert">Sensitivity unavailable for these inputs.</div>}
            </div>
          </div>
        )}
      </TabPanel>
    </main>
  )
}
