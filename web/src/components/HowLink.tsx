import { CircleHelp } from 'lucide-react'
import { Link, useInRouterContext } from 'react-router-dom'
import { cn } from '@/lib/utils'
import type { MethodAnchor } from '../methodAnchors'

/** Small "how is this computed" link next to a headline number; 24 px hit area around a 14 px icon.
 *  Outside a router (isolated component tests) it degrades to a plain link. */
export function HowLink({ to, what, className }: { to: MethodAnchor; what: string; className?: string }) {
  const routed = useInRouterContext()
  const label = `How ${what} is computed`
  const href = `/methodology#${to}`
  const cls = cn('inline-flex size-6 items-center justify-center rounded align-middle text-muted-foreground outline-ring hover:text-primary focus-visible:outline-2', className)
  const icon = <CircleHelp className="size-3.5" aria-hidden="true" />
  return routed
    ? <Link to={href} aria-label={label} title={label} className={cls}>{icon}</Link>
    : <a href={href} aria-label={label} title={label} className={cls}>{icon}</a>
}
