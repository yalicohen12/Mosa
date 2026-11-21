import { Card } from '@/components/ui/card'
import type { ValuationResult } from '../api/types'
import { epvSentence } from '../epv'
import { fmtUsd } from '../format'
import { Sub } from './Bits'
import { Term } from './Term'

/** No-growth anchor: earnings-power value vs growth value vs price, as a bar plus a sentence that carries the numbers. */
export function EarningsPowerCard({ result }: { result?: ValuationResult }) {
  const e = result?.epv
  if (!result || !e) return null
  const price = result.price
  const top = Math.max(result.value_per_share, price ?? 0, e.epv_per_share, 1e-9)
  const pct = (v: number) => `${Math.min(100, Math.max(0, (v / top) * 100))}%`
  const growth = Math.max(0, result.value_per_share - Math.max(0, e.epv_per_share))
  return (
    <Card className="p-4">
      <h3 className="text-[.95rem] font-semibold">
        <Term id="epv">Earnings-power value</Term> <Sub>what you pay for today's earnings vs for growth</Sub>
      </h3>
      <div className="relative mt-3 h-5 w-full overflow-hidden rounded bg-muted" aria-hidden="true">
        <div className="absolute inset-y-0 left-0 bg-primary/70" style={{ width: pct(Math.max(0, e.epv_per_share)) }} />
        <div className="absolute inset-y-0 bg-primary/25" style={{ left: pct(Math.max(0, e.epv_per_share)), width: pct(growth) }} />
        {price != null && <div className="absolute inset-y-[-2px] w-0.5 bg-foreground" style={{ left: pct(price) }} />}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[.8rem] text-muted-foreground" aria-hidden="true">
        <span><span className="mr-1 inline-block size-2.5 rounded-sm bg-primary/70 align-middle" />No-growth value {fmtUsd(e.epv_per_share)}</span>
        <span><span className="mr-1 inline-block size-2.5 rounded-sm bg-primary/25 align-middle" />Growth in the DCF {fmtUsd(e.growth_value_per_share)}</span>
        {price != null && <span><span className="mr-1 inline-block h-2.5 w-0.5 bg-foreground align-middle" /> Price {fmtUsd(price)}</span>}
      </div>
      <p className="mt-2 text-[.88rem]">{epvSentence(result)}</p>
    </Card>
  )
}
