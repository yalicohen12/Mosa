import { useEffect, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert } from '@/components/ui/alert'
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { useTickerSearch } from '../hooks'
import { pickTicker } from '../search'

/**
 * Ticker search as an ARIA combobox (cmdk: role=combobox input, listbox, aria-activedescendant, Up/Down/Home/End).
 * Fix for the stale-hit Enter bug (#93) at the root: hits of an older query are never rendered, so they can never be
 * highlighted or chosen. While the answer is pending Enter opens what was typed; once settled the highlight starts on
 * `pickTicker` (exact match first, else the top hit) and the arrow keys move it.
 * `idle` is shown while nothing is typed (recent tickers).
 */
export function SearchCombobox({ autoFocus, idle }: { autoFocus?: boolean; idle?: ReactNode }) {
  const [q, setQ] = useState('')
  const nav = useNavigate()
  const { data, isFetching, error, settled } = useTickerSearch(q)
  const typed = q.trim()
  const best = settled ? pickTicker(q, data, true) : ''
  // the best match is listed first, so the combobox's own "first item is active" rule agrees with pickTicker
  const hits = settled ? [...(data ?? [])].sort((a, b) => Number(b.ticker === best) - Number(a.ticker === best)) : []
  const [active, setActive] = useState('')
  const key = hits.map((h) => h.ticker).join()
  useEffect(() => { setActive(best) }, [best, key])
  const open = (t: string) => { if (t) nav(`/c/${t}`) }
  return (
    <>
      <Command
        shouldFilter={false} loop label="Search ticker or company" value={active} onValueChange={setActive}
        onKeyDown={(e) => { if (e.key === 'Enter' && !hits.length && !e.nativeEvent.isComposing) { e.preventDefault(); open(pickTicker(q, data, settled)) } }}
      >
        <CommandInput autoFocus={autoFocus} aria-label="Search ticker or company" placeholder="AAPL, Apple…" value={q} onValueChange={setQ} />
        {typed && (
          <CommandList aria-busy={isFetching}>
            {!settled && !error && <div role="status" className="px-3 py-3 text-sm text-muted-foreground">Searching…</div>}
            {settled && hits.length === 0 && <CommandEmpty>No matches. Enter opens {typed.toUpperCase()} anyway.</CommandEmpty>}
            {hits.map((h) => (
              <CommandItem key={h.ticker} value={h.ticker} onSelect={() => open(h.ticker)}>
                <strong>{h.ticker}</strong> <span className="text-[.85em] text-muted-foreground">{h.name}</span>
              </CommandItem>
            ))}
          </CommandList>
        )}
      </Command>
      {!typed && idle}
      {error && <Alert variant="critical" role="alert">Search failed: {error.message}</Alert>}
    </>
  )
}
