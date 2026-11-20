import { useEffect, useMemo, useState } from 'react'
import type { Model, MCConfig, MCResult, MCVarName, MCVariable, ReverseSolve } from '../api/types'
import { fmtPct, fmtSignedPct, fmtUsd, fmtX, upsideClass } from '../format'
import { addPair, hasPair, isEdited, isStale, mcKey, mcRun, mcReset, MC_VARS, patchVar, removePair, setRho, switchDist } from '../mc'
import { useAssumptions, useMC, useRI } from '../store'
import { useChartTheme, useEChart } from '../theme'

type Unit = 'pct' | 'x'
const toDisp = (v: number, u: Unit) => (u === 'pct' ? +(v * 100).toFixed(2) : +v.toFixed(2))
const fromDisp = (v: number, u: Unit) => (u === 'pct' ? v / 100 : v)
const fmtU = (v: number, u: Unit) => (u === 'pct' ? fmtPct(v) : fmtX(v))

function Num({ label, value, unit, onChange, step = 0.1, optional }: { label: string; value: number | null | undefined; unit: Unit; onChange: (v: number | null) => void; step?: number; optional?: boolean }) {
  const [txt, setTxt] = useState<string | null>(null)
  return (
    <input
      className="num" type="number" inputMode="decimal" aria-label={label} step={step}
      value={txt ?? (value == null ? '' : toDisp(value, unit))}
      onChange={(e) => {
        setTxt(e.target.value)
        const n = parseFloat(e.target.value)
        if (Number.isFinite(n)) onChange(fromDisp(n, unit))
        else if (optional && e.target.value === '') onChange(null)
      }}
      onBlur={() => setTxt(null)}
    />
  )
}

function VarRow({ v, onChange }: { v: MCVariable; onChange: (p: MCVariable) => void }) {
  const m = MC_VARS[v.name]
  const u = m.unit, step = u === 'pct' ? 0.1 : 0.5
  const set = (p: Partial<MCVariable>) => onChange({ ...v, ...p })
  return (
    <fieldset className="mc-var">
      <legend>{m.label}</legend>
      <div className="mc-grid">
        <label>Dist
          <select value={v.dist} onChange={(e) => onChange(switchDist(v, e.target.value as MCVariable['dist']))}>
            <option value="normal">Normal</option><option value="triangular">Triangular</option>
          </select>
        </label>
        <label>{v.dist === 'normal' ? 'Centre' : 'Mode'} <Num label={`${m.label} centre`} unit={u} step={step} value={v.center} onChange={(x) => x != null && set({ center: x })} /></label>
        {v.dist === 'normal'
          ? <label>Std dev <Num label={`${m.label} standard deviation`} unit={u} step={step / 2} value={v.sd} onChange={(x) => x != null && x > 0 && set({ sd: x })} /></label>
          : <>
            <label>Low <Num label={`${m.label} low`} unit={u} step={step} value={v.low} onChange={(x) => x != null && set({ low: x })} /></label>
            <label>High <Num label={`${m.label} high`} unit={u} step={step} value={v.high} onChange={(x) => x != null && set({ high: x })} /></label>
          </>}
        <label>Min <Num label={`${m.label} min clamp`} unit={u} step={step} optional value={v.min} onChange={(x) => set({ min: x })} /></label>
        <label>Max <Num label={`${m.label} max clamp`} unit={u} step={step} optional value={v.max} onChange={(x) => set({ max: x })} /></label>
      </div>
    </fieldset>
  )
}

function CorrEditor({ cfg, onChange }: { cfg: MCConfig; onChange: (c: MCConfig) => void }) {
  const names = cfg.variables.map((v) => v.name)
  const [a, setA] = useState<MCVarName>(names[0]), [b, setB] = useState<MCVarName>(names[1] ?? names[0])
  const ok = a !== b && !hasPair(cfg, a, b)
  return (
    <div className="mc-corr">
      <h3>Correlations</h3>
      {cfg.correlations.length === 0 && <div className="muted">None: variables are drawn independently, which understates dispersion.</div>}
      {cfg.correlations.map((r, i) => (
        <div className="mc-pair" key={`${r.a}-${r.b}`}>
          <span>{MC_VARS[r.a].label} ↔ {MC_VARS[r.b].label}</span>
          <input type="range" min={-0.95} max={0.95} step={0.05} value={r.rho} aria-label={`Correlation ${MC_VARS[r.a].label} and ${MC_VARS[r.b].label}`} onChange={(e) => onChange(setRho(cfg, i, parseFloat(e.target.value)))} />
          <output>{r.rho.toFixed(2)}</output>
          <button type="button" className="reset" aria-label="Remove pair" onClick={() => onChange(removePair(cfg, i))}>×</button>
        </div>
      ))}
      <div className="mc-add">
        <select aria-label="First variable" value={a} onChange={(e) => setA(e.target.value as MCVarName)}>{names.map((n) => <option key={n} value={n}>{MC_VARS[n].label}</option>)}</select>
        <select aria-label="Second variable" value={b} onChange={(e) => setB(e.target.value as MCVarName)}>{names.map((n) => <option key={n} value={n}>{MC_VARS[n].label}</option>)}</select>
        <button type="button" disabled={!ok} onClick={() => onChange(addPair(cfg, a, b))}>Add</button>
      </div>
    </div>
  )
}

