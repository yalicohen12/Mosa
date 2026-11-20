import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// Domain meanings: warn = data warning (amber), critical = error, info = neutral note, ok = nothing to flag.
const badgeVariants = cva('inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-px text-xs outline-ring focus-visible:outline-2 focus-visible:outline-offset-2', {
  variants: {
    variant: {
      default: 'border-transparent bg-border text-foreground',
      outline: 'border-input bg-card text-foreground',
      ok: 'border-input bg-card text-muted-foreground',
      info: 'border-input bg-muted text-foreground',
      warn: 'border-warn bg-warn-bg text-warn',
      critical: 'border-destructive bg-destructive-bg text-destructive',
    },
  },
  defaultVariants: { variant: 'default' },
})

export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>['variant']>

export function Badge({ className, variant, asChild, ...props }: ComponentProps<'span'> & VariantProps<typeof badgeVariants> & { asChild?: boolean }) {
  const C = asChild ? Slot : 'span'
  return <C className={cn(badgeVariants({ variant }), className)} {...props} />
}
