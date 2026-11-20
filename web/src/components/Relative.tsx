import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { ApiError, putPeers } from '../api/client'
import type { AnyReady, HistStats, MultipleKey, RelativeReady } from '../api/types'
import { fmtBig, fmtSignedPct, fmtUsd, fmtX, upsideClass } from '../format'
import { useRelative } from '../hooks'
import { CHART_MULT, CORE, fieldRows, FIN_MULT, MULT, multsFor, pctileText } from '../relative'
import { useChartTheme, useEChart } from '../theme'

const LBL = Object.fromEntries(MULT) as Record<MultipleKey, string>
const TICKER_RE = /^[A-Z][A-Z0-9.-]{0,9}$/
const MAX_PEERS = 15
const NM = <span className="nm" title="Not meaningful: non-positive denominator, or too few values">n/m</span>
const x = (v: number | null | undefined) => (v == null ? NM : fmtX(v))

export function RelativeTab({ company }: { company: AnyReady }) {
  const [w, setW] = useState(0.5)
  const q = useRelative(company.ticker, w)
  const d = q.data
  const ri = company.model === 'ri'
  return (
    <div className="stack">
      {q.isPending && <div className="state" role="status"><span className="spinner" aria-hidden="true" />Loading peers and multiples for {company.ticker}… the first load of a ticker takes about 10 seconds.</div>}
      {q.error && <div className="state"><div className="banner critical" role="alert">Could not load relative valuation: {q.error.message}</div><button onClick={() => q.refetch()}>Retry</button></div>}
      {d?.status === 'unsupported' && <div className="banner warn">Relative valuation not available: {d.reason}</div>}
      {d?.status === 'ready' && d.ticker === company.ticker && (
        <div className={`stack ${q.stale ? 'stale' : ''}`} aria-busy={q.stale}>
          <div className="rel-top">
            <BlendCard r={d} w={w} setW={setW} ri={ri} />
            <FootballField r={d} ri={ri} />
          </div>
          <MultiplesTable r={d} company={company} ri={ri} />
          <HistoryCharts r={d} ri={ri} />
          <PeersPanel r={d} ticker={company.ticker} fetching={q.isFetching} ri={ri} />
          <p className="muted rel-caveat">
            Caveats: peer sets are rough (industry lists padded by sector, picked by size) so edit them; own-history multiples use restated
            financials; EV excludes operating leases (ADR 011, consistent with US-GAAP EBITDA/EBIT after lease cost), unlike the DCF bridge.
          </p>
        </div>
      )}
    </div>
  )
}

function BlendCard({ r, w, setW, ri }: { r: RelativeReady; w: number; setW: (n: number) => void; ri?: boolean }) {
  const b = r.blended
  const up = b ? b.mid / r.price - 1 : null
  const used = b?.dcf_weight
  return (
    <section className="card blend">
      <h3>DCF + multiples mix</h3>
      <div className="blend-big">
        <strong className="big">{fmtUsd(b?.mid)}</strong>
        <span className={upsideClass(up)}>{fmtSignedPct(up)} vs {fmtUsd(r.price)}</span>
      </div>
      <div className="muted">Range {fmtUsd(b?.low, 0)} – {fmtUsd(b?.high, 0)}</div>
      <label className="blend-w" htmlFor="dcfw">
        <span>DCF weight <strong>{Math.round(w * 100)}%</strong> · relative {Math.round((1 - w) * 100)}%</span>
        <input id="dcfw" type="range" min={0} max={1} step={0.05} value={w} onChange={(e) => setW(+e.target.value)} />
      </label>
      {used != null && used !== w && <div className="muted">Weight used: {Math.round(used * 100)}% (the other side is unavailable).</div>}
      <dl className="blend-rule">
        <dt>Rule</dt>
        <dd>Mix = w × {ri ? 'residual income' : 'DCF'} + (1 − w) × relative, applied to bear / base / bull (low / mid / high).</dd>
        <dt>Relative feeds on</dt>
        <dd>Median of peer-implied values over the usable profit multiples ({(r.relative_value?.basis ?? CORE).map((k) => LBL[k]).join(', ') || 'none'}). {ri ? 'Financials use P/E, P/B and P/TBV only.' : 'P/B, P/S and EV/Sales are shown but excluded because they ignore margins.'}</dd>
        <dt>{ri ? 'Residual income' : 'DCF'}</dt>
        <dd>{r.dcf ? `${fmtUsd(r.dcf.low, 0)} / ${fmtUsd(r.dcf.mid, 0)} / ${fmtUsd(r.dcf.high, 0)}` : 'unavailable'}; relative {r.relative_value ? `${fmtUsd(r.relative_value.low, 0)} / ${fmtUsd(r.relative_value.mid, 0)} / ${fmtUsd(r.relative_value.high, 0)}` : 'unavailable'}.</dd>
      </dl>
    </section>
  )
}

