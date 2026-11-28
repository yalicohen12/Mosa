/** Universe note for the point-in-time S&P 500 mode: what could be priced and valued, what could not and why, and the bias that remains. */
export function PitNote({ pit }: { pit: Record<string, unknown> }) {
  const n = (v: unknown) => (typeof v === 'number' ? v : 0)
  const reasons = Object.entries((pit.skipped_reasons ?? {}) as Record<string, number>)
  return (
    <p className="text-sm text-muted-foreground" data-testid="universe-note">
      <b className="text-foreground">Only stocks that were in the S&P 500 at the time.</b> {n(pit.ever_members)} names were members at some point in the window; {n(pit.used)} could be priced and valued
      ({n(pit.leavers_used)} of {n(pit.leavers)} that have since left the index){n(pit.pending) > 0 ? `; ${n(pit.pending)} still being prepared` : ''}.
      {n(pit.skipped) > 0 && <> Left out, not guessed: {n(pit.skipped)}{reasons.length ? ` (${reasons.map(([k, v]) => `${v} ${k}`).join('; ')})` : ''}.</>}{' '}
      {String(pit.bias ?? '')}
    </p>
  )
}
