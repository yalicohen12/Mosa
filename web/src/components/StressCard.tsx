import { LoaderCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { getStress } from '../api/client'
import type { Assumptions, StressReport } from '../api/types'
import { fmtPct, fmtSignedPct, fmtUsd, upsideClass } from '../format'
import { Sub } from './Bits'

const BASIS = { own_history: "from this company's own filings in that period", generic: 'generic shock (too little history)', market_only: 'market rates only' } as const

/** Macro stress tests (#108), keyed by ticker in the parent so a new company starts empty: the 2008, 2022-rates and 2020 templates valued on the current inputs. Run on demand (each
 *  template is a full valuation plus a Monte Carlo), marked stale when the inputs change, and any template can be
 *  applied as custom inputs (undoable from the scenario status). */
export function StressCard({ ticker, assumptions, onApply }: { ticker: string; assumptions: Assumptions | null; onApply: (a: Assumptions) => void }) {
  const [state, setState] = useState<{ report: StressReport | null; ranOn: string | null; busy: boolean; error: string | null }>({ report: null, ranOn: null, busy: false, error: null })
  const ctl = useRef<AbortController | null>(null)
  useEffect(() => () => ctl.current?.abort(), [])
  const key = JSON.stringify(assumptions)
  const run = async () => {
    if (!assumptions) return
    ctl.current?.abort()
    const c = new AbortController()
    ctl.current = c
    setState((s) => ({ ...s, busy: true, error: null }))
    try {
      const report = await getStress(ticker, assumptions, c.signal)
      if (!c.signal.aborted) setState({ report, ranOn: key, busy: false, error: null })
    } catch (e) {
      if (!c.signal.aborted) setState((s) => ({ ...s, busy: false, error: e instanceof Error ? e.message : String(e) }))
    }
  }
  const r = state.report
  const stale = r != null && state.ranOn !== key
  return (
    <Card>
      <CardTitle>Stress tests <Sub>your inputs under past shocks</Sub></CardTitle>
      <p className="mb-2 mt-0 text-[.9rem]">Replays the 2008 financial crisis, the 2022 rate shock and the 2020 pandemic on your current inputs: the revenue and margin hit the company took then, followed by its recovery, at that period&apos;s rates.</p>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Button onClick={() => void run()} disabled={state.busy || !assumptions}>
          {state.busy && <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}{r ? 'Run again' : 'Run stress tests'}
        </Button>
        {stale && !state.busy && <span role="status" className="text-[.85em] text-muted-foreground">Your inputs changed since this run.</span>}
      </div>
      {state.error && <Alert variant="critical" role="alert">Stress tests failed: {state.error}</Alert>}
      {r && (
        <Table aria-label="Stress test results">
          <thead><tr>
            <TableHead scope="col" className="text-left">Shock</TableHead>
            <TableHead scope="col">Value</TableHead>
            <TableHead scope="col">Change</TableHead>
            <TableHead scope="col">P(value &gt; price)</TableHead>
            <TableHead scope="col"><span className="sr-only">Apply</span></TableHead>
          </tr></thead>
          <TableBody>
            <TableRow>
              <TableHead scope="row" className="text-left font-normal">Your inputs</TableHead>
              <TableCell>{fmtUsd(r.base_value)}</TableCell><TableCell>–</TableCell>
              <TableCell>{r.base_prob_above_price == null ? '–' : fmtPct(r.base_prob_above_price, 0)}</TableCell><TableCell />
            </TableRow>
            {r.results.map((x) => (
              <TableRow key={x.plan.template}>
                <TableHead scope="row" className="text-left font-normal">
                  <details>
                    <summary className="cursor-pointer">{x.plan.label}</summary>
                    <p className="m-0 mt-1 max-w-[52ch] text-[.85rem] text-muted-foreground">{x.plan.description} Basis: {BASIS[x.plan.basis]}.{x.plan.notes.length ? ` ${x.plan.notes.join(' ')}` : ''}</p>
                  </details>
                </TableHead>
                <TableCell>{fmtUsd(x.value)}</TableCell>
                <TableCell className={upsideClass(x.value_change_pct)}>{x.value_change_pct == null ? '–' : fmtSignedPct(x.value_change_pct, 0)}</TableCell>
                <TableCell>{x.prob_above_price == null ? '–' : fmtPct(x.prob_above_price, 0)}</TableCell>
                <TableCell><Button variant="link" size="sm" onClick={() => onApply(x.assumptions)} aria-label={`Use the ${x.plan.label} inputs`}>Use inputs</Button></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {r && <Sub className="mt-2 block">Scenarios for orientation, not forecasts. &ldquo;Use inputs&rdquo; loads a shock as your inputs; Undo in the scenario status restores yours.</Sub>}
    </Card>
  )
}
