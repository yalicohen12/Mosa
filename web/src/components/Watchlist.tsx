import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { getWatchlist, markSeen, unwatch, watch } from '../api/client'
import type { Watchlist, WatchRow } from '../api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { fmtPct, fmtUsd, mosClass } from '../format'
import { notify } from '../lib/notify'

const KEY = ['watchlist']
const day = (iso: string | null) => (iso ? new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString('en-US', { dateStyle: 'medium' }) : '–')
const errText = (e: unknown) => (e instanceof Error ? e.message : 'error')

const useWatchlist = () => useQuery({ queryKey: KEY, queryFn: ({ signal }) => getWatchlist(signal), retry: false, staleTime: 60_000 })

/** Add or remove the company from the watchlist (company page header). */
export function WatchButton({ ticker }: { ticker: string }) {
  const qc = useQueryClient()
  const list = useWatchlist()
  const watched = !!list.data?.rows.some((r) => r.ticker === ticker)
  const toggle = useMutation({
    mutationFn: async () => { if (watched) await unwatch(ticker); else await watch(ticker) },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: KEY })
      void notify(watched ? `Removed ${ticker} from your watchlist` : `Watching ${ticker}`, { kind: 'success' })
    },
    onError: (e) => { void notify(`Watchlist not updated: ${errText(e)}`, { kind: 'error' }) },
  })
  return (
    <Button size="sm" variant={watched ? 'outline' : 'ghost'} aria-pressed={watched} disabled={list.isPending || toggle.isPending}
      onClick={() => toggle.mutate()}>
      {watched ? <EyeOff aria-hidden /> : <Eye aria-hidden />}{watched ? 'Watching' : 'Watch'}
    </Button>
  )
}

type Sort = 'added' | 'mos'
const sorted = (rows: WatchRow[], by: Sort) =>
  by === 'added' ? rows : [...rows].sort((a, b) => (b.margin_of_safety ?? -Infinity) - (a.margin_of_safety ?? -Infinity))

/** The watchlist on the Search page: which companies are cheap now and which filed since you last looked. */
export function WatchlistPanel() {
  const qc = useQueryClient()
  const list = useWatchlist()
  const [by, setBy] = useState<Sort>('added')
  const seen = useMutation({
    mutationFn: markSeen,
    onSuccess: (row) => qc.setQueryData<Watchlist>(KEY, (w) => w && { ...w, rows: w.rows.map((r) => (r.ticker === row.ticker ? row : r)) }),
    onError: (e) => { void notify(`Not updated: ${errText(e)}`, { kind: 'error' }) },
  })
  const remove = useMutation({
    mutationFn: unwatch,
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
    onError: (e) => { void notify(`Not removed: ${errText(e)}`, { kind: 'error' }) },
  })
  const w = list.data
  if (list.isError) return <p className="mt-6 text-[.85rem] text-muted-foreground">Your watchlist is unavailable right now.</p>
  if (!w || w.rows.length === 0) return null
  return (
    <section aria-labelledby="watchlist-title" className="mt-8">
      <div className="mb-2 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 id="watchlist-title" className="text-lg font-semibold">Watchlist</h2>
        {w.theses > 0 && (
          <span className="text-[.85rem] text-muted-foreground" title="Watched companies whose latest snapshot is newer than their latest filing, or whose filing is under 30 days old">
            {w.kept_current} of {w.theses} theses current
          </span>
        )}
        <label className="ml-auto flex items-center gap-1.5 text-[.85rem] text-muted-foreground">
          Sort
          <select value={by} onChange={(e) => setBy(e.target.value as Sort)} className="rounded-md border border-input bg-card px-1.5 py-0.5 text-foreground">
            <option value="added">Order added</option>
            <option value="mos">Margin of safety</option>
          </select>
        </label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-[.88rem] tabular-nums">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="font-normal">Company</th>
              <th className="text-right font-normal">Price</th>
              <th className="text-right font-normal">Value</th>
              <th className="text-right font-normal">MoS</th>
              <th className="pl-3 font-normal">Last snapshot</th>
              <th className="font-normal"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {sorted(w.rows, by).map((r) => (
              <tr key={r.ticker} className="border-t border-border">
                <td className="py-1.5">
                  <Link to={`/c/${r.ticker}`} className="font-medium">{r.ticker}</Link>
                  {r.name && <span className="ml-1.5 text-muted-foreground">{r.name}</span>}
                  {r.new_filing && <Badge variant="outline" className="ml-2" title={`Filed ${day(r.latest_filing)}, after you last looked`}>New filing</Badge>}
                  {r.red_flags.length > 0 && (
                    <Badge variant="critical" className="ml-2" asChild>
                      <a href={r.red_flags[0].url} target="_blank" rel="noreferrer" title={r.red_flags.map((f) => `${f.filed}: ${f.title}`).join('\n')}
                        aria-label={`${r.red_flags.length} red-flag 8-K filing${r.red_flags.length > 1 ? 's' : ''} in the last year: ${r.red_flags.map((f) => `${f.title}, filed ${f.filed}`).join('; ')}. Opens the latest on EDGAR`}>
                        <span aria-hidden="true">⚑ </span>{r.red_flags.length > 1 ? `${r.red_flags.length} red flags` : 'Red flag'}
                      </a>
                    </Badge>
                  )}
                  {r.error && <span className="ml-2 text-[.8rem] text-muted-foreground">({r.error})</span>}
                </td>
                <td className="text-right">{fmtUsd(r.price)}</td>
                <td className="text-right">{fmtUsd(r.value)}</td>
                <td className={`text-right ${mosClass(r.margin_of_safety)}`}>{fmtPct(r.margin_of_safety, 0)}</td>
                <td className="pl-3">{r.last_snapshot_at ? <>{day(r.last_snapshot_at)} · {fmtUsd(r.last_snapshot_value)}</> : <span className="text-muted-foreground">none</span>}</td>
                <td className="whitespace-nowrap text-right">
                  {r.new_filing && <Button size="sm" variant="ghost" aria-label={`Mark ${r.ticker} filing as seen`} onClick={() => seen.mutate(r.ticker)}>Seen</Button>}
                  <Button size="sm" variant="ghost" aria-label={`Remove ${r.ticker} from watchlist`} onClick={() => remove.mutate(r.ticker)}>Remove</Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
