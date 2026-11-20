import type { Reliability } from '../api/types'
import { badgeLevel, SEVERITY_LABEL, type Note } from '../dataQuality'

const NOUN = { info: 'data note', warn: 'data warning', critical: 'critical data issue' } as const

/** Header badge; links to the panel so the notes are one keystroke away. */
export function DataQualityBadge({ notes, reliability }: { notes: Note[]; reliability?: Reliability | null }) {
  const lvl = badgeLevel(notes, reliability)
  if (lvl === 'ok') return <span className="badge dq ok">Data OK</span>
  const n = notes.filter((x) => x.severity === lvl).length
  const text = reliability?.level === 'unusable' ? 'Unreliable data' : reliability?.level === 'low' ? 'Low confidence' : `${n} ${NOUN[lvl]}${n === 1 ? '' : 's'}`
  return <a href="#data-notes" className={`badge dq ${lvl}`}>{text}</a>
}

/** Backend reliability verdict (if the API sends one): a banner for low / unusable, nothing otherwise. */
export function ReliabilityBanner({ reliability }: { reliability?: Reliability | null }) {
  if (!reliability || reliability.level === 'ok') return null
  const bad = reliability.level === 'unusable'
  return (
    <div className={`banner ${bad ? 'critical' : 'warn'}`} role={bad ? 'alert' : 'status'}>
      <strong>{bad ? 'This valuation is not reliable.' : 'Low-confidence valuation.'}</strong>{' '}
      {bad ? 'The underlying data is too weak to base a decision on.' : 'Treat the numbers as rough.'}
      {reliability.reasons.length > 0 && <ul>{reliability.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
    </div>
  )
}

/** Warnings and critical items are always visible; background notes fold away. */
export function WarningsPanel({ notes }: { notes: Note[] }) {
  if (!notes.length) return null
  const loud = notes.filter((n) => n.severity !== 'info')
  const quiet = notes.filter((n) => n.severity === 'info')
  const item = (n: Note) => (
    <li key={n.key} className={`note ${n.severity}`}>
      <span className="note-sev">{SEVERITY_LABEL[n.severity]}</span>
      <span><strong>{n.label}.</strong> {n.msg}</span>
    </li>
  )
  const worstCls = loud.some((n) => n.severity === 'critical') ? 'critical' : loud.length ? 'warn' : ''
  return (
    <section id="data-notes" className={`banner notes ${worstCls}`} aria-label="Data notes" tabIndex={-1}>
      {loud.length > 0 && <>
        <h2>What to check before relying on this</h2>
        <ul className="note-list">{loud.map(item)}</ul>
      </>}
      {quiet.length > 0 && (loud.length
        ? <details><summary>{quiet.length} background note{quiet.length > 1 ? 's' : ''}</summary><ul className="note-list">{quiet.map(item)}</ul></details>
        : <details><summary>{quiet.length} data note{quiet.length > 1 ? 's' : ''} (no problems found)</summary><ul className="note-list">{quiet.map(item)}</ul></details>)}
    </section>
  )
}
