import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export const buttonVariants = cva(
  'inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-md text-sm font-medium transition-colors outline-ring focus-visible:outline-2 focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-45 [&_svg]:size-4 [&_svg]:shrink-0',
  {
    variants: {
      variant: {
        default: 'bg-primary font-semibold text-primary-foreground hover:bg-primary/90',
        outline: 'border border-input bg-card text-foreground hover:bg-accent',
        ghost: 'text-primary hover:bg-accent',
        link: 'min-h-6 px-1 text-primary underline underline-offset-2',
      },
      size: { default: 'h-8 px-3', sm: 'h-7 px-2.5 text-[.82rem]', icon: 'size-6 min-h-6 min-w-6' },
    },
    defaultVariants: { variant: 'outline', size: 'default' },
  },
)

export function Button({ className, variant, size, asChild, ...props }: ComponentProps<'button'> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const C = asChild ? Slot : 'button'
  return <C type={asChild ? undefined : 'button'} className={cn(buttonVariants({ variant, size }), className)} {...props} />
}
