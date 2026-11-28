import { memo } from 'react'
import { Card, CardTitle } from '@/components/ui/card'
import type { HistoryRow, ValuationResult } from '../api/types'
import { impliedStory } from '../story'

/** "What the price implies" (#12): the reverse DCF set against the company's own record, in at most two sentences.
 *  Hidden while there is no reverse solve (no price, or a drag in progress), never shown as an error. */
export const ImpliedStory = memo(function ImpliedStory({ r, history }: { r?: ValuationResult; history: HistoryRow[] }) {
  const lines = impliedStory(r?.price, r?.reverse, history, r?.wacc)
  if (!lines.length) return null
  return (
    <Card>
      <CardTitle>What the price implies</CardTitle>
      <div className="flex flex-col gap-1.5">
        {lines.map((l) => <p key={l.key} className="m-0">{l.text}</p>)}
      </div>
    </Card>
  )
})
