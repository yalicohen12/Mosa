import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, createJournalEntry, deleteJournalEntry, listJournal, resolveJournalEntry } from '../api/client'
import type { JournalEntry } from '../api/types'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { fmtPct, fmtUsd } from '../format'
import { entryState, JOURNAL_KEY, parseProbability, reviewDefault, STATE_LABEL } from '../journal'
import { useMC } from '../store'
import { Sub } from './Bits'

const today = () => new Date().toISOString().slice(0, 10)

/** One journal row: thesis, stated probability, band, and the outcome buttons once you know. */
export function JournalRow({ e, showTicker = false }: { e: JournalEntry; showTicker?: boolean }) {
  const qc = useQueryClient()
  const done = () => qc.invalidateQueries({ queryKey: JOURNAL_KEY })
  const resolve = useMutation({ mutationFn: (o: boolean | null) => resolveJournalEntry(e.id, o), onSuccess: done })
  const remove = useMutation({ mutationFn: () => deleteJournalEntry(e.id), onSuccess: done })
  const st = entryState(e, today())
  return (
    <li className="border-t border-border py-2.5 first:border-t-0">
      <div className="flex flex-wrap items-baseline gap-x-2">
        {showTicker && <Link to={`/c/${e.ticker}`} className="font-semibold text-primary">{e.ticker}</Link>}
        <span className="flex-1">{e.thesis}</span>
        <span className="tabular-nums">{fmtPct(e.probability, 0)}</span>
        <span className="text-[.8rem] text-muted-foreground">{STATE_LABEL[st]}</span>
      </div>
      <div className="mt-1 text-[.8rem] text-muted-foreground">
        Written {e.created_at.slice(0, 10)} at {fmtUsd(e.price_at_entry)} · review {e.review_date}
        {e.mc_p10 != null && e.mc_p90 != null && <> · P10–P90 {fmtUsd(e.mc_p10)} to {fmtUsd(e.mc_p90)}</>}
        {e.band_hit != null && <> · price on review {fmtUsd(e.price_at_review)}: {e.band_hit ? 'inside the band' : 'outside the band'}</>}
      </div>
      <div className="mt-1.5 flex flex-wrap gap-2">
        {e.outcome == null ? (
          <>
            <Button size="sm" onClick={() => resolve.mutate(true)} disabled={resolve.isPending}>It held</Button>
            <Button size="sm" onClick={() => resolve.mutate(false)} disabled={resolve.isPending}>It did not hold</Button>
          </>
        ) : <Button size="sm" variant="ghost" onClick={() => resolve.mutate(null)} disabled={resolve.isPending}>Re-open</Button>}
        <Button size="sm" variant="ghost" onClick={() => remove.mutate()} disabled={remove.isPending} aria-label={`Delete thesis: ${e.thesis}`}>Delete</Button>
      </div>
    </li>
  )
}

/** Company-page card: write a thesis with a probability and a review date; the latest Monte Carlo band is attached. */
export function JournalCard({ ticker, value }: { ticker: string; value: number | null }) {
  const qc = useQueryClient()
  const mc = useMC((s) => s.result)
  const list = useQuery({ queryKey: [...JOURNAL_KEY, ticker], queryFn: ({ signal }) => listJournal(ticker, signal), retry: false })
  const [thesis, setThesis] = useState('')
  const [prob, setProb] = useState('60')
  const [review, setReview] = useState(() => reviewDefault(new Date()))
  const [err, setErr] = useState<string | null>(null)
  const tid = useId(), pid = useId(), rid = useId(), eid = useId()
  const p10 = mc?.percentiles.p10 ?? null, p90 = mc?.percentiles.p90 ?? null
  const create = useMutation({
    mutationFn: createJournalEntry,
    onSuccess: () => { setThesis(''); setErr(null); qc.invalidateQueries({ queryKey: JOURNAL_KEY }) },
    onError: (e) => setErr(e instanceof ApiError ? e.message : 'Could not save the thesis.'),
  })
  const submit = (ev: FormEvent) => {
    ev.preventDefault()
    const p = parseProbability(prob)
    if (!thesis.trim()) return setErr('Write the thesis in a sentence.')
    if (p == null) return setErr('Probability must be between 0% and 100%.')
    create.mutate({ ticker, thesis: thesis.trim(), probability: p, review_date: review, value: value ?? null,
      mc_p10: p10 != null && p90 != null && p10 > 0 && p10 < p90 ? p10 : null, mc_p90: p10 != null && p90 != null && p10 > 0 && p10 < p90 ? p90 : null })
  }
  const field = 'rounded-md border border-input bg-background px-2 py-1.5'
  return (
    <Card className="p-4">
      <CardTitle>Decision journal <Sub>write down what you expect, check it later</Sub></CardTitle>
      <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3" noValidate aria-describedby={err ? eid : undefined}>
        <label htmlFor={tid} className="flex min-w-[16rem] flex-1 flex-col gap-1 text-sm">Thesis
          <input id={tid} className={field} value={thesis} maxLength={500} placeholder="e.g. Margins return to 30% within a year" onChange={(e) => setThesis(e.target.value)} />
        </label>
        <label htmlFor={pid} className="flex flex-col gap-1 text-sm">Probability it holds
          <span className="flex items-center gap-1"><input id={pid} inputMode="decimal" className={`${field} w-20 text-right tabular-nums`} value={prob} onChange={(e) => setProb(e.target.value)} />%</span>
        </label>
        <label htmlFor={rid} className="flex flex-col gap-1 text-sm">Review on
          <input id={rid} type="date" className={field} value={review} min={today()} onChange={(e) => setReview(e.target.value)} />
        </label>
        <Button type="submit" variant="default" disabled={create.isPending}>Log thesis</Button>
      </form>
      <p className="mt-1.5 text-[.8rem] text-muted-foreground">
        {p10 != null && p90 != null ? `Attaches your latest Monte Carlo band (P10 ${fmtUsd(p10)} to P90 ${fmtUsd(p90)}); on the review date Mosa checks whether the price landed inside it.` : 'Run Monte Carlo first to attach its P10–P90 band, which Mosa checks against the price on the review date.'}
      </p>
      <div aria-live="polite">{err && <p id={eid} className="mt-2 text-sm text-destructive">{err}</p>}</div>
      {list.data && list.data.length > 0 && <ul className="mt-2">{list.data.map((e) => <JournalRow key={e.id} e={e} />)}</ul>}
      <p className="mt-2 text-[.8rem]"><Link to="/journal" className="text-primary underline underline-offset-2">All theses and your calibration</Link></p>
    </Card>
  )
}
