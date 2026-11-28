/** Shown while company histories are still being built: the numbers on the page are partial and keep changing until the bar is full. */
export function Warmup({ ready, total, note }: { ready: number; total: number; note?: string }) {
  const pct = total ? Math.round((ready / total) * 100) : 0
  return (
    <div className="rounded-md border bg-muted/30 px-3 py-2 text-sm" role="status">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span><b>Partial results.</b> Preparing company histories: {ready} of {total} ready.</span>
        <span className="tabular-nums text-muted-foreground">{pct}%</span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-border" aria-hidden>
        <div className="h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-1.5 text-[.8rem] text-muted-foreground">The numbers below use only the companies that are ready, so they keep changing until all are. {note}</p>
    </div>
  )
}
