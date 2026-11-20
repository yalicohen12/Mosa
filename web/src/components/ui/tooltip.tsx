import * as TooltipPrimitive from '@radix-ui/react-tooltip'
import type { ComponentProps, ReactNode } from 'react'
import { cn } from '@/lib/utils'

export const Tooltip = TooltipPrimitive.Root
export const TooltipTrigger = TooltipPrimitive.Trigger
export const TooltipContent = ({ className, sideOffset = 4, ...props }: ComponentProps<typeof TooltipPrimitive.Content>) => (
  <TooltipPrimitive.Portal>
    <TooltipPrimitive.Content sideOffset={sideOffset} collisionPadding={8} className={cn('z-50 max-w-72 rounded-md bg-foreground px-2.5 py-1.5 text-xs text-background', className)} {...props} />
  </TooltipPrimitive.Portal>
)

/** Hover/focus hint on any focusable child (own provider, so it works anywhere). Not for essential content: touch users get nothing from hover. */
export function Hint({ text, children }: { text: ReactNode; children: ReactNode }) {
  return (
    <TooltipPrimitive.Provider delayDuration={300}>
      <Tooltip><TooltipTrigger asChild>{children}</TooltipTrigger><TooltipContent>{text}</TooltipContent></Tooltip>
    </TooltipPrimitive.Provider>
  )
}
