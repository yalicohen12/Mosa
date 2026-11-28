import type { Rerun } from '../api/types'
import { fmtSignedPct, fmtUsd } from '../format'

const signedUsd = (n: number) => `${n > 0 && Math.abs(n) >= 0.005 ? '+' : ''}${fmtUsd(n)}`
const day = (iso: string) => new Date(iso).toLocaleDateString('en-US', { dateStyle: 'medium' })

/** Waterfall from the snapshot's value to the same thesis on today's data, plus the margin-of-safety change split into
 * value and price. Bars are scaled to the largest move; blue raises the value, orange lowers it (verdict colours). */
export function RerunWaterfall({ r }: { r: Rerun }) {
  const rows = [
    { key: 'then', label: `Then (${day(r.created_at)})`, value: r.then.value_per_share, delta: null as number | null },
    ...r.steps.map((s) => ({ key: s.group, label: s.label, value: s.value_after, delta: s.delta })),
    { key: 'now', label: 'Now, same thesis', value: r.now.value_per_share, delta: null as number | null },
  ]
  const max = Math.max(...r.steps.map((s) => Math.abs(s.delta)), 1e-9)
  const total = r.now.value_per_share - r.then.value_per_share
  return (
    <div className="mt-2 rounded-md border border-border p-3 text-[.86rem]" aria-label={`Why the value moved since ${day(r.created_at)}`}>
      <p className="mb-2">
        Value per share {fmtUsd(r.then.value_per_share)} → <strong>{fmtUsd(r.now.value_per_share)}</strong> ({signedUsd(total)}) with the same assumptions on today's data.
      </p>
      <table className="w-full tabular-nums">
        <tbody>
          {rows.map((x) => (
            <tr key={x.key} className={x.delta == null ? 'font-medium' : ''}>
              <td className="py-0.5 pr-2">{x.label}</td>
              <td className="w-[40%] py-0.5">
                {x.delta != null && (
                  <div className="relative h-3" aria-hidden>
                    <div className={`absolute top-0 h-3 rounded-sm ${x.delta >= 0 ? 'left-1/2 bg-[var(--undervalued)]' : 'right-1/2 bg-[var(--overvalued)]'}`}
                      style={{ width: `${(Math.abs(x.delta) / max) * 50}%` }} />
                    <div className="absolute left-1/2 top-0 h-3 w-px bg-border" />
                  </div>
                )}
              </td>
              <td className="py-0.5 text-right">{x.delta == null ? fmtUsd(x.value) : signedUsd(x.delta)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {r.mos_value_effect != null && r.mos_price_effect != null && (
        <p className="mt-2 text-muted-foreground">
          Margin of safety {fmtSignedPct(r.then.margin_of_safety, 0)} → {fmtSignedPct(r.now.margin_of_safety, 0)}: {fmtSignedPct(r.mos_value_effect, 1)} from the value, {fmtSignedPct(r.mos_price_effect, 1)} from the price ({fmtUsd(r.then.price)} → {fmtUsd(r.now.price)}).
        </p>
      )}
      <p className="mt-1 text-muted-foreground">Today's default assumptions would give {fmtUsd(r.defaults_value_now)}.</p>
      {r.notes.map((n) => <p key={n} className="mt-1 text-[.82rem] text-[var(--warn,inherit)]">{n}</p>)}
      <p className="mt-1 text-[.78rem] text-muted-foreground">Inputs are swapped one group at a time in this order, so each step is measured on top of the ones above it.</p>
    </div>
  )
}
