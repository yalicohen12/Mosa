import { cn } from '@/lib/utils'
import { fmtIntl } from './format'
import { SPRING, type SpringConfig } from './tokens'
import { useSpring } from './useSpring'

interface Props {
  value: number | null | undefined
  /** Receives the in-flight value every frame; keep it cheap. Default: Intl, 0-2 decimals. */
  format?: (n: number) => string
  spring?: SpringConfig
  /** Rest threshold in value units: 0.005 for dollars, 0.00005 for fractions. */
  eps?: number
  className?: string
}

const dflt = (n: number) => fmtIntl(n, { maximumFractionDigits: 2 })

/** Number that glides to its new value (tabular figures, so width does not jitter). While moving it is aria-hidden: live regions announce only the settled text. */
export function AnimatedNumber({ value, format = dflt, spring = SPRING.settle, eps, className }: Props) {
  const shown = useSpring(value, spring, eps)
  if (shown == null) return <span className={cn('tabular-nums', className)}>–</span>
  return <span className={cn('tabular-nums', className)} aria-hidden={shown !== value || undefined}>{format(shown)}</span>
}
