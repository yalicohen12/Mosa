import * as SwitchPrimitive from '@radix-ui/react-switch'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export const Switch = ({ className, ...props }: ComponentProps<typeof SwitchPrimitive.Root>) => (
  <SwitchPrimitive.Root
    className={cn('inline-flex h-[22px] w-10 shrink-0 cursor-pointer items-center rounded-full border border-input bg-muted outline-ring transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-45 data-[state=checked]:border-primary data-[state=checked]:bg-primary', className)}
    {...props}
  >
    <SwitchPrimitive.Thumb className="block size-4 translate-x-0.5 rounded-full bg-muted-foreground transition-transform data-[state=checked]:translate-x-5 data-[state=checked]:bg-primary-foreground" />
  </SwitchPrimitive.Root>
)
