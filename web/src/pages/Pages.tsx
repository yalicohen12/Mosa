import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError } from '../api/client'
import type { CompanyReady, CompanyRI } from '../api/types'
import { AssumptionPanel } from '../components/AssumptionPanel'
import { PriceValueChart } from '../components/PriceValueChart'
import { CompanyHeader, ForecastTable, ReverseDcfCard, ValuationSummary } from '../components/Results'
import { RelativeTab } from '../components/Relative'
import { MonteCarloTab } from '../components/MonteCarlo'
import { SensitivityHeatmap } from '../components/SensitivityHeatmap'
import { RIForecastTable, RIHeader, RIHistoryChart, RIPanel, RIReverseCard, RISummary } from '../components/RI'
import { useCompany, useRISensitivity, useRIValuation, useSensitivity, useTickerSearch, useValuation } from '../hooks'
import { clamp, RI_LIMITS } from '../bounds'
import { useAssumptions, useRI } from '../store'

const RECENT = 'recent-tickers'
const recent = (): string[] => { try { return JSON.parse(localStorage.getItem(RECENT) ?? '[]') } catch { return [] } }
const remember = (t: string) => { try { localStorage.setItem(RECENT, JSON.stringify([t, ...recent().filter((x) => x !== t)].slice(0, 8))) } catch { /* storage unavailable */ } }

export function SearchPage() {
  const [q, setQ] = useState('')
  const nav = useNavigate()
  const { data, isFetching, error } = useTickerSearch(q)
  const rec = recent()
  return (
    <main className="search-page">
      <h1>Mosa <small>margin of safety</small></h1>
      <p className="muted">Search a US-listed ticker or company name.</p>
      <form onSubmit={(e) => { e.preventDefault(); const t = data?.[0]?.ticker ?? q.trim().toUpperCase(); if (t) nav(`/c/${t}`) }}>
        <input autoFocus type="search" aria-label="Search ticker or company" placeholder="AAPL, Apple…" value={q} onChange={(e) => setQ(e.target.value)} />
      </form>
      {error && <div className="banner critical" role="alert">Search failed: {error.message}</div>}
      {q.trim() && <ul className="hits" aria-busy={isFetching}>
        {data?.map((h) => <li key={h.ticker}><Link to={`/c/${h.ticker}`}><strong>{h.ticker}</strong> <span className="muted">{h.name}</span></Link></li>)}
        {data?.length === 0 && !isFetching && <li className="muted">No matches</li>}
      </ul>}
      {!q.trim() && rec.length > 0 && <div className="recent"><span className="muted">Recent</span>{rec.map((t) => <Link key={t} className="chip" to={`/c/${t}`}>{t}</Link>)}</div>}
    </main>
  )
}

type Tab = 'overview' | 'dcf' | 'mc' | 'rel'

export function CompanyPage() {
  const { ticker = '' } = useParams()
  const T = ticker.toUpperCase()
  const co = useCompany(T)
  useEffect(() => { if (co.data?.status === 'ready') remember(T) }, [co.data, T])
  return (
    <div className="shell">
      <nav className="topbar"><Link to="/">← Search</Link></nav>
      {co.isPending && <div className="state" role="status"><span className="spinner" aria-hidden="true" />Loading {T}… first load can take a few seconds.</div>}
      {co.error && <div className="state"><div className="banner critical" role="alert">
        {co.error instanceof ApiError && co.error.status === 404 ? `Unknown ticker ${T}.` : `Could not load ${T}: ${co.error.message}`}
      </div><button onClick={() => co.refetch()}>Retry</button></div>}
      {co.data?.status === 'unsupported' && <div className="state"><h1>{co.data.name} ({T})</h1><div className="banner warn">Not supported yet: {co.data.reason}</div></div>}
      {co.data?.status === 'ready' && (co.data.model === 'ri' ? <RICompany company={co.data} /> : <ReadyCompany company={co.data} />)}
    </div>
  )
}

function DataQuality({ company }: { company: CompanyReady | CompanyRI }) {
  const dq = company.data_quality
  if (!dq.length) return null
  const worst = dq.some((d) => d.severity === 'critical') ? 'critical' : dq.some((d) => d.severity === 'warn') ? 'warn' : 'info'
  return (
    <details className={`banner ${worst}`}>
      <summary>Data quality: {dq.length} note{dq.length > 1 ? 's' : ''} ({worst})</summary>
      <ul>{dq.map((d, i) => <li key={i}><strong>{d.field}</strong> [{d.severity}] {d.msg}</li>)}</ul>
    </details>
  )
}