function FootballField({ r, ri }: { r: RelativeReady; ri: boolean }) {
  const t = useChartTheme()
  const rows = useMemo(() => fieldRows(r.football_field.bars, multsFor(ri)), [r.football_field.bars, ri])
  const bl = r.blended?.mid
  const color = { dcf: t.accent, peer: t['chart-line'], history: t.warn, range52w: t.muted, blend: t.text }
  const option = useMemo(() => {
    const cats = rows.map((q) => (q.bar ? q.label : `${q.label}  n/m`))
    const lines: object[] = [{ xAxis: r.price, label: { formatter: `Price ${fmtUsd(r.price, 0)}`, position: 'start', offset: [0, -14], color: t.text, fontSize: 11 }, lineStyle: { color: t.text, type: 'solid', width: 1.5 } }]
    if (bl != null) lines.push({ xAxis: bl, label: { formatter: `Mix ${fmtUsd(bl, 0)}`, position: 'start', color: t.text, fontSize: 11 }, lineStyle: { color: t.text, type: 'dashed', width: 1.5 } })
    return {
      animation: false,
      grid: { left: 150, right: 24, top: 40, bottom: 28 },
      tooltip: {
        trigger: 'item',
        formatter: (p: { dataIndex: number }) => {
          const q = rows[p.dataIndex]
          return q.bar ? `<strong>${q.label}</strong><br/>Low ${fmtUsd(q.bar.low)}<br/>Mid ${fmtUsd(q.bar.mid)}<br/>High ${fmtUsd(q.bar.high)}` : `${q.label}: n/m`
        },
      },
      xAxis: { type: 'value', min: 0, splitNumber: 4, axisLabel: { color: t.muted, hideOverlap: true, formatter: '${value}' }, splitLine: { lineStyle: { color: t.border, opacity: 0.5 } } },
      yAxis: {
        type: 'category', inverse: true, data: cats, axisTick: { show: false }, axisLine: { lineStyle: { color: t.border } },
        axisLabel: { color: (_v: string, i: number) => (rows[i].bar ? t.text : t.muted), fontSize: 11, fontStyle: 'normal', width: 140, overflow: 'truncate' },
      },
      series: [
        { type: 'bar', stack: 'ff', silent: true, itemStyle: { color: 'transparent' }, data: rows.map((q) => (q.bar ? q.bar.low : 0)), tooltip: { show: false } },
        {
          type: 'bar', stack: 'ff', barWidth: 14,
          data: rows.map((q) => ({ value: q.bar ? q.bar.high - q.bar.low : 0, itemStyle: { color: color[q.kind], opacity: q.kind === 'blend' ? 1 : 0.8 } })),
          markLine: { symbol: 'none', silent: true, data: lines },
        },
        { type: 'scatter', symbol: 'rect', symbolSize: [3, 18], itemStyle: { color: t.surface, borderColor: t.text, borderWidth: 1 }, z: 5, data: rows.map((q, i) => [q.bar && q.kind !== 'range52w' ? q.bar.mid : null, cats[i]]) },
      ],
    }
  }, [t, rows, r.price, bl, color.dcf, color.peer, color.history, color.range52w, color.blend]) // eslint-disable-line react-hooks/exhaustive-deps
  const ref = useEChart(option)
  return (
    <section className="card ff">
      <h3>Football field <span className="muted">per-share value; tick = median / base</span></h3>
      <div ref={ref} className="chart" style={{ height: rows.length * 24 + 56 }} role="img" aria-label={`Football field of value ranges for ${r.ticker} against price ${fmtUsd(r.price)}`} />
      <div className="legend">
        {(['dcf', 'peer', 'history', 'range52w', 'blend'] as const).map((k) => <span key={k}><i style={{ background: color[k] }} />{{ dcf: 'DCF bear–bull', peer: 'Peers 25th–75th', history: 'Own history 25th–75th', range52w: '52-week range', blend: 'DCF + multiples mix' }[k]}</span>)}
      </div>
    </section>
  )
}

function daFlags(r: RelativeReady, company: AnyReady): { text: string; title: string }[] {
  const out: { text: string; title: string }[] = []
  for (const d of company.data_quality)
    if (d.field === 'da' || /_from_fy|da_partial/.test(d.field)) out.push({ text: /^ttm_/.test(d.field) ? 'TTM D&A from FY' : 'D&A partial', title: d.msg })
  for (const m of r.warnings) if (/da_partial|ttm_da|D&A/i.test(m)) out.push({ text: 'D&A flag', title: m })
  return out
}

