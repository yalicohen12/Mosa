import { lazy, Suspense, useCallback, useEffect, useMemo } from 'react'
import { Link, Navigate, useLocation, useParams } from 'react-router-dom'
import type { Scenario } from '../api/types'
import { ApiError } from '../api/client'
import { EarningsPowerCard } from '../components/EarningsPower'
import { RoicCard } from '../components/RoicCard'
import { JournalCard } from '../components/Journal'
import type { CompanyReady, CompanyRI } from '../api/types'
import { AssumptionPanel } from '../components/AssumptionPanel'
import { ReliabilityBanner, WarningsPanel } from '../components/Notes'
import { ImpliedStory } from '../components/ImpliedStory'
import { gridEstimate } from '../estimate'
import { PriceValueChart } from '../components/PriceValueChart'
import { CompanyHeader, ForecastTable, ReverseDcfCard, ValuationSummary } from '../components/Results'
import { RIForecastTable, RIHeader, RIHistoryChart, RIPanel, RIReverseCard, RISummary } from '../components/RI'
import { SensitivityHeatmap } from '../components/SensitivityHeatmap'
import { Footer } from '../components/Shell'
import { Tabs, type TabDef } from '../components/Tabs'
import { ResultsCol } from '../components/Bits'
import { AssumptionsLayout } from '../components/AssumptionsLayout'
import { ScenarioChips, ScenarioStatus } from '../components/ScenarioStatus'
import { SavedScenariosCard } from '../components/SavedScenarios'
import { WatchButton } from '../components/Watchlist'
import { SnapshotsCard } from '../components/Snapshots'
import { ValuationFileCard } from '../components/ValuationFile'
import { StickyVerdictBar, SummaryTab, VerdictHero } from '../components/Summary'
import { Loading } from '../components/Loading'
import { CompanyLoadError, ComputeErrorAlert } from '../components/ErrorAlert'
import { isInputError } from '../errors'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { NotifyHost, notify } from '@/lib/notify'
import { clamp, RI_LIMITS } from '../bounds'
import { toNotes } from '../dataQuality'
import { useCompany, useDocTitle, useRISensitivity, useRIValuation, useSensitivity, useValuation } from '../hooks'
import { remember } from '../recent'
import { FreshnessStrip } from '../components/Freshness'
import { fmtUsd } from '../format'
import { useAssumptions, useRI, type ScenarioName } from '../store'
import { useCompanyKeys } from '../useCompanyKeys'
import { buildVM, DEFAULT_TAB, fcffDrivers, fcffImplied, resolveTab, riDrivers, riImplied, settledText, type Tab } from '../summary'
import { useAnnounce } from '../announce'
import { type Origin, type UrlInit } from '../urlstate'
import { checkFcffUrl, checkRiUrl } from '../urlCheck'
import { useThresholds } from '../verdictConfig'
import { useCompanyUrl } from '../useCompanyUrl'

// Heavy tabs load on demand (plan 07 4, #76); the default DCF tab stays in the route chunk.
const MonteCarloTab = lazy(() => import('../components/MonteCarlo').then((m) => ({ default: m.MonteCarloTab })))
const RelativeTab = lazy(() => import('../components/Relative').then((m) => ({ default: m.RelativeTab })))
const FinancialsTab = lazy(() => import('../components/Financials').then((m) => ({ default: m.FinancialsTab })))
const QualityTab = lazy(() => import('../components/Quality').then((m) => ({ default: m.QualityTab })))

const NO_ERRORS: Record<string, string> = {}
/** Below-the-fold result tables skip layout and paint until scrolled near (#77); the intrinsic size keeps the scrollbar stable. */
const BELOW_FOLD = '[content-visibility:auto] [contain-intrinsic-size:auto_420px]'

const tabsFor = (ri: boolean): TabDef[] => [
  { id: 'summary', label: 'Summary' }, { id: 'overview', label: 'Overview' }, { id: 'dcf', label: ri ? 'Residual income' : 'DCF' }, { id: 'mc', label: 'Monte Carlo' }, { id: 'rel', label: 'Relative' },
  { id: 'financials', label: 'Financials' },
  // Altman / Beneish / Piotroski are fitted on industrial companies; meaningless for banks and insurers
  ...(ri ? [] : [{ id: 'quality', label: 'Quality' } satisfies TabDef]),
]

