import * as TG from '@radix-ui/react-toggle-group'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** Segmented control. variant "pill" = separate rounded chips (scenario chips), "segment" = joined bar. */
export const ToggleGroup = ({ className, variant = 'segment', ...props }: ComponentProps<typeof TG.Root> & { variant?: 'pill' | 'segment' }) => (
  <TG.Root className={cn('flex', variant === 'segment' ? 'overflow-hidden rounded-md border border-input' : 'flex-wrap gap-1.5', className)} {...props} />
)
export const ToggleGroupItem = ({ className, variant = 'segment', ...props }: ComponentProps<typeof TG.Item> & { variant?: 'pill' | 'segment' }) => (
  <TG.Item
    className={cn(
      'cursor-pointer text-foreground outline-ring focus-visible:z-10 focus-visible:outline-2 focus-visible:-outline-offset-2 disabled:cursor-not-allowed disabled:opacity-45 data-[state=on]:bg-primary data-[state=on]:text-primary-foreground',
      variant === 'segment' ? 'px-2.5 py-1 text-[.82rem]' : 'rounded-full border border-input bg-card px-3 py-0.5 text-sm data-[state=on]:border-primary',
      className,
    )}
    {...props}
  />
)
