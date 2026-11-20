import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** Surface for a block of content; `as` picks the landmark element (section by default). */
export function Card({ as = 'section', className, ...props }: ComponentProps<'div'> & { as?: 'section' | 'div' | 'aside' }) {
  const C = as as 'div'
  return <C className={cn('rounded-[10px] border border-border bg-card px-4 py-3.5 text-card-foreground', className)} {...props} />
}

export function CardTitle({ className, ...props }: ComponentProps<'h3'>) {
  return <h3 className={cn('mb-2.5 text-[.95rem] font-semibold', className)} {...props} />
}