const CopyLink = () => (
  <Button variant="link" className="whitespace-nowrap" onClick={() => { navigator.clipboard?.writeText(window.location.href).then(() => notify('Link copied', { kind: 'success' }), () => notify('Could not copy the link', { kind: 'error' })) }}>
    Copy link
  </Button>
)

/** Scenario switch + "modified" status, shown in the Summary hero (the other tabs keep them in the header). */
interface ScenarioStore { scenario: ScenarioName; origin: Origin; prev: unknown; undo: () => void; reset: () => void; applyScenario: (s: Origin) => void }
const HeroControls = ({ store, sv }: { store: ScenarioStore; sv: Record<Scenario, number> }) => (
  <>
    <ScenarioChips scenario={store.scenario} values={sv} fmt={(n) => fmtUsd(n, 0)} onPick={store.applyScenario} />
    <ScenarioStatus scenario={store.scenario} origin={store.origin} canUndo={!!store.prev} onUndo={store.undo} onResetScenario={store.reset} />
  </>
)

export default function CompanyPage() {
  const { ticker = '', tab } = useParams()
  const T = ticker.toUpperCase()
  const co = useCompany(T)
  const ri = co.data?.status === 'ready' && co.data.model === 'ri'
  const tabs = tabsFor(ri)
  const { search } = useLocation()
  const { active, redirect } = resolveTab(tab)
  const label = tabs.find((t) => t.id === active)?.label
  useDocTitle(co.data?.status === 'ready' ? `${T} ${label} · Mosa` : `${T} · Mosa`)
  useEffect(() => { if (co.data?.status === 'ready') remember(T) }, [co.data, T])
  if (redirect) return <Navigate to={{ pathname: `/c/${T}/${DEFAULT_TAB}`, search }} replace />
  return (
    <>
      <div className="mx-auto max-w-[1500px] p-4">
        <nav className="mb-2"><Link className="text-primary" to="/">← Search</Link></nav>
        {co.isPending && <Loading skeleton="page">Loading {T}… first load can take a few seconds.</Loading>}
        {co.error && <CompanyLoadError error={co.error} ticker={T} onRetry={() => { void co.refetch() }} />}
        {co.data?.status === 'unsupported' && <div className="flex flex-col items-center gap-4 px-4 py-12 text-center"><h1 className="text-2xl font-semibold">{co.data.name} ({T})</h1><Alert variant="warn">Not supported yet: {co.data.reason}</Alert></div>}
        {co.data?.status === 'ready' && (co.data.model === 'ri'
          ? <RICompany company={co.data} tab={active} tabs={tabs} />
          : <ReadyCompany company={co.data} tab={active} tabs={tabs} />)}
      </div>
      <Footer />
      <NotifyHost />
    </>
  )
}

