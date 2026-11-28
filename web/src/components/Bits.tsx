import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'
import type { TermId } from '../glossary'
import { Term } from './Term'
import { fmtPct } from '../format'
import { PENDING_DELAY_MS } from '../motion/tokens'
import { marketStance, STANCE_TEXT } from '../reverse'
import { useDelayedFlag } from '../motion/useDelayedFlag'

/** Small uppercase heading of a side panel. */
export const PanelTitle = ({ children }: { children: ReactNode }) => <h2 className="text-base font-semibold uppercase tracking-wider text-muted-foreground">{children}</h2>

/** Quiet secondary text, used inline after headings and labels. */
export const Sub = ({ children, className }: { children: ReactNode; className?: string }) => <span className={cn('text-[.85em] font-normal text-muted-foreground', className)}>{children}</span>

export type BridgeRow = [label: string, value: ReactNode, total?: boolean, term?: TermId]

/** Two-column summary table (label left, number right); `total` rows are bold with a rule above. */
export function BridgeTable({ rows, label }: { rows: BridgeRow[]; label: string }) {
  return (
    <Table aria-label={label}>
      <TableBody>
        {rows.map(([l, v, total, term]) => (
          <TableRow key={l} className="border-0">
            <TableHead scope="row" className={cn('px-0 py-[3px] text-left font-normal', total && 'border-t border-border font-bold')}>{term ? <Term id={term}>{l}</Term> : l}</TableHead>
            <TableCell className={cn('px-0 py-[3px]', total && 'border-t border-border font-bold')}>{v}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

/** How much of the value comes from the terminal value; amber and flagged above `warnAt`. */
export function TvBar({ share, warnAt, text, aria }: { share: number; warnAt: number; text: ReactNode; aria: string }) {
  const high = share > warnAt
  return (
    <div className="mt-3">
      <div className="text-muted-foreground">{text} {high && <Badge variant="warn">high</Badge>}</div>
      <div className="mt-1 h-2 overflow-hidden rounded bg-border" role="img" aria-label={aria}>
        <div className={cn('h-full', high ? 'bg-warn' : 'bg-primary')} style={{ width: `${Math.min(100, Math.max(0, share) * 100)}%` }} />
      </div>
    </div>
  )
}

/** Reverse-valuation table: what the price implies against the user's assumption, as a neutral arrowed delta. */
export function ReverseTable({ rows, label }: { rows: { key: string; label: string; implied: number | null; current: number; note?: string; delta: number | null /* percentage points */ }[]; label: string }) {
  return (
    <Table aria-label={label}>
      <thead><tr className="border-b border-border">
        <TableHead scope="col" className="px-2 py-1">Variable</TableHead><TableHead scope="col">Market-implied</TableHead><TableHead scope="col">Yours</TableHead><TableHead scope="col">Δ</TableHead>
      </tr></thead>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={r.key}>
            <TableHead scope="row" className="px-2 py-[5px] text-left">{r.label}</TableHead>
            {r.implied != null && r.delta != null
              ? <><TableCell className="py-[5px]">{fmtPct(r.implied, 2)}</TableCell><TableCell className="py-[5px]">{fmtPct(r.current, 2)}</TableCell><TableCell className="py-[5px]">{r.delta > 0 ? '▲' : '▼'} {Math.abs(r.delta).toFixed(2)} pt <Sub className="block">{STANCE_TEXT[marketStance(r.key, r.delta)]}</Sub></TableCell></>
              : <><TableCell className="py-[5px] text-muted-foreground">{r.note ?? 'No solution'}</TableCell><TableCell className="py-[5px]">{fmtPct(r.current, 2)}</TableCell><TableCell /></>}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

/** One-of-many choice as a segmented control (Radix toggle group: radio semantics, arrow keys; a click on the active segment keeps it). */
export function Segmented<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <ToggleGroup type="single" aria-label={label} value={value} onValueChange={(v) => v && onChange(v as T)}>
      {options.map(([v, l]) => <ToggleGroupItem key={v} value={v}>{l}</ToggleGroupItem>)}
    </ToggleGroup>
  )
}

/** Collapsible group in the assumptions panel (native disclosure: keyboard and screen-reader friendly for free). */
export function Section({ title, children }: { title: ReactNode; children: ReactNode }) {
  return <details open className="border-t border-border py-2"><summary className="cursor-pointer py-1 font-semibold">{title}</summary>{children}</details>
}

/** Labelled on/off control: Switch for settings that apply immediately, Checkbox for options. */
export function ToggleField({ id, checked, onChange, kind = 'checkbox', children, title }: { id: string; checked: boolean; onChange: (v: boolean) => void; kind?: 'checkbox' | 'switch'; children: ReactNode; title?: string }) {
  const C = kind === 'switch' ? Switch : Checkbox
  return (
    <div className="flex items-center gap-2 py-1.5 text-[.88rem]" title={title}>
      <C id={id} checked={checked} onCheckedChange={(v) => onChange(v === true)} />
      <Label htmlFor={id} className="cursor-pointer">{children}</Label>
    </div>
  )
}

/** Assumptions panel on the left, results on the right (stacked below 1100 px). */
export const Split = ({ children }: { children: ReactNode }) => <div className="grid grid-cols-1 items-start gap-4 min-[1100px]:grid-cols-[340px_minmax(0,1fr)]">{children}</div>

/** Results column. While a newer response is on its way (and only after PENDING_DELAY_MS, so fast answers never flash) a 2 px hairline sweeps along the top and the column eases to a light dim; opacity/transform only. */
export function ResultsCol({ stale, children }: { stale?: boolean; children: ReactNode }) {
  const pending = useDelayedFlag(!!stale, PENDING_DELAY_MS)
  return (
    <div className={cn('relative flex min-w-0 flex-col gap-3.5 transition-opacity duration-[220ms] ease-out motion-reduce:transition-none', pending && 'opacity-80')} aria-busy={stale}>
      {pending && (
        <div className="pointer-events-none absolute inset-x-0 -top-1 h-0.5 overflow-hidden rounded-full" role="presentation">
          <div className="h-full w-2/5 animate-[mosa-sweep_1.2s_var(--ease-out)_infinite] bg-primary motion-reduce:w-full motion-reduce:animate-none motion-reduce:opacity-40" />
        </div>
      )}
      {children}
    </div>
  )
}
