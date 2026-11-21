import { changeMyMind, type Breakeven } from '../narrative'

/** "What would change my mind" (#99): the reverse solves as plain sentences, the most fragile assumption first.
 *  Renders nothing when there is no price or no solve, so a missing breakeven is never shown as an error. */
export function ChangeMyMind({ price, rows, className }: { price: number | null; rows: Breakeven[]; className?: string }) {
  const lines = changeMyMind(price, rows)
  if (!lines.length) return null
  return (
    <section aria-label="What would change my mind" className={className}>
      <h3 className="m-0 mb-1 text-[.95rem] font-semibold">What would change my mind</h3>
      <ul className="m-0 grid list-disc gap-1 pl-5">
        {lines.map((s) => <li key={s}>{s}</li>)}
      </ul>
    </section>
  )
}