const humanise = (n: string) => MC_VARS[n as MCVarName]?.label ?? n

function Headline({ r }: { r: MCResult }) {
  const p = r.price, med = r.percentiles.p50, p10 = r.percentiles.p10
  const vs = (v: number) => (p ? fmtSignedPct(v / p - 1, 0) + ' vs price' : '')
  return (
    <section className="card">
      <div className="mc-cards">
        <div className="big-stat"><span className="muted">P(value &gt; price)</span><strong className="huge">{fmtPct(r.prob_above_price, 0)}</strong></div>
        <div><span className="muted">Expected return</span><strong className={upsideClass(r.expected_return)}>{fmtSignedPct(r.expected_return)}</strong><small className="muted">mean {fmtUsd(r.mean)}</small></div>
        <div><span className="muted">Median value</span><strong>{fmtUsd(med)}</strong><small className="muted">{vs(med)} ({fmtUsd(p)})</small></div>
        <div><span className="muted">P10 downside</span><strong>{fmtUsd(p10)}</strong><small className="muted">{vs(p10)}</small></div>
      </div>
      {r.price_percentile != null && <p className="mc-line">The market price sits at the <strong>{Math.round(r.price_percentile * 100)}th percentile</strong> of your distribution.</p>}
    </section>
  )
}

function PercentileTable({ r }: { r: MCResult }) {
  const rows = [
    ...Object.entries(r.percentiles).map(([k, v]) => ({ label: k.toUpperCase(), v, kind: '' })),
    { label: 'Mean', v: r.mean, kind: 'mean' },
    ...(r.price != null ? [{ label: 'Market price', v: r.price, kind: 'mark' }] : []),
    { label: 'Your DCF value', v: r.current_value, kind: 'mark accent' },
  ].sort((x, y) => x.v - y.v)
  return (
    <section className="card">
      <h3>Distribution of value per share</h3>
      <table className="reverse mc-table">
        <thead><tr><th scope="col">Percentile</th><th scope="col">$/share</th><th scope="col">vs price</th></tr></thead>
        <tbody>{rows.map((x) => (
          <tr key={x.label} className={x.kind}><th scope="row">{x.label}</th><td>{fmtUsd(x.v)}</td><td>{r.price ? fmtSignedPct(x.v / r.price - 1, 0) : '–'}</td></tr>
        ))}</tbody>
      </table>
    </section>
  )
}

