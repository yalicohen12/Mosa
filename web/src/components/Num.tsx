import { fmtUsd } from '../format'

/** A number on screen. Plain text for now; the motion layer upgrades this one component (animated value) without touching callers. */
export function Num({ value, format = fmtUsd, className }: { value: number | null | undefined; format?: (n: number | null | undefined) => string; className?: string }) {
  return <span className={className}>{format(value)}</span>
}