function ReadyCompany({ company, tab, tabs }: { company: CompanyReady; tab: Tab; tabs: TabDef[] }) {
  const store = useAssumptions()
  useThresholds() // re-render the verdict and band colours when the user changes the thresholds (#112)
  const { init, ticker, defaults, assumptions, origin, set } = store
  useCompanyKeys(company.ticker, store.applyScenario)
  const live = ticker === company.ticker && defaults === company.default_assumptions ? assumptions : null
  const check = useCallback((u: UrlInit | null) => checkFcffUrl(u, company.default_assumptions, company.limits), [company])
  useCompanyUrl({ ticker: company.ticker, defaults: company.default_assumptions, check, init, fromUrl: store.fromUrl, origin, live, base: defaults?.[origin] })
  const val = useValuation(company.ticker, live)
  const sens = useSensitivity(company.ticker, tab === 'dcf' ? live : null)
  // stable between results, so the memoised panel rows and cards skip drag frames (#77); highlights only for rejected inputs
  const errs = useMemo(() => (val.error instanceof ApiError && val.error.isInput ? val.error.fieldErrors() : NO_ERRORS), [val.error])
  const notes = useMemo(() => toNotes(company.data_quality, val.data?.warnings), [company.data_quality, val.data?.warnings])

  const vm = buildVM(company, store.scenario, { value: val.data?.value_per_share, reverse: fcffImplied(val.data?.reverse) }, fcffDrivers(live, val.data?.wacc, company.default_provenance))
  // one polite read-out once the value has settled after a change; drag frames and stale results are silent (#80)
  useAnnounce(val.data && !val.stale ? settledText(vm) : null)
  const summary = tab === 'summary'

  const pick = useCallback((x: number, y: number, xp: string, yp: string) => {
    if (xp !== 'wacc' || yp !== 'terminal_growth') return
    const L = company.limits
    set('wacc_override', clamp(x, L.wacc_override ?? [0.03, 0.25]))
    set('terminal_growth', clamp(y, L.terminal_growth ?? [-0.02, 0.06]))
  }, [company.limits, set])

  return (
    <main>
      <StickyVerdictBar key={tab} vm={vm} />
      {summary
        ? <VerdictHero vm={vm} notes={notes} controls={<HeroControls store={store} sv={company.scenario_values} />} />
        : <><CompanyHeader company={company} result={val.data} notes={notes} invalid={isInputError(val.error)} estimate={val.stale ? gridEstimate(sens.data, sens.inputs, live) : null} /><ReliabilityBanner reliability={company.reliability} /><WarningsPanel notes={notes} /></>}
      <FreshnessStrip company={company} />
      <Tabs base={`/c/${company.ticker}`} tabs={tabs} active={tab} extra={<><WatchButton ticker={company.ticker} /><CopyLink /></>}>
        {summary && <SummaryTab vm={vm} notes={notes} model="fcff" live={live} snapshots={<><SavedScenariosCard ticker={company.ticker} assumptions={live} onLoad={useAssumptions.getState().load} /><SnapshotsCard ticker={company.ticker} assumptions={live} /><JournalCard ticker={company.ticker} value={val.data?.value_per_share ?? null} /><ValuationFileCard ticker={company.ticker} model="fcff" assumptions={live} onLoad={useAssumptions.getState().load} /></>} chart={<PriceValueChart company={company} live={val.data?.value_per_share} label={vm.valueName} />} />}
        {tab === 'overview' && (
          <div className="flex flex-col gap-3.5">
            <PriceValueChart company={company} live={val.data?.value_per_share} label={vm.valueName} />
            <ImpliedStory r={val.data} history={company.history} />
            <EarningsPowerCard result={val.data} />
            <RoicCard ticker={company.ticker} assumptions={live} />
          </div>
        )}
        <Suspense fallback={<Loading skeleton="tab">Loading tab…</Loading>}>
          {tab === 'rel' && <RelativeTab company={company} />}
          {tab === 'financials' && <FinancialsTab ticker={company.ticker} />}
          {tab === 'quality' && <QualityTab ticker={company.ticker} />}
          {tab === 'mc' && live && <MonteCarloTab ticker={company.ticker} name={company.name} priceDate={company.as_of} vm={vm} />}
        </Suspense>
        {tab === 'dcf' && (
          <AssumptionsLayout vm={vm} panel={<AssumptionPanel company={company} result={val.data} errors={errs} />}>
            <ResultsCol stale={val.stale}>
              {val.error && <ComputeErrorAlert error={val.error} hasLast={!!val.data} onRetry={val.retry} />}
              <ImpliedStory r={val.data} history={company.history} />
              <PriceValueChart company={company} live={val.data?.value_per_share} label={vm.valueName} />
              {!val.data && !val.error && <Loading skeleton="results">Computing…</Loading>}
              {val.data && <>
                <ValuationSummary r={val.data} />
                <div className={BELOW_FOLD}><ForecastTable r={val.data} company={company} /></div>
                <div className={BELOW_FOLD}><ReverseDcfCard r={val.data} /></div>
              </>}
              <SensitivityHeatmap grid={sens.data} stale={sens.stale} error={sens.error} onPick={pick} />
              {sens.error && <Alert variant="warn">Sensitivity unavailable for these inputs.</Alert>}
            </ResultsCol>
          </AssumptionsLayout>
        )}
      </Tabs>
    </main>
  )
}

