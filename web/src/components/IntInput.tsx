import { useState } from 'react'
import { Input } from '@/components/ui/input'
import { parseIntDraft } from '../intDraft'

/** Integer field that keeps what is typed and commits on blur or Enter (clamped), so typing "2000" is not rewritten
 *  keystroke by keystroke; an invalid draft reverts to the committed value. */
export function IntInput({ value, min, max, onCommit, label, className }: { value: number; min: number; max: number; onCommit: (n: number) => void; label: string; className?: string }) {
  const [draft, setDraft] = useState<string | null>(null)
  const commit = () => {
    if (draft == null) return
    const n = parseIntDraft(draft, min, max)
    if (n != null && n !== value) onCommit(n)
    setDraft(null)
  }
  return (
    <Input
      className={className} type="text" inputMode="numeric" aria-label={label} title={`${min.toLocaleString('en-US')} to ${max.toLocaleString('en-US')}`}
      value={draft ?? String(value)}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => { if (e.key === 'Enter') commit(); else if (e.key === 'Escape') setDraft(null) }}
    />
  )
}