function MultiplesTable({ r, company, ri }: { r: RelativeReady; company: AnyReady; ri: boolean }) {
  const flags = daFlags(r, company)
  return (
    <section className="card">
      <h3>Multiples <span className="muted">TTM; peer median across {r.peers.rows.length} peers</span></h3>
      <div className="scroll">
        <table className="forecast mult">
          <thead><tr><th>Multiple</th><th>{r.ticker}</th><th>Peer median</th><th>Peer 25th–75th</th><th>Own median</th><th>Own 25th–75th</th><th>Own percentile</th><th>In blend</th></tr></thead>
          <tbody>
            {multsFor(ri).map(([k, l]) => {
              const p = r.peers.stats[k], h = r.history.stats[k]
              return (
                <tr key={k}>
                  <th>{l}{(k === 'ev_ebitda') && flags.map((f, i) => <span key={i} className="badge warn" title={f.title}>{f.text}</span>)}</th>
                  <td>{x(r.multiples[k])}</td>
                  <td>{x(p?.median)}</td>
                  <td>{p ? `${fmtX(p.p25)} – ${fmtX(p.p75)}` : NM}</td>
                  <td>{x(h?.median)}</td>
                  <td>{h ? `${fmtX(h.p25)} – ${fmtX(h.p75)}` : NM}</td>
                  <td>{h?.percentile != null ? pctileText(h.percentile) : NM}</td>
                  <td>{CORE.includes(k) || (ri && k !== 'pb') ? (r.relative_value?.basis.includes(k) ? 'yes' : <span className="nm">n/m</span>) : <span className="muted">no</span>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="muted">Percentile = share of ~10y quarterly history at or below today's value. n/m: non-positive metric, fewer than 3 peers, or under 8 history points.</p>
    </section>
  )
}

function HistChart({ k, r }: { k: MultipleKey; r: RelativeReady }) {
  const t = useChartTheme()
  const st: HistStats | null = r.history.stats[k]
  const option = useMemo(() => {
    if (!st) return {}
    const data = r.history.series.map((p) => [p.date, p[k]])
    return {
      animation: false,
      grid: { left: 40, right: 44, top: 22, bottom: 22 },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => fmtX(v) },
      xAxis: { type: 'time', splitNumber: 4, axisLabel: { color: t.muted, fontSize: 10, hideOverlap: true, formatter: '{yyyy}' }, axisLine: { lineStyle: { color: t.border } } },
      yAxis: { type: 'value', scale: true, axisLabel: { color: t.muted, fontSize: 10, formatter: '{value}x' }, splitLine: { lineStyle: { color: t.border, opacity: 0.5 } } },
      series: [
        {
          type: 'line', name: LBL[k], showSymbol: false, data, lineStyle: { color: t['chart-line'], width: 1.5 }, itemStyle: { color: t['chart-line'] },
          markArea: { silent: true, itemStyle: { color: t.accent, opacity: 0.1 }, data: [[{ yAxis: st.p25 }, { yAxis: st.p75 }]] },
          markLine: { symbol: 'none', silent: true, data: [{ yAxis: st.median, label: { formatter: `median ${fmtX(st.median)}`, position: 'insideStartTop', color: t.muted, fontSize: 10 }, lineStyle: { color: t.muted, type: 'dashed' } }] },
        },
        st.current != null && { type: 'scatter', name: 'Now', data: [[r.as_of, st.current]], symbolSize: 9, itemStyle: { color: t.accent }, label: { show: true, formatter: fmtX(st.current), position: 'top', color: t.accent, fontSize: 11 }, z: 5 },
      ].filter(Boolean),
    }
  }, [t, st, r.history.series, r.as_of, k])
  const ref = useEChart(option)
  return (
    <div className="card mini">
      <h3>{LBL[k]} <span className="muted">{st ? `${pctileText(st.percentile)}` : ''}</span></h3>
      {st ? <div ref={ref} className="chart" style={{ height: 190 }} role="img" aria-label={`${LBL[k]} history for ${r.ticker}, now ${fmtX(st.current)}, median ${fmtX(st.median)}`} />
        : <><div ref={ref} style={{ height: 0 }} /><div className="muted mini-nm">{NM} not enough positive history for {LBL[k]}.</div></>}
    </div>
  )
}

function HistoryCharts({ r, ri }: { r: RelativeReady; ri: boolean }) {
  return (
    <section>
      <h3>Multiples vs own history <span className="muted">line = quarterly TTM multiple; band = 25th–75th; dashed = median; dot = now</span></h3>
      <div className="mini-grid">{(ri ? FIN_MULT : CHART_MULT).map((k) => <HistChart key={k} k={k} r={r} />)}</div>
    </section>
  )
}

function PeersPanel({ r, ticker, fetching, ri }: { r: RelativeReady; ticker: string; fetching: boolean; ri: boolean }) {
  const MULTS = multsFor(ri)
  const qc = useQueryClient()
  const current = useMemo(() => r.peers.rows.map((p) => p.ticker), [r.peers.rows])
  const [draft, setDraft] = useState<string[]>(current)
  const [input, setInput] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const key = current.join(',')
  useEffect(() => setDraft(current), [key]) // eslint-disable-line react-hooks/exhaustive-deps
  const m = useMutation({
    mutationFn: (t: string[] | null) => putPeers(ticker, t),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['relative', ticker] }),
  })
  const busy = m.isPending || (fetching && m.isSuccess)
  const dirty = draft.join(',') !== key
  const add = () => {
    const parts = input.toUpperCase().split(/[\s,;]+/).filter(Boolean)
    const bad = parts.find((p) => !TICKER_RE.test(p))
    const next = [...new Set([...draft, ...parts])].filter((p) => p !== ticker)
    if (bad) setErr(`"${bad}" is not a valid ticker`)
    else if (next.length > MAX_PEERS) setErr(`At most ${MAX_PEERS} peers`)
    else { setErr(null); setDraft(next); setInput('') }
  }
  const apiErr = m.error instanceof ApiError ? m.error.fieldErrors()._ ?? m.error.message : m.error?.message
  return (
    <section className="card">
      <h3>Peers <span className="muted">{r.peers.source === 'custom' ? 'custom set' : 'default set: closest in market cap within industry/sector'}</span></h3>
      <div className="scroll">
        <table className="forecast mult">
          <thead><tr><th>Ticker</th><th className="left">Name</th><th>Mkt cap</th>{MULTS.map(([k, l]) => <th key={k}>{l}</th>)}</tr></thead>
          <tbody>
            {r.peers.rows.map((p) => (
              <tr key={p.ticker}><th>{p.ticker}{p.flags?.length ? <span className="badge warn" title={p.flags.includes('da_partial') ? 'D&A incomplete: EV/EBITDA overstated' : 'TTM D&A taken from the latest fiscal year'}>D&A</span> : null}</th><td className="left">{p.name}</td><td>{fmtBig(p.market_cap)}</td>{MULTS.map(([k]) => <td key={k}>{x(p.multiples[k])}</td>)}</tr>
            ))}
            <tr className="mark"><th>Median</th><td /><td />{MULTS.map(([k]) => <td key={k}>{x(r.peers.stats[k]?.median)}</td>)}</tr>
          </tbody>
        </table>
      </div>
      {r.peers.skipped.length > 0 && (
        <details className="rel-skipped">
          <summary>{r.peers.skipped.length} skipped</summary>
          <ul>{r.peers.skipped.map((s) => <li key={s.ticker}><strong>{s.ticker}</strong> <span className="muted">{s.reason}</span></li>)}</ul>
        </details>
      )}
      <div className="peer-edit">
        <h3>Edit peer set</h3>
        <div className="chips" style={{ justifyContent: 'flex-start' }}>
          {draft.map((t) => <span key={t} className="chip">{t} <button type="button" className="reset" aria-label={`Remove ${t}`} disabled={busy} onClick={() => setDraft(draft.filter((d) => d !== t))}>×</button></span>)}
          {draft.length === 0 && <span className="muted">No peers: apply to reset to the default set.</span>}
        </div>
        <form className="peer-add" onSubmit={(e) => { e.preventDefault(); add() }}>
          <input aria-label="Add peer tickers" aria-invalid={!!err} placeholder="Add tickers, e.g. PEP, KDP" value={input} disabled={busy} onChange={(e) => { setInput(e.target.value); setErr(null) }} />
          <button type="submit" disabled={busy || !input.trim()}>Add</button>
          <button type="button" className="primary" disabled={busy || !dirty} onClick={() => m.mutate(draft.length ? draft : null)}>Apply</button>
          <button type="button" disabled={busy || r.peers.source === 'default'} onClick={() => m.mutate(null)}>Reset to default</button>
          {busy && <span role="status"><span className="spinner" aria-hidden="true" />Computing peer set… this can take ~10 s.</span>}
        </form>
        {err && <div className="err" role="alert">{err}</div>}
        {apiErr && <div className="err" role="alert">Could not save peers: {apiErr}</div>}
      </div>
    </section>
  )
}
