import { InlineDisclaimer } from './Disclaimer'
import { METHOD } from '../methodAnchors'
import { HowLink } from './HowLink'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, putPeers } from '../api/client'
import type { AnyReady, HistStats, MultipleKey, RelativeReady } from '../api/types'
import { AnimatedNumber, SPRING } from '../motion'
import { fmtBig, fmtSignedPct, fmtUsd, fmtX, upsideClass } from '../format'
import { isWeightFallback, useDcfWeight } from '../dcfWeight'
import { useRelative } from '../hooks'
import { useAssumptions, useRI } from '../store'
import { axisName, CHART_MULT, CORE, fieldAxisMin, fieldRows, FIN_MULT, MULT, multBars, multHeight, multsFor, pctileText, peerDraftSeed, valueName, weightName, withBlend } from '../relative'
import { multipleOption, targetTone } from '../charts/options'
import { axisText, categoryAxis, fmtAxisUsd, tooltip, valueAxis } from '../charts/kit'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { ChartFrame } from './ChartFrame'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { LoaderCircle, X } from 'lucide-react'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { Hint } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'
import { Loading } from './Loading'
import { Sub } from './Bits'

const LBL = Object.fromEntries(MULT) as Record<MultipleKey, string>
const TICKER_RE = /^[A-Z][A-Z0-9.-]{0,9}$/
const MAX_PEERS = 15
const NM = <Hint text="Not meaningful: non-positive denominator, or too few values"><span tabIndex={0} className="cursor-help italic text-muted-foreground outline-ring focus-visible:outline-2">n/m</span></Hint>
const x = (v: number | null | undefined) => (v == null ? NM : fmtX(v))

export function RelativeTab({ company }: { company: AnyReady }) {
  const [w, setW] = useDcfWeight(company.ticker)
  const ri = company.model === 'ri'
  // the user's live DCF / RI inputs for this ticker, so the blend and the DCF bar follow edits made on the other tabs (#10)
  const fcff = useAssumptions((s) => (s.ticker === company.ticker ? s.assumptions : null))
  const riA = useRI((s) => (s.ticker === company.ticker ? s.assumptions : null))
  const q = useRelative(company.ticker, ri ? riA : fcff)
  // the weight re-blends locally: no request while the weight slider moves (#72)
  const d = useMemo(() => (q.data?.status === 'ready' ? withBlend(q.data, w) : q.data), [q.data, w])
  return (
    <div className="flex flex-col gap-3.5">
      {q.isPending && <Loading skeleton="tab">Loading peers and multiples for {company.ticker}… the first load of a ticker takes about 10 seconds.</Loading>}
      {q.error && <div className="flex flex-col items-center gap-4 px-4 py-12"><Alert variant="critical" role="alert">Could not load relative valuation: {q.error.message}</Alert><Button onClick={() => q.refetch()}>Retry</Button></div>}
      {d?.status === 'unsupported' && <Alert variant="warn">Relative valuation not available: {d.reason}</Alert>}
      {d?.status === 'ready' && d.ticker === company.ticker && (
        <div className={cn('flex flex-col gap-3.5 transition-opacity', q.stale && 'opacity-60')} aria-busy={q.stale}>
          <div className="grid grid-cols-1 items-start gap-3.5 min-[1100px]:grid-cols-[minmax(280px,380px)_minmax(0,1fr)]">
            <BlendCard r={d} w={w} setW={setW} ri={ri} stale={q.stale} />
            <FootballField r={d} ri={ri} />
          </div>
          <MultiplesVsPeers r={d} ticker={company.ticker} ri={ri} />
          <MultiplesTable r={d} company={company} ri={ri} />
          <HistoryCharts r={d} ri={ri} />
          <PeersPanel r={d} ticker={company.ticker} ri={ri} />
          <p className="m-0 text-[.85em] text-muted-foreground">
            Caveats: peer sets are rough (industry lists padded by sector, picked by size) so edit them; own-history multiples use restated
            financials; EV excludes operating leases (ADR 011, consistent with US-GAAP EBITDA/EBIT after lease cost), unlike the DCF bridge.
          </p>
        </div>
      )}
    </div>
  )
}

