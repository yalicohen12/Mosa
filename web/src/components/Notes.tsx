import type { Reliability } from '../api/types'
import { badgeLevel, badgeText, noteCount, SEVERITY_LABEL, type Note } from '../dataQuality'
import { Alert } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

/** Header badge; links to the panel so the notes are one keystroke away. */
export function DataQualityBadge({ notes, reliability }: { notes: Note[]; reliability?: Reliability | null }) {
  const lvl = badgeLevel(notes, reliability)
  const text = badgeText(notes, reliability)
  if (lvl === 'ok') return <Badge variant="ok" className="ml-1.5">{text}</Badge>
  return <Badge asChild variant={lvl} className="ml-1.5 no-underline"><a href="#data-notes">{text}</a></Badge>
}

/** Backend reliability verdict (if the API sends one): a banner for low / unusable, nothing otherwise. */
export function ReliabilityBanner({ reliability }: { reliability?: Reliability | null }) {
  if (!reliability || reliability.level === 'ok') return null
  const bad = reliability.level === 'unusable'
  return (
    <Alert variant={bad ? 'critical' : 'warn'} role={bad ? 'alert' : 'status'}>
      <strong>{bad ? 'This valuation is not reliable.' : 'Low-confidence valuation.'}</strong>{' '}
      {bad ? 'The underlying data is too weak to base a decision on.' : 'Treat the numbers as rough.'}
      {reliability.reasons.length > 0 && <ul className="mt-1.5 list-disc pl-5">{reliability.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
    </Alert>
  )
}

const SEV_TEXT = { critical: 'text-destructive', warn: 'text-warn', info: 'text-muted-foreground' } as const

/** Warnings and critical items are always visible; background notes fold away. */
export function WarningsPanel({ notes }: { notes: Note[] }) {
  if (!notes.length) return null
  const loud = notes.filter((n) => n.severity !== 'info')
  const quiet = notes.filter((n) => n.severity === 'info')
  const item = (n: Note) => (
    <li key={n.key} className="flex items-baseline gap-2.5">
      <span className={cn('min-w-[4.8rem] flex-none text-xs font-bold uppercase tracking-wide', SEV_TEXT[n.severity])}>{SEVERITY_LABEL[n.severity]}</span>
      <span>
        <strong>{n.label}.</strong> {n.msg}
        {n.why && <span className="mt-0.5 block text-[.85em] text-muted-foreground">{n.why}{n.affects?.length ? <> Affects: {n.affects.join(', ')}.</> : null}</span>}
      </span>
    </li>
  )
  const list = (xs: Note[]) => <ul className="mt-1.5 grid list-none gap-1.5 p-0">{xs.map(item)}</ul>
  const worst = loud.some((n) => n.severity === 'critical') ? 'critical' : loud.length ? 'warn' : 'default'
  return (
    <Alert asChild variant={worst}>
      <section id="data-notes" aria-label="Data notes" tabIndex={-1}>
        {loud.length > 0 && <>
          <h2 className="mb-1 text-[.95rem] font-semibold">What to check before relying on this</h2>
          {list(loud)}
        </>}
        {quiet.length > 0 && (
          <details className={loud.length ? 'mt-2' : ''}>
            <summary className="cursor-pointer">{noteCount(quiet.length)}{loud.length ? ' (background)' : ''}</summary>
            {list(quiet)}
          </details>
        )}
      </section>
    </Alert>
  )
}