function RICompany({ company }: { company: CompanyRI }) {
  const [tab, setTab] = useState<Tab>('dcf')
  const { init, ticker, defaults, assumptions, set } = useRI()
  useEffect(() => { init(company.ticker, company.default_assumptions) }, [company, init])
  const live = ticker === company.ticker && defaults === company.default_assumptions ? assumptions : null
  const val = useRIValuation(company.ticker, live)
  const sens = useRISensitivity(company.ticker, tab === 'dcf' ? live : null)
  const errs = val.error instanceof ApiError ? val.error.fieldErrors() : val.error ? { _: val.error.message } : {}
  const pick = (x: number, y: number, xp: string, yp: string) => {
    if (xp !== 'cost_of_equity' || yp !== 'roe_end') return
    set('cost_of_equity', clamp(x, RI_LIMITS.cost_of_equity))
    set('roe_end', clamp(y, RI_LIMITS.roe_end))
  }
  return (
    <>
      <RIHeader company={company} result={val.data} />
      <DataQuality company={company} />
      <div className="tabs" role="tablist">
        {([['overview', 'Overview'], ['dcf', 'Residual income'], ['mc', 'Monte Carlo'], ['rel', 'Relative']] as [Tab, string][]).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{l}</button>
        ))}
        <button role="tab" disabled title="Coming in a later phase">Financials</button>
      </div>
      {tab === 'overview' && <div className="stack"><PriceValueChart company={company} live={val.data?.value_per_share} label="RI" /><RIHistoryChart company={company} /></div>}
      {tab === 'rel' && <RelativeTab company={company} />}
      {tab === 'mc' && live && <MonteCarloTab ticker={company.ticker} model="ri" />}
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
    </>
  )
}

function ReadyCompany({ company }: { company: CompanyReady }) {
  const [tab, setTab] = useState<Tab>('dcf')
  const { init, ticker, defaults, assumptions, set } = useAssumptions()
  useEffect(() => { init(company.ticker, company.default_assumptions) }, [company, init])
  const live = ticker === company.ticker && defaults === company.default_assumptions ? assumptions : null
  const val = useValuation(company.ticker, live)
  const sens = useSensitivity(company.ticker, tab === 'dcf' ? live : null)
  const errs = val.error instanceof ApiError ? val.error.fieldErrors() : val.error ? { _: val.error.message } : {}
  const worst = company.data_quality.some((d) => d.severity === 'critical') ? 'critical' : company.data_quality.some((d) => d.severity === 'warn') ? 'warn' : 'info'

  const pick = (x: number, y: number, xp: string, yp: string) => {
    if (xp !== 'wacc' || yp !== 'terminal_growth') return
    const L = company.limits
    set('wacc_override', clamp(x, L.wacc_override ?? [0.03, 0.25]))
    set('terminal_growth', clamp(y, L.terminal_growth ?? [-0.02, 0.06]))
  }

  return (
    <>
      <CompanyHeader company={company} result={val.data} />
      {company.data_quality.length > 0 && (
        <details className={`banner ${worst}`}>
          <summary>Data quality: {company.data_quality.length} note{company.data_quality.length > 1 ? 's' : ''} ({worst})</summary>
          <ul>{company.data_quality.map((d, i) => <li key={i}><strong>{d.field}</strong> [{d.severity}] {d.msg}</li>)}</ul>
        </details>
      )}
      <div className="tabs" role="tablist">
        {([['overview', 'Overview'], ['dcf', 'DCF'], ['mc', 'Monte Carlo'], ['rel', 'Relative']] as [Tab, string][]).map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{l}</button>
        ))}
        {['Financials'].map((l) => <button key={l} role="tab" disabled title="Coming in a later phase">{l}</button>)}
      </div>
      {tab === 'overview' && (
        <div className="stack">
          <PriceValueChart company={company} live={val.data?.value_per_share} />
        </div>
      )}
      {tab === 'rel' && <RelativeTab company={company} />}
      {tab === 'mc' && live && <MonteCarloTab ticker={company.ticker} />}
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
    </>
  )
}