function BlendCard({ r, w, setW, ri, stale }: { r: RelativeReady; w: number; setW: (n: number) => void; ri: boolean; stale: boolean }) {
  const b = r.blended
  const up = b ? b.mid / r.price - 1 : null
  const used = b?.dcf_weight
  return (
    <Card>
      <CardTitle>{weightName(ri)} + multiples mix</CardTitle>
      <div className="flex flex-wrap items-baseline gap-3">
        <strong className="text-[2rem] tabular-nums"><AnimatedNumber value={b?.mid} format={fmtUsd} spring={SPRING.track} /></strong>
        <span className={upsideClass(up)}><AnimatedNumber value={up} format={fmtSignedPct} spring={SPRING.track} eps={5e-5} /> vs {fmtUsd(r.price)}</span>
      </div>
      <Sub className="block">Range {fmtUsd(b?.low, 0)} – {fmtUsd(b?.high, 0)}</Sub>
      <label className="my-3 flex flex-col gap-1 text-[.9rem]" htmlFor="dcfw">
        <span>{weightName(ri)} weight <strong>{Math.round(w * 100)}%</strong> · relative {Math.round((1 - w) * 100)}%</span>
        <input id="dcfw" className="w-full accent-primary" type="range" min={0} max={1} step={0.05} value={w} onChange={(e) => setW(+e.target.value)} />
      </label>
      {used != null && isWeightFallback(used, w, stale) && <Sub className="block">Weight used: {Math.round(used * 100)}% (the other side is unavailable).</Sub>}
      <dl className="mt-2 text-[.82rem] [&_dd]:m-0 [&_dd]:text-muted-foreground [&_dt]:mt-1.5 [&_dt]:font-semibold">
        <dt>Rule</dt>
        <dd>Mix = w × {valueName(ri).toLowerCase()} + (1 − w) × relative, applied to bear / base / bull (low / mid / high).</dd>
        <dt>Relative feeds on</dt>
        <dd>Median of peer-implied values over the usable profit multiples ({(r.relative_value?.basis ?? CORE).map((k) => LBL[k]).join(', ') || 'none'}). {ri ? 'Financials use P/E, P/B and P/TBV only.' : 'P/B, P/S and EV/Sales are shown but excluded because they ignore margins.'}</dd>
        <dt>{valueName(ri)}{r.dcf_source === 'live' ? ' (your current assumptions)' : r.dcf_source === 'defaults' ? ' (default scenarios)' : ''}</dt>
        <dd>{r.dcf ? `${fmtUsd(r.dcf.low, 0)} / ${fmtUsd(r.dcf.mid, 0)} / ${fmtUsd(r.dcf.high, 0)}` : 'unavailable'}; relative {r.relative_value ? `${fmtUsd(r.relative_value.low, 0)} / ${fmtUsd(r.relative_value.mid, 0)} / ${fmtUsd(r.relative_value.high, 0)}` : 'unavailable'}.</dd>
      </dl>
      <InlineDisclaimer className="mt-2" />
    </Card>
  )
}