function Histogram({ r }: { r: MCResult }) {
  const t = useChartTheme()
  const option = useMemo(() => {
    const { edges, counts } = r.histogram
    const w = (edges[edges.length - 1] - edges[0]) / counts.length
    const mid = counts.map((_, i) => edges[i] + w / 2)
    const lo = edges[0], hi = edges[edges.length - 1]
    const inside = (v: number) => v >= lo && v <= hi
    const line = (v: number, name: string, color: string, type: 'solid' | 'dashed' | 'dotted', label?: { text: string; dy: number }) => ({
      xAxis: v, name, lineStyle: { color, type, width: type === 'solid' ? 1.5 : 1 },
      label: label ? { show: true, formatter: label.text, color, fontSize: 11, position: 'end', distance: 4, offset: [0, label.dy] } : { show: false },
    })
    const lines = [
      line(r.percentiles.p5, 'P5', t.muted, 'dotted'), line(r.percentiles.p50, 'P50', t.muted, 'dotted'), line(r.percentiles.p95, 'P95', t.muted, 'dotted'),
    ].filter((l) => inside(l.xAxis)).concat([
      line(r.current_value, 'Your DCF', t.accent, 'solid', { text: `DCF ${fmtUsd(r.current_value, 0)}`, dy: 0 }),
      ...(r.price != null && inside(r.price) ? [line(r.price, 'Price', t.text, 'solid', { text: `Price ${fmtUsd(r.price, 0)}`, dy: 14 })] : []),
    ])
    return {
      animation: false,
      grid: { left: 40, right: 16, top: 30, bottom: 28 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (p: { dataIndex: number }[]) => {
        const i = p[0].dataIndex
        return `${fmtUsd(edges[i], 0)} – ${fmtUsd(edges[i + 1], 0)}<br/>${((counts[i] / r.n) * 100).toFixed(1)}% of draws`
      } },
      xAxis: [{ type: 'category', data: mid.map((m) => Math.round(m)), axisLabel: { color: t.muted, formatter: (v: string) => `$${v}` }, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false } }, { type: 'value', min: lo, max: hi, show: false }],
      yAxis: { type: 'value', axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
      series: [{ type: 'line', xAxisIndex: 1, data: [], silent: true, markLine: { symbol: 'none', silent: true, animation: false, data: lines } }, {
        type: 'bar', barCategoryGap: '8%', silent: false,
        data: counts.map((c, i) => ({ value: c, itemStyle: { color: r.price != null && mid[i] < r.price ? t.over : t.accent, opacity: 0.75 } })),
      }],
    }
  }, [t, r])
  const ref = useEChart(option)
  return (
    <section className="card">
      <h3>Histogram <span className="muted">{r.n.toLocaleString()} draws · bars below the price in orange · dotted P5 / P50 / P95{r.price != null && r.price > r.histogram.edges[r.histogram.edges.length - 1] ? ` · price ${fmtUsd(r.price, 0)} lies beyond the right edge (P99)` : ''}</span></h3>
      <div ref={ref} className="chart" role="img" aria-label="Histogram of simulated value per share with price and DCF value marked" />
    </section>
  )
}

function Tornado({ r }: { r: MCResult }) {
  const t = useChartTheme()
  const option = useMemo(() => {
    const c = r.current_value
    const rows = r.tornado.map((x) => {
      const a = Math.min(x.low_value, x.high_value), b = Math.max(x.low_value, x.high_value), m = Math.min(b, Math.max(a, c))
      return { ...x, a, b, left: m - a, right: b - m }
    })
    const lo = Math.min(c, ...rows.map((x) => x.a)), hi = Math.max(c, ...rows.map((x) => x.b))
    const pad = (hi - lo) * 0.08
    const unit = (n: string) => MC_VARS[n as MCVarName]?.unit ?? 'pct'
    return {
      animation: false,
      grid: { left: 200, right: 24, top: 24, bottom: 24 },
      tooltip: { trigger: 'item', formatter: (p: { dataIndex: number }) => {
        const x = rows[p.dataIndex], u = unit(x.variable)
        return `<strong>${humanise(x.variable)}</strong><br/>${fmtU(x.low_input, u)} → ${fmtUsd(x.low_value)}<br/>${fmtU(x.high_input, u)} → ${fmtUsd(x.high_value)}<br/>${(x.variance_share * 100).toFixed(0)}% of variance`
      } },
      xAxis: { type: 'value', min: Math.floor(lo - pad), max: Math.ceil(hi + pad), axisLabel: { color: t.muted, formatter: '${value}' }, splitLine: { lineStyle: { color: t.border, opacity: 0.5 } } },
      yAxis: { type: 'category', inverse: true, data: rows.map((x) => `${humanise(x.variable)} · ${(x.variance_share * 100).toFixed(0)}%`), axisLabel: { color: t.text, width: 190, overflow: 'truncate' }, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false } },
      series: [
        { type: 'bar', stack: 's', silent: true, itemStyle: { color: 'transparent' }, data: rows.map((x) => x.a) },
        { type: 'bar', stack: 's', barWidth: 16, itemStyle: { color: t["chart-line"], opacity: 0.8 }, data: rows.map((x) => x.left) },
        { type: 'bar', stack: 's', barWidth: 16, itemStyle: { color: t.accent, opacity: 0.8 }, data: rows.map((x) => x.right),
          markLine: { symbol: 'none', silent: true, animation: false, data: [{ xAxis: c, label: { formatter: `DCF ${fmtUsd(c, 0)}`, color: t.accent, fontSize: 11, position: 'start' }, lineStyle: { color: t.accent, type: 'solid' } }] } },
      ],
    }
  }, [t, r])
  const ref = useEChart(option)
  return (
    <section className="card">
      <h3>Tornado <span className="muted">value swing per input: grey bar = input low, teal bar = input high, at ±1 sd (or low/high), others at centre · % = share of variance</span></h3>
      <div ref={ref} className="chart" role="img" aria-label="Tornado chart of value sensitivity per input" />
    </section>
  )
}

