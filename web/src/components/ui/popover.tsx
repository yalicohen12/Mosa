import * as PopoverPrimitive from '@radix-ui/react-popover'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export const Popover = PopoverPrimitive.Root
export const PopoverTrigger = PopoverPrimitive.Trigger
/** Rendered in a portal, so it is never clipped by the scrolling assumptions panel. */
export const PopoverContent = ({ className, sideOffset = 6, ...props }: ComponentProps<typeof PopoverPrimitive.Content>) => (
  <PopoverPrimitive.Portal>
    <PopoverPrimitive.Content
      sideOffset={sideOffset} collisionPadding={8}
      className={cn('z-50 max-w-[min(20rem,calc(100vw-16px))] rounded-md border border-border bg-popover p-3 text-[.82rem] leading-snug text-popover-foreground shadow-md outline-none', className)}
      {...props}
    />
  </PopoverPrimitive.Portal>
)
