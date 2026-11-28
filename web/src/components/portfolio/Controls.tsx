import { useEffect, useState, type ReactNode } from 'react'
import type { PortfolioParams, Scope, Universe } from '../../api/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

const num = (e: { currentTarget: HTMLInputElement }) => e.currentTarget.valueAsNumber
const pctBox = (v: number) => Math.round(v * 1000) / 10
const clampPct = (v: number) => Math.min(1, Math.max(0, v / 100))

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="flex items-center justify-between gap-3 text-sm">
      <span>{label}{hint && <span className="block text-[.72rem] text-muted-foreground">{hint}</span>}</span>
      <span className="flex shrink-0 items-center gap-1.5">{children}</span>
    </label>
  )
}

const small = 'h-8 w-[4.5rem] text-right'

/** What to test (market or tickers) and the rule. Edits stay a draft until Run, so nothing recomputes mid-typing. */
const SCOPES: [Scope, string][] = [['all', 'Whole list'], ['sp500', 'S&P 500 only'], ['nasdaq100', 'Nasdaq 100 only'], ['both', 'S&P 500 or Nasdaq 100']]

const UNIVERSES: [Universe, string][] = [['unfiltered', 'Reliable today (no value filter)'], ['filtered', 'Reliable, value history within 0.5x-2x of today'], ['preregistered', 'Largest by 2015 revenue, chosen in advance']]

export function Controls({ p, scopes, onChange, today }: { p: PortfolioParams; scopes?: Record<string, number>; onChange: (p: PortfolioParams) => void; today?: boolean }) {
  const [d, setD] = useState(p)
  useEffect(() => setD(p), [p]) // a result clicked in "Compare settings" fills the form
  const set = (patch: Partial<PortfolioParams>) => setD((x) => ({ ...x, ...patch }))
  const dirty = JSON.stringify(d) !== JSON.stringify(p)
  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); onChange({ ...d, tickers: d.tickers.toUpperCase() }) }}>
      <div className="flex flex-col gap-2">
        <h3 className="text-[.72rem] font-medium uppercase tracking-wide text-muted-foreground">Stocks</h3>
        <label className="flex flex-col gap-1 text-sm">Which stocks
          <select aria-label="Scope" className="h-8 rounded-md border bg-background px-2 text-sm disabled:opacity-50" value={d.scope} disabled={!!d.tickers.trim()} onChange={(e) => set({ scope: e.currentTarget.value as Scope })}>
            {SCOPES.map(([v, label]) => <option key={v} value={v}>{label}{scopes?.[v] != null ? ` (${scopes[v]})` : ''}</option>)}
          </select>
        </label>
        {!today && <label className="flex flex-col gap-1 text-sm">Company list
          <select aria-label="Company list" className="h-8 rounded-md border bg-background px-2 text-sm disabled:opacity-50" value={d.universe} disabled={!!d.tickers.trim()} onChange={(e) => set({ universe: e.currentTarget.value as Universe })}>
            {UNIVERSES.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </select>
        </label>}
        {!today && <label className="flex items-start gap-2 text-sm"><input type="checkbox" aria-label="Only stocks that were in the S&P 500 at the time" className="mt-1" checked={!!d.pitMembers} disabled={!!d.tickers.trim()} onChange={(e) => set({ pitMembers: e.currentTarget.checked })} /><span>Only stocks that were in the S&P 500 at the time<span className="block text-[.72rem] text-muted-foreground">Buys only on days a stock was a member, with leavers included; ignores the list and scope above.</span></span></label>}
        <Input aria-label="Tickers" className="h-8" placeholder="or type tickers: AAPL, KO, XOM" value={d.tickers} onChange={(e) => set({ tickers: e.currentTarget.value })} />
      </div>
      <div className="flex flex-col gap-2.5">
        <h3 className="text-[.72rem] font-medium uppercase tracking-wide text-muted-foreground">Rule</h3>
        {!today && <label className="flex flex-col gap-1 text-sm">Strategy
          <select aria-label="Strategy" className="h-8 rounded-md border bg-background px-2 text-sm" value={d.invert ? 'inverse' : 'normal'} onChange={(e) => set({ invert: e.currentTarget.value === 'inverse' })}>
            <option value="normal">Buy cheap, sell expensive</option>
            <option value="inverse">The opposite: buy expensive, sell cheap (a check)</option>
          </select>
        </label>}
        <Row label="Buy when price is" hint={d.invert ? 'above value by' : 'below value by'}><Input aria-label="Buy below percent" type="number" min={0} max={100} step={5} className={small} value={pctBox(d.buy)} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ buy: clampPct(v) }) }} />%</Row>
        <Row label={today ? 'Exit target' : 'Sell when price is'} hint={today ? 'above value by (shown per pick)' : d.invert ? 'below value by' : 'above value by'}><Input aria-label="Sell above percent" type="number" min={0} max={100} step={5} className={small} value={pctBox(d.sell)} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ sell: clampPct(v) }) }} />%</Row>
      </div>
      <div className="flex flex-col gap-2.5">
        <h3 className="text-[.72rem] font-medium uppercase tracking-wide text-muted-foreground">Portfolio</h3>
        <Row label="Hold at most" hint="equal-sized positions"><Input aria-label="Slots" type="number" min={1} max={50} className={small} value={d.slots} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ slots: Math.min(50, Math.max(1, Math.round(v))) }) }} /></Row>
        <Row label="Per sector, at most" hint="blank = no limit"><Input aria-label="Sector cap" type="number" min={1} max={50} className={small} placeholder="any" value={d.sectorCap ?? ''} onChange={(e) => { const v = num(e); set({ sectorCap: Number.isFinite(v) && v >= 1 ? Math.round(v) : null }) }} /></Row>
        <Row label="Value moved less than" hint="over the past year, to buy (blank = any)"><Input aria-label="Stable value percent" type="number" min={0} max={500} step={10} className={small} placeholder="any" value={d.maxDrift == null ? '' : Math.round(d.maxDrift * 100)} onChange={(e) => { const v = num(e); set({ maxDrift: Number.isFinite(v) && v >= 0 ? v / 100 : null }) }} />%</Row>
        {!today && <Row label="Cost per trade" hint="each buy and each sell"><Input aria-label="Cost per trade percent" type="number" min={0} max={5} step={0.1} className={small} value={Math.round(d.cost * 1000) / 10} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ cost: Math.min(5, Math.max(0, v)) / 100 }) }} />%</Row>}
        <label className="flex flex-col gap-1 text-sm">When many are cheap, prefer
          <select aria-label="Ranking" className="h-8 rounded-md border bg-background px-2 text-sm" value={d.conviction} onChange={(e) => set({ conviction: Number(e.currentTarget.value) })}>
            <option value={0}>the deepest discount</option>
            <option value={1}>deep discount + safe bear case</option>
            <option value={3}>mostly a safe bear case</option>
          </select>
        </label>
      </div>
      <div className="flex flex-col gap-1">
        <Button type="submit" size="sm">{today ? 'Update portfolio' : 'Run backtest'}</Button>
        <p className="min-h-4 text-[.72rem] text-muted-foreground" aria-live="polite">{dirty ? 'Settings changed: press Run to apply.' : ''}</p>
      </div>
    </form>
  )
}
