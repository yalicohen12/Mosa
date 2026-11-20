import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { createSnapshot, listSnapshots } from '../api/client'
import type { Assumptions, RIAssumptions } from '../api/types'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { fmtUsd } from '../format'
import { notify } from '../lib/notify'
import { Sub } from './Bits'

const when = (iso: string) => new Date(iso).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })

/** Save the current assumptions as a dated snapshot (the server recomputes the value) and list earlier ones. */
export function SnapshotsCard({ ticker, assumptions }: { ticker: string; assumptions: Assumptions | RIAssumptions | null }) {
  const qc = useQueryClient()
  const [label, setLabel] = useState('')
  const list = useQuery({ queryKey: ['snapshots', ticker], queryFn: ({ signal }) => listSnapshots(ticker, signal), retry: false })
  const save = useMutation({
    mutationFn: (a: Assumptions | RIAssumptions) => createSnapshot(ticker, a, label.trim() || undefined),
    onSuccess: (s) => {
      setLabel('')
      void qc.invalidateQueries({ queryKey: ['snapshots', ticker] })
      void notify(`Snapshot saved: ${fmtUsd(s.value_per_share)} per share`, { kind: 'success' })
    },
    onError: (e) => { void notify(`Snapshot not saved: ${e instanceof Error ? e.message : 'error'}`, { kind: 'error' }) },
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (assumptions && !save.isPending) save.mutate(assumptions)
  }
  const rows = list.data ?? []
  return (
    <Card aria-labelledby="snapshots-title">
      <CardTitle id="snapshots-title">Snapshots <Sub>what this valuation said on a given day</Sub></CardTitle>
      <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
        <label htmlFor="snapshot-label" className="sr-only">Snapshot label (optional)</label>
        <Input id="snapshot-label" value={label} maxLength={80} placeholder="Label (optional)" onChange={(e) => setLabel(e.target.value)} className="max-w-64" />
        <Button type="submit" variant="outline" disabled={!assumptions || save.isPending}>{save.isPending ? 'Saving…' : 'Save snapshot'}</Button>
      </form>
      {list.isError && <p className="mt-2 text-[.85rem] text-muted-foreground">Snapshots are unavailable right now.</p>}
      {rows.length > 0 ? (
        <table className="mt-3 w-full text-[.88rem] tabular-nums">
          <thead><tr className="text-left text-muted-foreground"><th className="font-normal">Saved</th><th className="font-normal">Label</th><th className="text-right font-normal">Value</th><th className="text-right font-normal">Price then</th></tr></thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.id} className="border-t border-border">
                <td className="py-1">{when(s.created_at)}</td>
                <td className="py-1">{s.label ?? <span className="text-muted-foreground">–</span>}</td>
                <td className="py-1 text-right">{fmtUsd(s.value_per_share)}</td>
                <td className="py-1 text-right">{fmtUsd(s.price)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : list.isSuccess && <p className="mt-2 text-[.85rem] text-muted-foreground">No snapshots yet. Save one to compare against later.</p>}
    </Card>
  )
}
