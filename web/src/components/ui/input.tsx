import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export function Input({ className, type, ...props }: ComponentProps<'input'>) {
  return (
    <input
      type={type}
      className={cn(
        'h-8 w-full min-w-0 rounded-md border border-input bg-card px-2.5 text-sm text-foreground outline-ring placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-45 aria-invalid:border-destructive',
        className,
      )}
      {...props}
    />
  )
}
