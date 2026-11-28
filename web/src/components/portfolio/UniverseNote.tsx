import type { Universe } from '../../api/client'
import { PitNote } from './PitNote'

export const UNIVERSES: [Universe, string][] = [['unfiltered', 'Reliable today (no value filter)'], ['filtered', 'Reliable, value history within 0.5x-2x of today'], ['preregistered', 'Largest by 2015 revenue, chosen in advance'], ['sp500_all', 'All S&P 500 (no reliability filter)']]

const LIST: Record<string, string> = { unfiltered: 'companies Mosa rates reliable today', filtered: 'companies Mosa rates reliable today whose value history stays within 0.5x-2x of today\'s value', preregistered: 'the largest companies by 2015 revenue that still have a ticker', sp500_all: 'every current S&P 500 member, with no reliability filter' }
const n = (v: unknown) => (typeof v === 'number' ? v : null)

/** The company list is picked with hindsight; say how, and how many names each step removed or skipped. */
export function UniverseNote({ u, used, delisted }: { u: Record<string, unknown>; used: number; delisted: string[] }) {
  if (u.pit) return <PitNote pit={u.pit as Record<string, unknown>} />
  const cand = n(u.candidates), nr = n(u.removed_not_reliable_fcff), pit = n(u.removed_pit_over_live), sc = n(u.removed_by_scope)
  const req = n(u.requested), built = n(u.built), why = Object.entries((u.skipped_by_reason ?? {}) as Record<string, number>)
  const all = u.mode === 'sp500_all'
  return (
    <p className="text-sm text-muted-foreground" data-testid="universe-note">
      List: {LIST[String(u.mode)] ?? 'custom'} ({used} here). <b className="text-foreground">Survivorship bias:</b>{' '}
      {all ? "today's index membership only: companies that left the S&P 500 (acquired, delisted, demoted) are absent, and membership is not point-in-time. There is no reliability filter: a company stays in even if some quarters cannot be valued (those points are skipped, and a value older than 135 days is not used)"
        : 'only companies that trade today are in it; failed or acquired companies are missing'}
      {req != null && built != null && <>. Of {req} companies, {built} have a value history{why.length > 0 && <>; skipped: {why.map(([k, c]) => `${c} ${k}`).join('; ')}</>}</>}
      {cand != null && nr != null && <>. Removed before this list: {nr} of {cand} candidates (not reliable or not valued by the cash-flow model)</>}
      {pit != null && <>; {pit} more whose old value disagreed with today's by more than 2x (a filter applied after the fact)</>}
      {sc ? <>; {sc} outside the chosen index (today's members)</> : null}
      . {delisted.length > 0 ? `${delisted.length} stopped trading in the window (${delisted.slice(0, 5).join(', ')}${delisted.length > 5 ? ', ...' : ''}) and are counted as a total loss.` : 'None of these stopped trading, as expected for a list of current tickers.'}
    </p>
  )
}