function RICompany({ company, tab, tabs }: { company: CompanyRI; tab: Tab; tabs: TabDef[] }) {
  const store = useRI()
  useThresholds() // re-render the verdict and band colours when the user changes the thresholds (#112)
  const { init, ticker, defaults, assumptions, origin, set } = store
  useCompanyKeys(company.ticker, store.applyScenario)
  const live = ticker === company.ticker && defaults === company.default_assumptions ? assumptions : null
  const check = useCallback((u: UrlInit | null) => checkRiUrl(u, company.default_assumptions), [company])
  useCompanyUrl({ ticker: company.ticker, defaults: company.default_assumptions, check, init, fromUrl: store.fromUrl, origin, live, base: defaults?.[origin] })
  const val = useRIValuation(company.ticker, live)
  const sens = useRISensitivity(company.ticker, tab === 'dcf' ? live : null)
  const errs = useMemo(() => (val.error instanceof ApiError && val.error.isInput ? val.error.fieldErrors() : NO_ERRORS), [val.error])
  const notes = useMemo(() => toNotes(company.data_quality), [company.data_quality])
  const vm = buildVM(company, store.scenario, { value: val.data?.value_per_share, reverse: riImplied(val.data?.reverse) }, riDrivers(live, company.default_provenance))
  useAnnounce(val.data && !val.stale ? settledText(vm) : null)
  const summary = tab === 'summary'
  const pick = useCallback((x: number, y: number, xp: string, yp: string) => {
    if (xp !== 'cost_of_equity' || yp !== 'roe_end') return
    set('cost_of_equity', clamp(x, RI_LIMITS.cost_of_equity))
    set('roe_end', clamp(y, RI_LIMITS.roe_end))
  }, [set])
  return (
    <main>
      <StickyVerdictBar key={tab} vm={vm} />
      {summary
        ? <VerdictHero vm={vm} notes={notes} controls={<HeroControls store={store} sv={company.scenario_values} />} />
        : <><RIHeader company={company} result={val.data} notes={notes} invalid={isInputError(val.error)} /><ReliabilityBanner reliability={company.reliability} /><WarningsPanel notes={notes} /></>}
      <FreshnessStrip company={company} />
      <Tabs base={`/c/${company.ticker}`} tabs={tabs} active={tab} extra={<><WatchButton ticker={company.ticker} /><CopyLink /></>}>
        {summary && <SummaryTab vm={vm} notes={notes} model="ri" live={live} snapshots={<><SavedScenariosCard ticker={company.ticker} assumptions={live} onLoad={useRI.getState().load} /><SnapshotsCard ticker={company.ticker} assumptions={live} /><JournalCard ticker={company.ticker} value={val.data?.value_per_share ?? null} /><ValuationFileCard ticker={company.ticker} model="ri" assumptions={live} onLoad={useRI.getState().load} /></>} chart={<PriceValueChart company={company} live={val.data?.value_per_share} label={vm.valueName} />} />}
        {tab === 'overview' && <div className="flex flex-col gap-3.5"><PriceValueChart company={company} live={val.data?.value_per_share} label={vm.valueName} /><RIHistoryChart company={company} /></div>}
        <Suspense fallback={<Loading skeleton="tab">Loading tab…</Loading>}>
          {tab === 'rel' && <RelativeTab company={company} />}
          {tab === 'financials' && <FinancialsTab ticker={company.ticker} />}
          {tab === 'mc' && live && <MonteCarloTab ticker={company.ticker} model="ri" name={company.name} priceDate={company.as_of} vm={vm} />}
        </Suspense>
        {tab === 'dcf' && (
          <AssumptionsLayout vm={vm} panel={<RIPanel company={company} errors={errs} />}>
            <ResultsCol stale={val.stale}>
              {val.error && <ComputeErrorAlert error={val.error} hasLast={!!val.data} onRetry={val.retry} />}
              <PriceValueChart company={company} live={val.data?.value_per_share} label={vm.valueName} />
              <RIHistoryChart company={company} />
              {!val.data && !val.error && <Loading>Computing…</Loading>}
              {val.data && live && <>
                <RISummary r={val.data} price={company.price} />
                <RIForecastTable r={val.data} />
                <RIReverseCard r={val.data} a={live} price={company.price} />
              </>}
              <SensitivityHeatmap grid={sens.data} stale={sens.stale} error={sens.error} onPick={pick} />
              {sens.error && <Alert variant="warn">Sensitivity unavailable for these inputs.</Alert>}
            </ResultsCol>
          </AssumptionsLayout>
        )}
      </Tabs>
    </main>
  )
}