function Breakeven({ r }: { r: MCResult }) {
  if (!r.breakeven) return null
  const rows = Object.entries(r.breakeven) as [MCVarName, ReverseSolve][]
  return (
    <section className="card">
      <h3>How wrong can I be? <span className="muted">what the market price implies, one assumption at a time</span></h3>
      <ul className="mc-be">
        {rows.map(([k, s]) => {
          const m = MC_VARS[k], u = m.unit
          return <li key={k}>{s.solved && s.implied != null
            ? <>Price implies {m.phrase} of <strong>{fmtU(s.implied, u)}</strong> <span className="muted">(yours {fmtU(s.current, u)})</span></>
            : <>{m.label}: no solution <span className="muted">(yours {fmtU(s.current, u)}){s.reason ? ` - ${s.reason}` : ''}</span></>}</li>
        })}
      </ul>
    </section>
  )
}

export function MonteCarloTab({ ticker, model = 'fcff' }: { ticker: string; model?: Model }) {
  const fcff = useAssumptions((s) => s.assumptions), ri = useRI((s) => s.assumptions)
  const a = model === 'ri' ? ri : fcff
  const mc = useMC()
  // first open for this ticker: fetch defaults, then run once
  useEffect(() => {
    if (!a || useMC.getState().ticker === ticker) return
    useMC.getState().start(ticker)
    void mcRun(ticker, model)
  }, [ticker, a, model])

  const key = mcKey(a, mc.config, mc.n, mc.seed)
  const stale = mc.result != null && isStale(mc.ranKey, key)
  const edited = isEdited(mc.config, mc.defaults)
  const recentre = edited && mc.defaultsKey !== JSON.stringify(a)
  const setCfg = (c: MCConfig) => mc.patch({ config: c })
  const r = mc.result
  return (
    <div className="dcf">
      <aside className="panel" aria-label="Distributions">
        <div className="mc-actions">
          <button type="button" className="primary" onClick={() => void mcRun(ticker, model)} disabled={mc.busy || !a}>
            {mc.busy && <span className="spinner" aria-hidden="true" />}Run simulation
          </button>
          <button type="button" disabled={mc.busy || !a} onClick={() => a && void mcReset(ticker, a, model)}>Reset distributions</button>
        </div>
        <div className="mc-nseed">
          <label>Draws <input className="num" type="number" min={500} max={50000} step={500} value={mc.n} onChange={(e) => mc.patch({ n: Math.min(50000, Math.max(500, Math.round(+e.target.value) || 500)) })} /></label>
          <label>Seed <input className="num" type="number" step={1} value={mc.seed} onChange={(e) => mc.patch({ seed: Math.round(+e.target.value) || 0 })} /></label>
        </div>
        {mc.config && <>
          {mc.config.variables.map((v) => <VarRow key={v.name} v={v} onChange={(nv) => setCfg(patchVar(mc.config!, v.name, nv))} />)}
          <CorrEditor cfg={mc.config} onChange={setCfg} />
        </>}
        {!mc.config && <div className="muted"><span className="spinner" aria-hidden="true" />Loading default distributions…</div>}
      </aside>
      <div className={`results ${mc.busy ? 'stale' : ''}`} aria-busy={mc.busy}>
        {mc.error && <div className="banner critical" role="alert">Simulation failed: {mc.error}{r ? '. Showing the last successful run.' : ''}</div>}
        {stale && !mc.busy && <div className="banner warn" role="status">
          Results are stale: {mc.ranKey && JSON.stringify(JSON.parse(mc.ranKey)[0]) !== JSON.stringify(a) ? 'the assumptions' : 'the distributions'} changed since the last run. Press <strong>Run simulation</strong> to update.
          {recentre && ' Your edited distributions stay centred on the earlier assumptions; use Reset distributions to re-centre them.'}
        </div>}
        {!r && !mc.error && <div className="state"><span className="spinner" aria-hidden="true" />Running simulation…</div>}
        {r && <>
          <Headline r={r} />
          <Histogram r={r} />
          <div className="mc-two">
            <PercentileTable r={r} />
            <Tornado r={r} />
          </div>
          <Breakeven r={r} />
          {(r.warnings.length > 0) && <ul className="warnings">{r.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>}
          <p className="muted mc-caveat">
            Median terminal value share {fmtPct(r.median_tv_share, 0)} · {fmtPct(r.rejection_rate, 1)} of draws rejected as infeasible.
            The spread reflects the uncertainty you entered, not the market&apos;s.
          </p>
        </>}
      </div>
    </div>
  )
}