function FootballField({ r, ri }: { r: RelativeReady; ri: boolean }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const rows = useMemo(() => fieldRows(r.football_field.bars, multsFor(ri), ri), [r.football_field.bars, ri])
  const bl = r.blended?.mid
  const color = { dcf: t.accent, peer: t['chart-line'], history: t.warn, range52w: t.muted, blend: t.text }
  const option = useMemo(() => {
    const cats = rows.map((q) => (q.bar ? axisName(q, ri) : `${q.label}  n/m`))
    const lines: object[] = [{ xAxis: r.price, label: { formatter: `Price ${fmtUsd(r.price, 0)}`, position: 'start', offset: [0, -14], color: t.text, fontSize: 11 }, lineStyle: { color: t.text, type: 'solid', width: 1.5 } }]
    if (bl != null) lines.push({ xAxis: bl, label: { formatter: `Mix ${fmtUsd(bl, 0)}`, position: 'start', color: t.text, fontSize: 11 }, lineStyle: { color: t.text, type: 'dashed', width: 1.5 } })
    return {
      // containLabel: the row labels (truncated at their width) always fit inside the chart instead of clipping (#359)
      grid: { left: 8, right: 28, top: 44, bottom: 30, containLabel: true },
      tooltip: tooltip(t, {
        trigger: 'item',
        formatter: (p: { dataIndex: number }) => {
          const q = rows[p.dataIndex]
          return q.bar ? `<strong>${q.label}</strong><br/>Low <b>${fmtUsd(q.bar.low)}</b><br/>Mid <b>${fmtUsd(q.bar.mid)}</b><br/>High <b>${fmtUsd(q.bar.high)}</b> per share` : `${q.label}: n/m`
        },
      }),
      xAxis: valueAxis(t, fmtAxisUsd, { min: fieldAxisMin(rows), axisLabel: { ...axisText(t), hideOverlap: true, formatter: fmtAxisUsd } }),
      yAxis: categoryAxis(t, cats, { inverse: true, axisLabel: { ...axisText(t), color: (_v: string, i: number) => (rows[i].bar ? t.text : t.muted), width: compact ? 104 : 178, overflow: 'truncate', fontSize: 12 } }),
      series: [
        // stackStrategy 'all': a negative low and the positive range stack together, so a range that crosses zero draws from low to high
        { id: 'ff-base', type: 'bar', stack: 'ff', stackStrategy: 'all', silent: true, itemStyle: { color: 'transparent' }, data: rows.map((q) => (q.bar ? q.bar.low : 0)), tooltip: { show: false } },
        {
          id: 'ff-range', type: 'bar', stack: 'ff', stackStrategy: 'all', barWidth: 20,
          data: rows.map((q) => ({ value: q.bar ? q.bar.high - q.bar.low : 0, itemStyle: { color: color[q.kind], opacity: q.kind === 'blend' ? 1 : 0.8 } })),
          markLine: { symbol: 'none', silent: true, data: lines },
        },
        { id: 'ff-mid', type: 'scatter', symbol: 'rect', symbolSize: [3, 26], itemStyle: { color: t.surface, borderColor: t.text, borderWidth: 1 }, z: 5, data: rows.map((q, i) => [q.bar && q.kind !== 'range52w' ? q.bar.mid : null, cats[i]]) },
      ],
    }
  }, [t, rows, ri, compact, r.price, bl, color.dcf, color.peer, color.history, color.range52w, color.blend]) // eslint-disable-line react-hooks/exhaustive-deps
  const ref = useEChart(option, undefined, box)
  return (
    <ChartFrame
      chartRef={ref} option={option} title="Football field" sub={<>per-share value; tick = median / base<HowLink to={METHOD.relative} what="the football field" /></>} height={rows.length * 34 + 64}
      aria={`Football field of value ranges for ${r.ticker} against price ${fmtUsd(r.price)}`}
    >
      <div className="mt-1 flex flex-wrap gap-x-3.5 gap-y-1 text-[.78rem] text-muted-foreground">
        {(['dcf', 'peer', 'history', 'range52w', 'blend'] as const).map((k) => <span key={k}><i className="mr-1.5 inline-block h-2 w-3 rounded-sm" style={{ background: color[k] }} />{{ dcf: `${valueName(ri)} bear–bull`, peer: 'Peers 25th–75th', history: 'Own history 25th–75th', range52w: '52-week range', blend: `${weightName(ri)} + multiples mix` }[k]}</span>)}
      </div>
      <details className="mt-2 text-[.85rem]">
        <summary className="cursor-pointer">View as table</summary>
        <Table aria-label="Football field values" className="mt-1.5 whitespace-nowrap text-[.82rem]">
          <thead><tr className="border-b border-border"><TableHead scope="col" className="text-left">Row</TableHead><TableHead scope="col">Low</TableHead><TableHead scope="col">Mid</TableHead><TableHead scope="col">High</TableHead><TableHead scope="col">Mid vs price</TableHead></tr></thead>
          <TableBody>{rows.map((q) => (
            <TableRow key={q.label}><TableHead scope="row" className="text-left">{q.label}</TableHead>{q.bar ? <><TableCell>{fmtUsd(q.bar.low)}</TableCell><TableCell>{fmtUsd(q.bar.mid)}</TableCell><TableCell>{fmtUsd(q.bar.high)}</TableCell><TableCell className={upsideClass(q.bar.mid / r.price - 1)}>{fmtSignedPct(q.bar.mid / r.price - 1, 0)}</TableCell></> : <><TableCell>{NM}</TableCell><TableCell>{NM}</TableCell><TableCell>{NM}</TableCell><TableCell>{NM}</TableCell></>}</TableRow>
          ))}</TableBody>
        </Table>
      </details>
    </ChartFrame>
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
    <Card>
      <CardTitle>Multiples <Sub>TTM; peer median across {r.peers.rows.length} peers</Sub></CardTitle>
      <Table aria-label="Multiples" className="whitespace-nowrap text-[.82rem]">
          <thead><tr className="border-b border-border"><TableHead scope="col">Multiple</TableHead><TableHead scope="col">{r.ticker}</TableHead><TableHead scope="col">Peer median</TableHead><TableHead scope="col">Peer 25th–75th</TableHead><TableHead scope="col">Own median</TableHead><TableHead scope="col">Own 25th–75th</TableHead><TableHead scope="col">Own percentile</TableHead><TableHead scope="col">In blend</TableHead></tr></thead>
          <TableBody>
            {multsFor(ri).map(([k, l]) => {
              const p = r.peers.stats[k], h = r.history.stats[k]
              return (
                <TableRow key={k}>
                  <TableHead scope="row" className="text-left">{l}{(k === 'ev_ebitda') && flags.map((f, i) => <Hint key={i} text={f.title}><Badge variant="warn" tabIndex={0} className="ml-1.5 cursor-help">{f.text}</Badge></Hint>)}</TableHead>
                  <TableCell>{x(r.multiples[k])}</TableCell>
                  <TableCell>{x(p?.median)}</TableCell>
                  <TableCell>{p ? `${fmtX(p.p25)} – ${fmtX(p.p75)}` : NM}</TableCell>
                  <TableCell>{x(h?.median)}</TableCell>
                  <TableCell>{h ? `${fmtX(h.p25)} – ${fmtX(h.p75)}` : NM}</TableCell>
                  <TableCell>{h?.percentile != null ? pctileText(h.percentile) : NM}</TableCell>
                  <TableCell>{CORE.includes(k) || (ri && k !== 'pb') ? (r.relative_value?.basis.includes(k) ? 'yes' : NM) : <Sub>no</Sub>}</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
      </Table>
      <p className="mb-0 mt-2.5 text-[.85em] text-muted-foreground">Percentile = share of ~10y quarterly history at or below today's value. n/m: non-positive metric, fewer than 3 peers, or under 8 history points.</p>
    </Card>
  )
}

function HistChart({ k, r }: { k: MultipleKey; r: RelativeReady }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const st: HistStats | null = r.history.stats[k]
  const option = useMemo(() => {
    if (!st) return {}
    const data = r.history.series.map((p) => [p.date, p[k]])
    return {
      grid: { left: 40, right: 44, top: 22, bottom: 22 },
      tooltip: tooltip(t, { trigger: 'axis', valueFormatter: (v: number) => fmtX(v) }),
      xAxis: { type: 'time', splitNumber: 4, axisLabel: { ...axisText(t), hideOverlap: true, formatter: '{yyyy}' }, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false }, splitLine: { show: false } },
      yAxis: valueAxis(t, (v) => `${v}x`, { scale: true, axisLabel: { ...axisText(t), formatter: (v: number) => `${v}x` } }),
      series: [
        {
          id: 'hist', type: 'line', name: LBL[k], showSymbol: false, data, lineStyle: { color: t['chart-line'], width: 1.5 }, itemStyle: { color: t['chart-line'] },
          markArea: { silent: true, itemStyle: { color: t.accent, opacity: 0.1 }, data: [[{ yAxis: st.p25 }, { yAxis: st.p75 }]] },
          markLine: { symbol: 'none', silent: true, data: [{ yAxis: st.median, label: { formatter: `median ${fmtX(st.median)}`, position: 'insideStartTop', color: t.muted, fontSize: 10 }, lineStyle: { color: t.muted, type: 'dashed' } }] },
        },
        st.current != null && { id: 'now', type: 'scatter', name: 'Now', data: [[r.as_of, st.current]], symbolSize: 9, itemStyle: { color: t.accent }, label: { show: true, formatter: fmtX(st.current), position: 'top', color: t.accent, fontSize: 11 }, z: 5 },
      ].filter(Boolean),
    }
  }, [t, st, r.history.series, r.as_of, k])
  const ref = useEChart(option, undefined, box)
  return (
    <ChartFrame
      chartRef={ref} option={option} className="min-w-0 px-3 py-2.5" height={st ? 200 : 90} status={st ? 'ready' : 'empty'}
      message={<>{NM} not enough positive history for {LBL[k]}.</>} name={`${LBL[k]} vs own history`}
      title={LBL[k]} sub={st ? pctileText(st.percentile) : ''}
      aria={`${LBL[k]} history for ${r.ticker}${st ? `, now ${fmtX(st.current)}, median ${fmtX(st.median)}` : ''}`}
      summary={st && <>Now {fmtX(st.current)}; median {fmtX(st.median)}, middle half {fmtX(st.p25)} to {fmtX(st.p75)}.</>}
      table={{ caption: `${LBL[k]} history for ${r.ticker}`, head: ['Quarter end', LBL[k]], rows: r.history.series.filter((p) => p[k] != null).map((p) => [p.date, fmtX(p[k])]) }}
    />
  )
}

function HistoryCharts({ r, ri }: { r: RelativeReady; ri: boolean }) {
  return (
    <section>
      <h3 className="mb-2.5 text-[.95rem] font-semibold">Multiples vs own history <Sub>line = quarterly TTM multiple; band = 25th–75th; dashed = median; dot = now</Sub></h3>
      <div className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(min(300px,100%),1fr))] gap-3">{(ri ? FIN_MULT : CHART_MULT).map((k) => <HistChart key={k} k={k} r={r} />)}</div>
    </section>
  )
}

function PeersPanel({ r, ticker, ri }: { r: RelativeReady; ticker: string; ri: boolean }) {
  const MULTS = multsFor(ri)
  const qc = useQueryClient()
  // A saved override keeps tickers the server skipped (no data yet), so the next Apply doesn't silently drop them.
  const current = useMemo(() => peerDraftSeed(r.peers), [r.peers])
  const skipped = useMemo(() => new Map(r.peers.skipped.map((s) => [s.ticker, s.reason])), [r.peers.skipped])
  const [draft, setDraft] = useState<string[]>(current)
  const [input, setInput] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const key = current.join(',')
  useEffect(() => setDraft(current), [key]) // eslint-disable-line react-hooks/exhaustive-deps
  const m = useMutation({
    mutationFn: (t: string[] | null) => putPeers(ticker, t),
    // returning the promise keeps the mutation pending until the new peer set has loaded; after that, refetches
    // caused by the weight slider no longer lock the editor (isSuccess stayed true forever)
    onSuccess: () => qc.invalidateQueries({ queryKey: ['relative', ticker] }),
  })
  const busy = m.isPending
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
    <Card>
      <CardTitle>Peers <Sub>{r.peers.source === 'custom' ? 'custom set' : 'default set: closest in market cap within industry/sector'}</Sub></CardTitle>
      <Table aria-label="Peers" className="whitespace-nowrap text-[.82rem]">
          <thead><tr className="border-b border-border"><TableHead scope="col">Ticker</TableHead><TableHead scope="col" className="text-left">Name</TableHead><TableHead scope="col">Mkt cap</TableHead>{MULTS.map(([k, l]) => <TableHead scope="col" key={k}>{l}</TableHead>)}</tr></thead>
          <TableBody>
            {r.peers.rows.map((p) => (
              <TableRow key={p.ticker}><TableHead scope="row" className="text-left">{p.ticker}{p.flags?.length ? <Hint text={p.flags.includes('da_partial') ? 'D&A incomplete: EV/EBITDA overstated' : 'TTM D&A taken from the latest fiscal year'}><Badge variant="warn" tabIndex={0} className="ml-1.5 cursor-help">D&A</Badge></Hint> : null}</TableHead><TableCell className="max-w-64 truncate text-left">{p.name}</TableCell><TableCell>{fmtBig(p.market_cap)}</TableCell>{MULTS.map(([k]) => <TableCell key={k}>{x(p.multiples[k])}</TableCell>)}</TableRow>
            ))}
            <TableRow className="bg-border/35 font-bold"><TableHead scope="row" className="text-left">Median</TableHead><TableCell /><TableCell />{MULTS.map(([k]) => <TableCell key={k}>{x(r.peers.stats[k]?.median)}</TableCell>)}</TableRow>
          </TableBody>
      </Table>
      {r.peers.skipped.length > 0 && (
        <details className="my-2 text-[.85rem]">
          <summary className="cursor-pointer">{r.peers.skipped.length} skipped</summary>
          <ul className="my-1 columns-[260px_2] pl-5">{r.peers.skipped.map((s) => <li key={s.ticker}><strong>{s.ticker}</strong> <Sub>{s.reason}</Sub></li>)}</ul>
        </details>
      )}
      <div className="mt-3 border-t border-border pt-2.5">
        <h3 className="mb-2.5 text-[.95rem]">Edit peer set</h3>
        <div className="flex flex-wrap items-center gap-1.5">
          {draft.map((t) => <Badge key={t} variant="outline" className="py-0.5 pl-3 pr-1 text-[.85rem]" title={skipped.get(t)}><span className={cn(skipped.has(t) && 'text-muted-foreground line-through')}>{t}</span> <Button variant="ghost" size="icon" className="size-5 min-h-0 min-w-0" aria-label={`Remove ${t}`} disabled={busy} onClick={() => setDraft(draft.filter((d) => d !== t))}><X className="size-3" aria-hidden="true" /></Button></Badge>)}
          {draft.length === 0 && <Sub>No peers: apply to reset to the default set.</Sub>}
        </div>
        <form className="mt-2 flex flex-wrap items-center gap-1.5" onSubmit={(e) => { e.preventDefault(); add() }}>
          <Input className="min-w-48 flex-1" aria-label="Add peer tickers" aria-invalid={!!err} placeholder="Add tickers, e.g. PEP, KDP" value={input} disabled={busy} onChange={(e) => { setInput(e.target.value); setErr(null) }} />
          <Button type="submit" disabled={busy || !input.trim()}>Add</Button>
          <Button variant="default" disabled={busy || !dirty} onClick={() => m.mutate(draft.length ? draft : null)}>Apply</Button>
          <Button disabled={busy || r.peers.source === 'default'} onClick={() => m.mutate(null)}>Reset to default</Button>
          {busy && <span role="status" className="flex items-center gap-2"><LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />Computing peer set… this can take ~10 s.</span>}
        </form>
        {err && <div className="mt-0.5 text-[.8rem] text-destructive" role="alert">{err}</div>}
        {apiErr && <div className="mt-0.5 text-[.8rem] text-destructive" role="alert">Could not save peers: {apiErr}</div>}
      </div>
    </Card>
  )
}


