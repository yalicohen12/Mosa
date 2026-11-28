import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

const alertVariants = cva('my-2.5 rounded-lg border px-3.5 py-2.5 text-sm', {
  variants: { variant: { default: 'border-border bg-card', warn: 'border-warn bg-warn-bg', critical: 'border-destructive bg-destructive-bg' } },
  defaultVariants: { variant: 'default' },
})

/** Callout box. The caller sets role: `alert` for errors, `status` for polite notices. */
export function Alert({ className, variant, asChild, ...props }: ComponentProps<'div'> & VariantProps<typeof alertVariants> & { asChild?: boolean }) {
  const C = asChild ? Slot : 'div'
  return <C className={cn(alertVariants({ variant }), className)} {...props} />
}