// DOM text uses the token classes, not the JS chart colour, so it follows the theme of the element it sits in (#359).
const TONE_TEXT = { under: 'text-undervalued', over: 'text-overvalued', neutral: 'text-muted-foreground' } as const
const targetTextClass = (v: number, median: number | undefined) => TONE_TEXT[targetTone(v, median)]

function MultChart({ r, k, large, onFocus }: { r: RelativeReady; k: MultipleKey; large: boolean; onFocus?: () => void }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const bars = useMemo(() => multBars(r.ticker, r.multiples[k], r.peers.rows, k), [r, k])
  const st = r.peers.stats[k]
  const option = useMemo(() => multipleOption({ t, label: LBL[k], bars, stats: st, large, compact }), [t, k, bars, st, large, compact])
  const ref = useEChart(option, undefined, box)
  const me = r.multiples[k]
  const vs = me != null && st ? me / st.median - 1 : null
  return (
    <ChartFrame
      chartRef={ref} option={option} name={`${LBL[k]}: ${r.ticker} vs peers`} className={large ? undefined : 'min-w-0 px-3 py-2.5'}
      height={multHeight(bars.length, large)} status={bars.length ? 'ready' : 'empty'} message={<>{NM} no usable {LBL[k]} values.</>}
      title={large ? `${LBL[k]}: ${r.ticker} vs peers` : onFocus ? <button type="button" className="cursor-pointer underline-offset-2 hover:underline" onClick={onFocus} aria-label={`Show ${LBL[k]} in the large chart`}>{LBL[k]}</button> : LBL[k]}
      sub={me == null ? 'target n/m' : <>{r.ticker} {fmtX(me)}{vs != null && <> · <span className={targetTextClass(me, st?.median)}>{fmtSignedPct(vs, 0)} vs median</span></>}</>}
      aria={`${LBL[k]} for ${r.ticker}${me != null ? ` ${fmtX(me)}` : ' not meaningful'} against ${bars.filter((b) => !b.target).length} peers${st ? `, peer median ${fmtX(st.median)}, 25th to 75th ${fmtX(st.p25)} to ${fmtX(st.p75)}` : ''}`}
      summary={large && st ? <>{r.ticker} {me == null ? 'n/m' : fmtX(me)} against a peer median of {fmtX(st.median)} ({bars.filter((b) => !b.target).length} peers).</> : undefined}
      table={{ caption: `${LBL[k]}: ${r.ticker} vs peers`, head: ['Company', LBL[k]], rows: bars.map((b) => [b.target ? `${b.ticker} (this company)` : b.ticker, fmtX(b.v)]) }}
    />
  )
}

function MultiplesVsPeers({ r, ticker, ri }: { r: RelativeReady; ticker: string; ri: boolean }) {
  const list = multsFor(ri)
  const [k, setK] = useState<MultipleKey>(list[0][0])
  return (
    <section aria-labelledby="mvp">
      <h3 id="mvp" className="mb-2.5 text-[.95rem] font-semibold">{ticker} vs peers by multiple <Sub>outlined bar = company; grey = peers; dashed = peer median; band = 25th–75th; blue / orange = 15 %+ below / above the median</Sub></h3>
      <Tabs value={k} onValueChange={(v) => setK(v as MultipleKey)}>
        <TabsList aria-label="Multiple" className="mb-2.5 flex-none flex-wrap">{list.map(([m, l]) => <TabsTrigger key={m} value={m}>{l}</TabsTrigger>)}</TabsList>
        {list.map(([m]) => {
          const imp = r.implied.peers[m]
          return (
          <TabsContent key={m} value={m}>
            <MultChart r={r} k={m} large />
            <p className="mb-0 mt-1.5 text-[.85rem] text-muted-foreground">
              {imp ? <>At the peer 25th / median / 75th {LBL[m]}, {ticker} would be worth <strong className="text-foreground">{fmtUsd(imp.low, 0)} / {fmtUsd(imp.mid, 0)} / {fmtUsd(imp.high, 0)}</strong> per share vs {fmtUsd(r.price)}.</> : 'No peer-implied value for this multiple.'}
            </p>
          </TabsContent>
        )})}
      </Tabs>
      <div className="mt-3 grid grid-cols-[repeat(auto-fill,minmax(min(320px,100%),1fr))] gap-3">
        {list.map(([m]) => <MultChart key={m} r={r} k={m} large={false} onFocus={() => setK(m)} />)}
      </div>
    </section>
  )
}
